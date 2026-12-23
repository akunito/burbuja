"""The add-on on real web pages, in Zen and in Brave: select, translate, look for anything over the bubble, drag, close.
One load per page and browser, one page at a time. Manual tool, not a gate: the web changes under it."""
import functools, http.server, json, os, re, sys, threading, time, traceback, zipfile
from urllib.parse import parse_qs, urlsplit
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
import tests.e2e.cases as zen
import tests.e2e.run as zen_run
import tests.e2e_chrome.run as brave_run
from tests.e2e.cases import bar_point, box, press_drag, q
from tests.e2e.engines_mock import Mock
from tests.sites.sites import SITES

OUT = '/app/.output/sites'
LIVE = os.environ.get('E2E_ENGINES') == 'live'
ZEN_LOG = f'{OUT}/geckodriver.log'


class Canned(Mock):
    """Answers any text at once, so nothing read on the pages leaves the machine."""

    def __init__(self):
        super().__init__('replay')
        self.asked = 0

    def handle(self, h):
        body = h.rfile.read(int(h.headers.get('Content-Length') or 0))
        host, url = (h.headers.get('Host') or '').split(':')[0], urlsplit(h.path)
        args = parse_qs(url.query)
        self.asked += 1
        if host == 'translate-pa.googleapis.com':
            r = {'translation': '⟦canned⟧ ' + args['query.text'][0], 'sourceLanguage': 'en'}
        elif host == 'translate.googleapis.com':
            r = {'sentences': [{'trans': '⟦canned⟧ ' + args['q'][0]}], 'src': 'en'}
        elif host == 'edge.microsoft.com':
            r = [{'detectedLanguage': {'language': 'en'}, 'translations': [{'text': '⟦canned⟧ ' + json.loads(body)[0]}]}]
        else:
            r = None
        data = json.dumps(r).encode()
        h.send_response(200 if r else 404)
        h.send_header('Content-Type', 'application/json')
        h.send_header('Content-Length', str(len(data)))
        h.end_headers()
        h.wfile.write(data)


# --- in the page

# A run of words on one line, in plain text (not a link or a control) that nothing covers: its start and end points.
PICK = r"""
  const skip = arguments[0], out = [], r = document.createRange();
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n, seen = 0; (n = w.nextNode()) && seen < 20000; seen++) {
    const t = n.data, e = n.parentElement;
    if (!e || t.trim().length < 8 || e.closest('a,button,input,textarea,select,option,label,summary,script,style,noscript,svg,[role=button],[contenteditable=""],[contenteditable=true],[draggable=true]')) continue;
    const s = getComputedStyle(e);
    if (s.userSelect === 'none' || s.visibility !== 'visible' || s.opacity === '0' || s.cursor === 'pointer') continue;
    const start = t.search(/\S/);
    r.setStart(n, start); r.setEnd(n, start + 1);
    const a = r.getBoundingClientRect();
    if (a.width < 2 || a.height < 7 || a.top < 4 || a.bottom > innerHeight - 4 || a.left < 4 || a.right > innerWidth - 4) continue;
    let end = start + 1, b = a;
    for (let i = start + 1; i < Math.min(t.length, start + 48); i++) {
      r.setStart(n, i); r.setEnd(n, i + 1);
      const c = r.getBoundingClientRect();
      if (c.width && (Math.abs(c.top - a.top) > 3 || c.left < 4 || c.right > innerWidth - 4)) break;
      if (c.width) { end = i + 1; b = c; }
    }
    const text = t.slice(start, end).trim();
    if (text.length < 6 || !/\p{L}{2}/u.test(text)) continue;
    const y = (a.top + a.bottom) / 2, rtl = b.left < a.left;
    const p = rtl ? [a.right - a.width / 4, b.left + 1] : [a.left + a.width / 4, b.right - 1];
    const free = (x) => { let h = document.elementFromPoint(x, y); while (h?.shadowRoot?.elementFromPoint(x, y)) { const i = h.shadowRoot.elementFromPoint(x, y); if (i === h) break; h = i; } return h && (h === e || e.contains(h) || h.contains(e)) && !h.closest('a,button'); };
    if (Math.abs(p[1] - p[0]) < 20 || !free(p[0]) || !free(p[1]) || !free((p[0] + p[1]) / 2)) continue;
    out.push({ x0: p[0], x1: p[1], y, text, where: e.localName, score: (e.closest('p,li,td,h1,h2,h3,pre,article,main') ? 40 : 0) + Math.min(text.length, 40) });
  }
  out.sort((a, b) => b.score - a.score);
  return out[skip] ?? null;"""

