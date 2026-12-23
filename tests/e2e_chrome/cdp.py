"""Chromium over --remote-debugging-pipe, behind Selenium's WebDriver class: tests/e2e/cases.py runs unchanged and no
chromedriver has to match the browser's version. The pipe is two inherited file descriptors, so no debugging port exists."""
import base64, json, os, queue, subprocess, tempfile, threading, time
from selenium.common.exceptions import (ElementClickInterceptedException, ElementNotInteractableException, JavascriptException, NoSuchElementException,
                                        StaleElementReferenceException, TimeoutException, WebDriverException)
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.command import Command as C
from selenium.webdriver.remote.locator_converter import LocatorConverter
from selenium.webdriver.remote.switch_to import SwitchTo
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement

ELEMENT = 'element-6066-11e4-a52e-4f735466cecf'
SHADOW = 'shadow-6066-11e4-a52e-4f735466cecf'
WORLD = 'burbuja-e2e'

# Lives in an isolated world: the page cannot see it, break it or block it with its CSP.
PRELUDE = """(() => {
  const ids = new Map(), els = new Map(); let n = 0;
  const id = (e) => { let i = ids.get(e); if (!i) { ids.set(e, i = 'e' + ++n); els.set(i, e); } return i; };
  const dec = (v) => {
    if (Array.isArray(v)) return v.map(dec);
    if (!v || typeof v !== 'object') return v;
    const i = v['%(E)s'] ?? v['%(S)s'];
    if (i !== undefined) { const e = els.get(i); if (!e?.isConnected) throw new Error('STALE'); return e; }
    return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, dec(x)]));
  };
  const enc = (v) => {
    if (v === undefined || v === null) return null;
    if (v instanceof ShadowRoot) return { '%(S)s': id(v) };
    if (v instanceof Node) return { '%(E)s': id(v) };
    if (typeof v !== 'object') return typeof v === 'function' ? null : v;
    if (Array.isArray(v) || v instanceof NodeList || v instanceof HTMLCollection) return [...v].map(enc);
    if (typeof v.toJSON === 'function') return v.toJSON();
    return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, enc(x)]));
  };
  const find = (root, by, value) => {
    if (by === 'xpath') {
      const r = document.evaluate(value, root, null, XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null);
      return Array.from({ length: r.snapshotLength }, (_, i) => r.snapshotItem(i));
    }
    if (by === 'css selector' || by === 'tag name') return [...root.querySelectorAll(value)];
    throw new Error('locator not implemented: ' + by);
  };
  const point = (el) => {
    el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' });
    const r = el.getClientRects()[0];
    if (!r || !r.width || !r.height) return null;
    const x0 = Math.max(0, r.left), x1 = Math.min(innerWidth, r.right), y0 = Math.max(0, r.top), y1 = Math.min(innerHeight, r.bottom);
    const x = (x0 + x1) / 2, y = (y0 + y1) / 2;
    let hit = document.elementFromPoint(x, y);
    while (hit?.shadowRoot) { const inner = hit.shadowRoot.elementFromPoint(x, y); if (!inner || inner === hit) break; hit = inner; }
    let ok = false;
    for (let p = hit; p; p = p.parentNode ?? p.host) if (p === el) { ok = true; break; }
    return { x, y, ok, hit: hit ? hit.outerHTML.slice(0, 120) : 'nothing' };
  };
  // what a WebDriver click on an <option> does: pick it, then input + change on its select
  const pick = (o) => {
    const s = o.closest('select');
    if (o.disabled || s.disabled) throw new Error('disabled option');
    s.focus();
    if (!o.selected) { o.selected = true; s.dispatchEvent(new Event('input', { bubbles: true, composed: true })); s.dispatchEvent(new Event('change', { bubbles: true })); }
  };
  globalThis.__e2e = { dec, enc, find, point, pick };
})()""" % {'E': ELEMENT, 'S': SHADOW}

MODS = {Keys.CONTROL: (2, 'Control', 'ControlLeft', 17), Keys.ALT: (1, 'Alt', 'AltLeft', 18), Keys.SHIFT: (8, 'Shift', 'ShiftLeft', 16)}
NAMED = {Keys.ESCAPE: ('Escape', 27), Keys.DELETE: ('Delete', 46), Keys.BACKSPACE: ('Backspace', 8), Keys.TAB: ('Tab', 9), Keys.ENTER: ('Enter', 13),
         Keys.RETURN: ('Enter', 13), Keys.ARROW_LEFT: ('ArrowLeft', 37), Keys.ARROW_UP: ('ArrowUp', 38), Keys.ARROW_RIGHT: ('ArrowRight', 39),
         Keys.ARROW_DOWN: ('ArrowDown', 40), Keys.HOME: ('Home', 36), Keys.END: ('End', 35)}