# What is over an element of the bubble, on a 9x9 grid without its rounded corners.
COVERED = """
  const r = arguments[0].getBoundingClientRect(), hits = {};
  for (let i = 0; i < 9; i++) for (let j = 0; j < 9; j++) {
    if (i % 8 === 0 && j % 8 === 0) continue;
    const e = document.elementFromPoint(r.left + 3 + (r.width - 6) * i / 8, r.top + 3 + (r.height - 6) * j / 8);
    if (e?.localName === 'burbuja-ui') continue;
    const k = e ? e.localName + (e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().split(/\\s+/)[0] : '') : 'nothing';
    hits[k] = (hits[k] ?? 0) + 1;
  }
  return hits;"""

# Where the page's own boxes are. Compared twice before we act, so a page that moves by itself is not blamed on us.
LAYOUT = """
  const out = [Math.round(scrollX), Math.round(scrollY)], els = document.body.getElementsByTagName('*'), step = Math.max(1, Math.floor(els.length / 60));
  for (let i = 0; i < els.length; i += step) { const r = els[i].getBoundingClientRect(); out.push([els[i].localName + (els[i].id && '#' + els[i].id), Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)].join()); }
  return out;"""

# The reject button of a consent wall, never the accept one. In the page or, as most of them, in a frame of it.
DECLINE = """
  const no = /^(reject( all)?|decline( all)?|i do not agree|no,? thank(s| you)|continue without (accepting|agreeing)|rechazar( todo| todas)?|no acepto|continuar sin aceptar|alle ablehnen|ablehnen|odrzuć( wszystkie| wszystko)?|nie zgadzam się)$/i;
  for (const e of document.querySelectorAll('button, [role=button], a, input[type=button]')) {
    const r = e.getBoundingClientRect();
    if (r.width && r.height && no.test((e.innerText || e.value || e.title || '').trim())) { e.click(); return e.innerText || e.value || e.title; }
  }"""

BLOCKED = re.compile(r'just a moment|un momento|verify (that )?you are (a )?human|are you a robot|captcha|unusual traffic|access denied|attention required|prove your humanity|blocked by network security|enable javascript and cookies|checking your browser', re.I)


def state(d):
    return d.execute_script("""
      const n = performance.getEntriesByType('navigation')[0];
      return { title: document.title, text: (document.body?.innerText ?? '').slice(0, 1500), status: n?.responseStatus ?? 0, ours: document.documentElement.dataset.burbuja ?? '', url: location.href };""")


class NotTestable(Exception):
    pass


# --- browsers

class Zen:
    name = 'zen'

    def __init__(self):
        zen_run.OUT = OUT
        self.d = zen_run.driver()
        self.d.set_page_load_timeout(45)
        path = f'{OUT}/burbuja-test.xpi'
        src = '/app/.output/firefox-mv2-e2e'
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            for root, _, files in os.walk(src):
                for f in files:
                    z.write(f'{root}/{f}', os.path.relpath(f'{root}/{f}', src))
        self.d.install_addon(path, temporary=True)
        self.version = self.d.capabilities['browserVersion']
        self.seen = 0

    def errors(self):
        with open(ZEN_LOG, encoding='utf-8', errors='replace') as f:
            f.seek(self.seen)
            text = f.read()
            self.seen = f.tell()
        return [m[:300] for m in re.findall(r'JavaScript error: moz-extension://.*|console\.error: .*moz-extension://.*', text)]


class Brave:
    name = 'brave'

    def __init__(self):
        brave_run.OUT = OUT
        self.d = brave_run.driver(updates=True)
        self.d.set_page_load_timeout(45)
        brave_run.give_consent(self.d, brave_run.load_extension(self.d))
        self.version = self.d.caps['browserVersion']

    def errors(self):
        return brave_run.our_errors(self.d)


# --- one page

def refused(s):
    m = BLOCKED.search(s['title']) or (len(s['text']) < 1200 and BLOCKED.search(s['text']))
    if m:
        raise NotTestable(f'bot check or wall: {m[0]!r}')
    if s['status'] >= 400:
        raise NotTestable(f'HTTP {s["status"]}')


def load(d, url):
    slow = False
    try:
        d.get(url)
    except TimeoutException:
        slow = True
        d.execute_script('window.stop()')
    except WebDriverException as e:
        raise NotTestable(f'does not load: {str(e).splitlines()[0][:120]}')
    # Before any wait: a browser may pass Cloudflare's check by itself a second later (superuser.com in Brave, 2026-12-23;
    # stackoverflow.com answers with the same check), and the page behind it is then caught half loaded, without our script yet.
    refused(state(d))
    time.sleep(2.5)  # late headers and consent banners
    end = time.monotonic() + 8
    while not (s := state(d))['ours'] and time.monotonic() < end:  # the site replaced its first document and still loads
        time.sleep(0.5)
    refused(s)
    return s, slow


def decline(d):
    frames = d.find_elements(By.TAG_NAME, 'iframe') if d.name == 'firefox' else []  # cdp.py cannot enter frames; Brave's shields block these walls
    for f in [None, *frames]:
        try:
            if f:
                d.switch_to.frame(f)
            if said := d.execute_script(DECLINE):
                time.sleep(2)
                return said
        except WebDriverException:
            pass
        finally:
            if frames:
                d.switch_to.default_content()


def select_text(d, res):
    """Drags the pointer over text. The page's own clearing or a covering layer makes it try other text, then further down."""
    tried = 0
    for screen in range(4):
        for skip in range(3):
            c = d.execute_script(PICK, skip)
            if not c:
                break
            tried += 1
            for off in (0, 14):  # Chromium starts no selection at the first letter after an inline separator (GitHub's file name, without the add-on too)
                x0 = c['x0'] + (off if c['x1'] > c['x0'] else -off)
                press_drag(d, (x0, c['y']), ((x0 + c['x1']) / 2, c['y']), (c['x1'], c['y']))
                time.sleep(0.15)
                text = d.execute_script('return getSelection().toString().trim()')
                if len(text) > len(c['text']) + 20:  # the page moved under the drag
                    d.execute_script('getSelection().removeAllRanges()')
                    time.sleep(0.3)
                    continue
                if len(text) >= 3:
                    res['selected'] = text[:60]
                    return c
        d.execute_script("scrollBy({ top: innerHeight * 0.8, behavior: 'instant' })")
        time.sleep(0.8)
    raise NotTestable(f'no selectable text ({tried} tries)')


def visit(b, name, url, res):
    d = b.d
    b.errors()
    s, slow = load(d, url)
    bad, note = [], []
    if slow:
        note.append('load event later than 45 s')
    if not s['ours']:
        raise NotTestable(f'no content script here: {s["title"]!r}, {s["url"]}')
    try:
        select_text(d, res)
    except NotTestable:
        d.execute_script('scrollTo(0, 0)')
        if not (said := decline(d)):
            raise
        note.append(f'consent wall declined: {said.strip()!r}')
        select_text(d, res)
    icon = zen.wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'no icon')
    c = d.execute_script(COVERED, icon)
    if c:
        bad.append(f'icon covered by {c}')
    d.save_screenshot(f'{OUT}/{name}-{b.name}-icon.png')
    res['dialogs'] = d.execute_script("return document.querySelectorAll('dialog, [popover]').length")
    res['top_layer'] = d.execute_script("return [...document.querySelectorAll(':modal, :popover-open')].map((e) => e.localName + (e.id ? '#' + e.id : ''))")
    a, _, z = d.execute_script(LAYOUT), time.sleep(0.4), d.execute_script(LAYOUT)
    stable = a == z
    sel = d.execute_script('return getSelection().toString()')
    icon = q(d, '[data-testid=icon]')
    if not icon:
        raise AssertionError('icon gone within 1 s')
    t0 = time.perf_counter()
    icon.click()
    out = zen.wait_result(d, 15)
    res['ms'] = round((time.perf_counter() - t0) * 1000)
    res['translation'] = out.text[:60]
    time.sleep(0.3)
    panel = q(d, '[data-testid=panel]')
    vw, vh = zen.free_area(d)
    bg, fs = d.execute_script('return [getComputedStyle(arguments[0]).backgroundColor, getComputedStyle(arguments[1]).fontSize]', panel, q(d, '[data-testid=out]'))
    if bg != 'rgb(27, 31, 42)' or fs != '15px':
        bad.append(f'page style in the bubble: {bg}, {fs}')
    inside(d, vw, vh, 'opened', bad)
    cover(d, 'opened', bad)
    p, r = bar_point(d), box(d)
    dx = 220 if r[2] + 230 < vw else -220
    dy = 120 if r[3] + 130 < vh else -120
    press_drag(d, p, (p[0] + dx / 2, p[1] + dy / 2), (p[0] + dx, p[1] + dy))
    time.sleep(0.2)
    if not q(d, '[data-testid=panel]'):
        raise AssertionError('the drag closed the bubble')
    n = box(d)
    want = (max(8, r[0] + dx), max(8, r[1] + dy))
    if not zen.near(n[:2], want, 3):
        bad.append(f'dragged to {[round(x) for x in n[:2]]}, expected {[round(x) for x in want]}')
    inside(d, vw, vh, 'dragged', bad)
    cover(d, 'dragged', bad)
    d.save_screenshot(f'{OUT}/{name}-{b.name}.png')
    if d.execute_script('return getSelection().toString()') != sel:
        bad.append('page selection changed')
    after = d.execute_script(LAYOUT)
    if after[:2] != z[:2]:
        bad.append(f'page scrolled from {z[:2]} to {after[:2]}')
    elif after != z:
        moved = [f'{x} -> {y}' for x, y in zip(z[2:], after[2:]) if x != y]
        (bad if stable else note).append(f'{len(moved)} page boxes moved' + ('' if stable else ' (they also move by themselves)') + f': {moved[:3]}')
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    try:
        zen.wait(d, lambda: q(d, '[data-testid=panel]') is None, 2, 'x')
    except TimeoutException:
        bad.append('Esc does not close')
    if e := b.errors():
        bad.append(f'errors from the add-on: {e[:3]}')
    return bad, note