class CdpError(WebDriverException):
    pass


class TabGone(CdpError):
    pass


class Pipe:
    """One browser process. Commands go to fd 3, replies and events come back on fd 4, each message ends with a NUL."""

    def __init__(self, argv, env, log):
        r_cmd, w_cmd = os.pipe()
        r_evt, w_evt = os.pipe()
        # the ends move out of the way first: any of them may already be 3 or 4
        a, b = os.dup(r_cmd), os.dup(w_evt)
        hi_a, hi_b = 200, 201
        os.dup2(a, hi_a); os.dup2(b, hi_b)
        self.proc = subprocess.Popen(['bash', '-c', f'exec "$@" 3<&{hi_a} 4>&{hi_b} {hi_a}<&- {hi_b}>&-', 'browser', *argv],
                                     env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, pass_fds=(hi_a, hi_b))
        for fd in (r_cmd, w_evt, a, b, hi_a, hi_b):
            os.close(fd)
        self.w = os.fdopen(w_cmd, 'wb', buffering=0)
        self.r = os.fdopen(r_evt, 'rb', buffering=0)
        self.n = 0
        self.lock = threading.Lock()
        self.waiting: dict[int, queue.Queue] = {}
        self.of: dict[int, str | None] = {}  # the session each waiting command went to
        self.events: list[dict] = []
        self.cond = threading.Condition()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        buf = bytearray()
        while chunk := self.r.read(1 << 16):
            buf += chunk
            while (i := buf.find(0)) >= 0:
                m = json.loads(bytes(buf[:i]))
                del buf[:i + 1]
                if 'id' in m:
                    self.of.pop(m['id'], None)
                    if q := self.waiting.pop(m['id'], None):
                        q.put(m)
                else:
                    if m['method'] == 'Page.javascriptDialogOpening':  # alert, "leave this page?": the page is frozen until it is answered
                        self.post('Page.handleJavaScriptDialog', {'accept': True}, m['sessionId'])
                    if m['method'] == 'Target.detachedFromTarget':  # what is still unanswered there never will be
                        with self.lock:
                            lost = [i for i, session in self.of.items() if session == m['params']['sessionId']]
                        for i in lost:
                            self.of.pop(i, None)
                            if q := self.waiting.pop(i, None):
                                q.put({'gone': True})
                    with self.cond:
                        self.events.append(m)
                        self.cond.notify_all()
        for q in list(self.waiting.values()):
            q.put({'error': {'message': 'browser closed the pipe'}})

    def post(self, method, params=None, session=None, reply=None):
        with self.lock:
            self.n += 1
            i = self.n
            if reply:
                self.waiting[i] = reply
                self.of[i] = session
            m = {'id': i, 'method': method, 'params': params or {}}
            if session:
                m['sessionId'] = session
            self.w.write(json.dumps(m).encode() + b'\0')
        return i

    def send(self, method, params=None, session=None, timeout=30):
        q: queue.Queue = queue.Queue()
        i = self.post(method, params, session, q)
        try:
            r = q.get(timeout=timeout)
        except queue.Empty:
            self.waiting.pop(i, None)
            self.of.pop(i, None)
            raise TimeoutException(f'{method}: no reply in {timeout} s') from None
        if 'gone' in r:
            raise TabGone(f'{method}: the tab closed before the reply')
        if 'error' in r:
            raise CdpError(f"{method}: {r['error'].get('message')} {r['error'].get('data', '')}")
        return r['result']

    def wait_event(self, fn, timeout, msg):
        end = time.monotonic() + timeout
        with self.cond:
            seen = 0
            while True:
                for e in self.events[seen:]:
                    if fn(e):
                        return e
                seen = len(self.events)
                left = end - time.monotonic()
                if left <= 0 or not self.cond.wait(left):
                    raise TimeoutException(msg)


class Brave(WebDriver):
    """The WebDriver commands the cases use, over CDP. Selenium's elements, Select and ActionChains sit on top unchanged."""

    def __init__(self, binary, args=(), preferences=None, log=None, width=1280, height=900, env=None):
        # WebDriver.__init__ would start an HTTP session: only what its helpers read is set here
        self._web_element_cls = WebElement
        self.locator_converter = LocatorConverter()
        self._is_remote = False
        self._switch_to = SwitchTo(self)
        self.session_id = 'cdp'
        self.caps = {}
        self.profile = tempfile.mkdtemp(prefix='brave-')
        os.makedirs(f'{self.profile}/Default')
        with open(f'{self.profile}/Default/Preferences', 'w', encoding='utf-8') as f:
            json.dump(preferences or {}, f)
        self.log = open(log, 'wb') if log else subprocess.DEVNULL
        self.pipe = Pipe([binary, '--headless=new', '--remote-debugging-pipe', '--enable-unsafe-extension-debugging', f'--user-data-dir={self.profile}',
                          '--no-sandbox', '--no-first-run', '--no-default-browser-check', '--password-store=basic', f'--window-size={width},{height}', *args, 'about:blank'],
                         os.environ | (env or {}), self.log)
        self.page_timeout = 30
        self.scripts_ready = None  # called after each load; run.py waits for the content script there
        self.sessions: dict[str, str] = {}
        self.mouse = (0, 0)
        self.buttons = 0
        self.held = set()
        self.mods = 0
        self.last_click = (0.0, -9, -9, 0)
        v = self.cdp('Browser.getVersion', browser=True)
        self.caps = {'browserName': 'brave', 'browserVersion': v['product'], 'userAgent': v['userAgent']}
        end = time.monotonic() + 15
        while not (pages := self.targets('page')):  # the pipe answers before the first tab exists
            if time.monotonic() > end:
                raise TimeoutException('the browser opened no tab')
            time.sleep(0.05)
        self.first = pages[0]['targetId']
        self.open_target(self.first)

    def open_target(self, target_id):
        self.target = target_id
        self.ctx = None
        if target_id in self.sessions:
            self.session = self.sessions[target_id]
        else:
            self.session = self.sessions[target_id] = self.cdp('Target.attachToTarget', {'targetId': target_id, 'flatten': True}, browser=True)['sessionId']
            self.cdp('Page.enable')
            self.cdp('Page.setLifecycleEventsEnabled', {'enabled': True})
            self.cdp('Runtime.enable')
        self.cdp('Target.activateTarget', {'targetId': target_id}, browser=True)
        self.window = self.cdp('Browser.getWindowForTarget', {'targetId': target_id}, browser=True)['windowId']

    def cdp(self, method, params=None, browser=False, timeout=30):
        return self.pipe.send(method, params, None if browser else self.session, timeout)

    def targets(self, kind=None):
        # the default filter hides nothing we need, but an explicit one also lists the extension's service worker
        ts = self.cdp('Target.getTargets', {'filter': [{}]}, browser=True)['targetInfos']
        return [t for t in ts if t['type'] == kind] if kind else ts

    # --- scripts

    def _context(self):
        if self.ctx is None:
            frame = self.cdp('Page.getFrameTree')['frameTree']['frame']['id']
            self.ctx = self.cdp('Page.createIsolatedWorld', {'frameId': frame, 'worldName': WORLD})['executionContextId']
            self._raw(f'() => {{ {PRELUDE} }}', [])
        return self.ctx

    def _raw(self, fn, args):
        r = self.cdp('Runtime.callFunctionOn', {'functionDeclaration': fn, 'executionContextId': self.ctx, 'arguments': [{'value': a} for a in args],
                                                'returnByValue': True, 'awaitPromise': True})
        if 'exceptionDetails' in r:
            x = r['exceptionDetails']
            text = x.get('exception', {}).get('description') or x.get('text', '')
            raise StaleElementReferenceException('element is gone') if 'STALE' in text else JavascriptException(text)
        return r['result'].get('value')

    def js(self, body, *args, asynchronous=False):
        """body: statements using `arguments`, as in WebDriver; __e2e has the helpers."""
        run = f'(function() {{ {body}\n }})'
        fn = (f'async (...a) => {{ const {{ dec, enc }} = globalThis.__e2e; const args = dec(a); return enc(await new Promise((res) => {run}.apply(null, [...args, res]))); }}'
              if asynchronous else f'(...a) => {{ const {{ dec, enc }} = globalThis.__e2e; return enc({run}.apply(null, dec(a))); }}')
        for again in (True, False):
            self._context()
            try:
                return self._raw(fn, args)
            except CdpError as e:
                if not again or not any(s in str(e) for s in ('context', 'navigated')):
                    raise
                self.ctx = None  # the document was replaced; element arguments then fail as stale

    def main_world(self, expression):
        """The page's own world, for what the page itself sees (Shields, page globals)."""
        r = self.cdp('Runtime.evaluate', {'expression': expression, 'returnByValue': True, 'awaitPromise': True})
        if 'exceptionDetails' in r:
            raise JavascriptException(r['exceptionDetails'].get('exception', {}).get('description', 'error'))
        return r['result'].get('value')

    # --- navigation

    def set_page_load_timeout(self, time_to_wait):
        self.page_timeout = time_to_wait

    def _loaded(self, loader):
        self.pipe.wait_event(lambda e: e['method'] == 'Page.lifecycleEvent' and e.get('sessionId') == self.session and e['params']['name'] == 'load'
                             and e['params']['loaderId'] == loader, self.page_timeout, 'page did not load')
        self.ctx = None
        if self.scripts_ready:
            self.scripts_ready(self)

    def get(self, url):
        self.ctx = None
        r = self.cdp('Page.navigate', {'url': url}, timeout=self.page_timeout)
        if r.get('errorText'):
            raise WebDriverException(f'{url}: {r["errorText"]}')
        if r.get('loaderId'):
            self._loaded(r['loaderId'])

    def refresh(self):
        old = self.cdp('Page.getFrameTree')['frameTree']['frame']['loaderId']
        self.cdp('Page.reload')
        end = time.monotonic() + self.page_timeout
        while (new := self.cdp('Page.getFrameTree')['frameTree']['frame']['loaderId']) == old:
            if time.monotonic() > end:
                raise TimeoutException('no reload')
            time.sleep(0.02)
        self._loaded(new)

    @property
    def current_url(self):
        return self.js('return location.href')

    # --- input

    def _mouse(self, kind, x, y, button='none', count=0):
        self.cdp('Input.dispatchMouseEvent', {'type': kind, 'x': x, 'y': y, 'button': button, 'buttons': self.buttons, 'clickCount': count, 'modifiers': self.mods, 'pointerType': 'mouse'})

    def _move(self, x, y, ms=0):
        x0, y0 = self.mouse
        n = max(1, int(ms / 16)) if self.buttons else 1
        for i in range(1, n + 1):
            self._mouse('mouseMoved', x0 + (x - x0) * i / n, y0 + (y - y0) * i / n, 'left' if self.buttons else 'none')
            if n > 1:
                time.sleep(0.016)
        self.mouse = (x, y)

    def _down(self, button=0):
        t, x, y, n = self.last_click
        near = abs(x - self.mouse[0]) < 3 and abs(y - self.mouse[1]) < 3
        n = n + 1 if near and time.monotonic() - t < 0.4 else 1
        self.last_click = (time.monotonic(), *self.mouse, n)
        self.buttons = (1, 4, 2)[button]
        self._mouse('mousePressed', *self.mouse, ('left', 'middle', 'right')[button], n)

    def _up(self, button=0):
        self.buttons = 0
        try:
            self._mouse('mouseReleased', *self.mouse, ('left', 'middle', 'right')[button], self.last_click[3])
        except TabGone:  # a button that closes its own tab: 2 of 80 such clicks got no reply (measured)
            pass

    def click_at(self, x, y):
        self._move(x, y)
        self._down()
        self._up()

    def _key(self, ch, down):
        if ch in MODS:
            bit, key, code, vk = MODS[ch]
            self.mods = self.mods | bit if down else self.mods & ~bit
            return self.cdp('Input.dispatchKeyEvent', {'type': 'rawKeyDown' if down else 'keyUp', 'key': key, 'code': code, 'windowsVirtualKeyCode': vk, 'modifiers': self.mods})
        if ch in NAMED:
            key, vk = NAMED[ch]
            p = {'key': key, 'code': key, 'windowsVirtualKeyCode': vk}
            text = '\r' if key == 'Enter' else ''
        else:
            p = {'key': ch, 'code': f'Key{ch.upper()}' if ch.isascii() and ch.isalpha() else f'Digit{ch}' if ch.isdigit() else '',
                 'windowsVirtualKeyCode': ord(ch.upper()) if ch.isascii() and ch.isalnum() else 0}
            text = '' if self.mods & 3 else ch
        if down and text:
            p |= {'type': 'keyDown', 'text': text, 'unmodifiedText': text}
        else:
            p['type'] = 'rawKeyDown' if down else 'keyUp'
        if down and ch in self.held:
            p['autoRepeat'] = True
        (self.held.add if down else self.held.discard)(ch)
        # without a native code Chromium keeps the event in the page: no browser or extension shortcut would see it
        self.cdp('Input.dispatchKeyEvent', p | {'nativeVirtualKeyCode': p['windowsVirtualKeyCode'], 'modifiers': self.mods})

    def _type(self, text):
        held = []
        for ch in text:
            if ch in MODS:
                held.append(ch)
                self._key(ch, True)
            else:
                self._key(ch, True)
                self._key(ch, False)
        for ch in reversed(held):
            self._key(ch, False)

    def _actions(self, sources):
        ticks = max((len(s['actions']) for s in sources), default=0)
        for i in range(ticks):
            t0, pause = time.monotonic(), 0
            for s in sources:
                if i >= len(s['actions']):
                    continue
                a = s['actions'][i]
                kind = a['type']
                if kind == 'pause':
                    pause = max(pause, a.get('duration') or 0)
                elif kind == 'pointerMove':
                    x, y, o = a['x'], a['y'], a.get('origin', 'viewport')
                    if isinstance(o, dict):
                        r = self.js('const r = arguments[0].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]', o)
                        x, y = x + r[0], y + r[1]
                    elif o == 'pointer':
                        x, y = x + self.mouse[0], y + self.mouse[1]
                    self._move(x, y, a.get('duration') or 0)
                elif kind == 'pointerDown':
                    self._down(a.get('button', 0))
                elif kind == 'pointerUp':
                    self._up(a.get('button', 0))
                elif kind == 'scroll':
                    self.cdp('Input.dispatchMouseEvent', {'type': 'mouseWheel', 'x': a['x'], 'y': a['y'], 'deltaX': a['deltaX'], 'deltaY': a['deltaY'], 'modifiers': self.mods, 'pointerType': 'mouse'})
                elif kind in ('keyDown', 'keyUp'):
                    self._key(a['value'], kind == 'keyDown')
                else:
                    raise NotImplementedError(kind)
            if pause:
                time.sleep(max(0, pause / 1000 - (time.monotonic() - t0)))

    def _click(self, el):
        if self.js('return arguments[0].localName', el) == 'option':
            # in the bubble as a person does it, as made events are refused there: open the list, go to the entry, Enter
            way = self.js('const o = arguments[0], s = o.closest("select"); return o.getRootNode() === document || o.disabled || s.disabled ? null : [s, o.index - s.selectedIndex]', el)
            if way is None:
                return self.js('__e2e.pick(arguments[0])', el)
            if way[1]:
                self._click(way[0])
                self._type((Keys.ARROW_DOWN if way[1] > 0 else Keys.ARROW_UP) * abs(way[1]) + Keys.ENTER)
            return None
        # Two frames first: a person clicks what is painted. A click between Preact's render and its passive effects has its
        # own case, engine_menu_at_once.
        self.js('const done = arguments[0]; requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done)))', asynchronous=True)
        p = self.js('return __e2e.point(arguments[0])', el)
        if not p:
            raise ElementNotInteractableException('element has no box')
        if not p['ok']:
            raise ElementClickInterceptedException(f'click at {p["x"]:.0f},{p["y"]:.0f} would land on {p["hit"]}')
        self.click_at(p['x'], p['y'])

    # --- WebDriver commands

    def execute(self, driver_command, params=None):
        p = self._wrap_value(params or {})
        el = {ELEMENT: p['id']} if 'id' in p else {SHADOW: p['shadowId']} if 'shadowId' in p else None
        return {'value': self._unwrap_value(self._command(driver_command, p, el))}

    def _command(self, c, p, el):
        if c == C.W3C_EXECUTE_SCRIPT:
            return self.js(p['script'], *p['args'])
        if c == C.W3C_EXECUTE_SCRIPT_ASYNC:
            return self.js(p['script'], *p['args'], asynchronous=True)
        if c in (C.FIND_ELEMENTS, C.FIND_CHILD_ELEMENTS, C.FIND_ELEMENTS_FROM_SHADOW_ROOT, C.FIND_ELEMENT, C.FIND_CHILD_ELEMENT, C.FIND_ELEMENT_FROM_SHADOW_ROOT):
            r = self.js('return __e2e.find(arguments[0] ?? document, arguments[1], arguments[2])', el, p['using'], p['value'])
            if c in (C.FIND_ELEMENTS, C.FIND_CHILD_ELEMENTS, C.FIND_ELEMENTS_FROM_SHADOW_ROOT):
                return r
            if not r:
                raise NoSuchElementException(f"{p['using']}: {p['value']}")
            return r[0]
        if c == C.CLICK_ELEMENT:
            return self._click(el)
        if c == C.GET_ELEMENT_TEXT:
            return self.js('return (arguments[0].innerText ?? arguments[0].textContent).trim()', el)
        if c == C.SEND_KEYS_TO_ELEMENT:
            self.js("const e = arguments[0]; e.scrollIntoView({ block: 'nearest' }); if (e.getRootNode().activeElement !== e) { e.focus(); const n = e.value?.length ?? 0; try { e.setSelectionRange(n, n); } catch {} }", el)
            return self._type(p['text'])
        if c == C.CLEAR_ELEMENT:
            return self.js("const e = arguments[0]; e.focus(); e.value = ''; e.dispatchEvent(new Event('change', { bubbles: true })); e.blur()", el)
        if c == C.IS_ELEMENT_ENABLED:
            return self.js("return !arguments[0].matches(':disabled')", el)
        if c == C.IS_ELEMENT_SELECTED:
            return self.js('return !!(arguments[0].selected ?? arguments[0].checked)', el)
        if c == C.GET_ELEMENT_TAG_NAME:
            return self.js('return arguments[0].localName', el)
        if c == C.GET_ELEMENT_PROPERTY:
            return self.js('return arguments[0][arguments[1]]', el, p['name'])
        if c == C.GET_ELEMENT_ATTRIBUTE:
            return self.js('return arguments[0].getAttribute(arguments[1])', el, p['name'])
        if c == C.GET_ELEMENT_VALUE_OF_CSS_PROPERTY:
            return self.js('return getComputedStyle(arguments[0]).getPropertyValue(arguments[1])', el, p['propertyName'])
        if c == C.W3C_ACTIONS:
            return self._actions(p['actions'])
        if c == C.W3C_CLEAR_ACTIONS:
            if self.buttons:
                self._up()
            self.mods = 0
            self.held.clear()
            return None
        if c == C.W3C_GET_CURRENT_WINDOW_HANDLE:
            return self.target
        if c == C.W3C_GET_WINDOW_HANDLES:
            return [t['targetId'] for t in self.targets('page')]
        if c == C.NEW_WINDOW:
            return {'handle': self.cdp('Target.createTarget', {'url': 'about:blank'}, browser=True)['targetId'], 'type': 'tab'}
        if c == C.SWITCH_TO_WINDOW:
            return self.open_target(p['handle'])
        if c == C.CLOSE:
            self.sessions.pop(self.target)
            self.cdp('Target.closeTarget', {'targetId': self.target}, browser=True)
            return None
        if c == C.SCREENSHOT:
            return self.cdp('Page.captureScreenshot', {'format': 'png'})['data']
        if c == C.GET_WINDOW_RECT:
            b = self.cdp('Browser.getWindowBounds', {'windowId': self.window}, browser=True)['bounds']
            return {'x': b['left'], 'y': b['top'], 'width': b['width'], 'height': b['height']}
        if c == C.SET_WINDOW_RECT:
            self.cdp('Browser.setWindowBounds', {'windowId': self.window, 'bounds': {'width': int(p['width']), 'height': int(p['height'])}}, browser=True)
            return self._command(C.GET_WINDOW_RECT, {}, None)
        raise NotImplementedError(f'{c}: add it to tests/e2e_chrome/cdp.py')

    def set_window_size(self, width, height, windowHandle='current'):
        self.execute(C.SET_WINDOW_RECT, {'width': width, 'height': height})

    def get_window_size(self, windowHandle='current'):
        r = self.execute(C.GET_WINDOW_RECT)['value']
        return {'width': r['width'], 'height': r['height']}

    def get_screenshot_as_png(self):
        return base64.b64decode(self.execute(C.SCREENSHOT)['value'])

    def save_screenshot(self, filename):
        with open(filename, 'wb') as f:
            f.write(base64.b64decode(self.execute(C.SCREENSHOT)['value']))
        return True

    def reset(self):
        """After a failed case: no pressed button or key, one tab."""
        self._command(C.W3C_CLEAR_ACTIONS, {}, None)
        for t in self.targets('page'):
            if t['targetId'] != self.first:
                self.sessions.pop(t['targetId'], None)
                self.cdp('Target.closeTarget', {'targetId': t['targetId']}, browser=True)
        self.open_target(self.first)

    def quit(self):
        try:
            self.pipe.send('Browser.close', timeout=5)
        except WebDriverException:
            pass
        try:
            self.pipe.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.pipe.proc.kill()