def inside(d, vw, vh, when, bad):
    b = box(d)
    if b[0] < 0 or b[1] < 0 or b[2] > vw + 1 or b[3] > vh + 1:
        bad.append(f'{when} outside the window: {[round(x) for x in b]} in {vw}x{vh}')


def cover(d, when, bad):
    c = d.execute_script(COVERED, q(d, '[data-testid=panel]'))
    if c:
        bad.append(f'{when} covered by {c} (of 77 points)')


def check(b, site):
    name, kind, urls, live = site
    res = {'site': name, 'type': kind, 'browser': b.name, 'engines': 'live' if live else 'canned', 'skipped': []}
    for url in urls:
        res['url'] = url
        try:
            bad, note = visit(b, name, url, res)
            res |= {'result': 'FAIL' if bad else 'PASS', 'problems': bad, 'note': note}
            return res
        except NotTestable as e:
            res['skipped'].append(f'{urlsplit(url).netloc}: {e}')
            res |= {'result': 'not testable', 'problems': [], 'note': []}
            shoot(b, name)
        except (AssertionError, WebDriverException) as e:
            msg = (str(e) or type(e).__name__).strip().splitlines()[0][:200]
            res |= {'result': 'FAIL', 'problems': [msg], 'note': [], 'trace': traceback.format_exc()[-1500:]}
            shoot(b, name)
            return res
    return res


def shoot(b, name):
    try:
        b.d.save_screenshot(f'{OUT}/{name}-{b.name}.png')
    except WebDriverException:
        pass


class Local(http.server.SimpleHTTPRequestHandler):
    checked = False

    def do_GET(self):
        """/bot-check: like Cloudflare's, a 403 that the browser passes by itself after a second. Behind it a page that is long in loading."""
        if self.path == '/hangs.js':
            time.sleep(15)
        if self.path != '/bot-check':
            return super().do_GET()
        first, Local.checked = not Local.checked, True
        body = (b'<title>Just a moment...</title><body><script>setTimeout(() => location.reload(), 1200)</script>' if first else
                b'<title>Question - Local Overflow</title><body><p>Why is processing a sorted array faster?</p><script src="/hangs.js"></script>')
        self.send_response(403 if first else 200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def serve_local():
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 8766), functools.partial(Local, directory='/app/tests/sites/pages'))
    threading.Thread(target=srv.serve_forever, daemon=True).start()


def main(argv):
    browsers = [c for c in (Zen, Brave) if not (o := [a[2:] for a in argv if a.startswith('--')]) or c.name in o]
    names = [a for a in argv if not a.startswith('--')]
    unknown = set(names) - {s[0] for s in SITES}
    if unknown:
        sys.exit(f'unknown: {", ".join(sorted(unknown))}')
    todo = [s for s in SITES if (not names or s[0] in names) and s[3] == LIVE]
    if not todo:
        return
    serve_local()
    mock = None if LIVE else Canned().start()
    for cls in browsers:
        b, results = cls(), []
        part = f'{OUT}/results-{b.name}-{"live" if LIVE else "canned"}.json'
        print(f'{b.name} {b.version}, {len(todo)} pages, engines {"live" if LIVE else "canned"}')
        try:
            for s in todo:
                r = check(b, s)
                results.append(r)
                print(f"{r['result']:<13}{b.name:<6} {r['site']}" + ''.join(f'\n     {x}' for x in r['problems'] + r['note'] + r['skipped']))
                with open(part, 'w', encoding='utf-8') as f:
                    json.dump(results, f, ensure_ascii=False, indent=1)
        finally:
            b.d.quit()
    if mock:
        print(f'{mock.asked} requests answered locally')


if __name__ == '__main__':
    main(sys.argv[1:])
