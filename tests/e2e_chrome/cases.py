"""Chrome-only cases, and the few helpers of tests/e2e/cases.py that need the browser's own API there."""
import contextlib
import json
import re
import time
import tests.e2e.cases as zen
import tests.e2e.cases_more as more
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select
from tests.e2e.cases import PAGES, close_bubble, covered, open_panel, opt, q, select_paragraph, set_deepl_key, set_select, wait, wait_result

OUT = zen.OUT = '/app/.output/e2e-chrome'
EXT_ID = ''
MOCK = None

# Chrome has no data-collection consent: the key is saved without a prompt (deepl_key below)
FIREFOX_ONLY = {'options_deepl_consent', 'deepl_first_without_consent'}
CONSENT = ['consent_button', 'consent_refused', 'consent_page_closed', 'consent_one_page', 'consent_other_tab', 'consent_other_text', 'consent_last_tab', 'consent_updated', 'consent_by_keyboard', 'consent_in_dialog', 'consent_in_frame', 'consent_worker_stopped', 'consent_listen', 'consent_not_for_test', 'consent_not_from_page', 'consent_incognito', 'consent_looks']
OWN = ['shields', 'strict_csp', 'copy_on_http', 'shortcut_key', 'listen_fallback', 'listen_breaks_off', 'files_switch', 'files_markdown', 'excluded_subdomains', 'deepl_key', 'key_hidden_from_pages', 'sw_stopped', 'sw_stopped_settings', 'sw_stopped_deepl', 'sw_stopped_listen', *CONSENT, 'updated_under_open_page']
ALL = [n for n in zen.ALL if n not in FIREFOX_ONLY] + [n for n in more.ALL if n not in more.FIREFOX_ONLY] + OWN
BLOCKED = zen.BLOCKED
ERRORS_EXPECTED: set[str] = set()


def get(name):
    return globals()[name] if name in OWN or name in EXTRA or name == 'listen' else getattr(more if name in more.ALL else zen, name)


def setup(d, ext_id, mock):
    global EXT_ID, MOCK
    EXT_ID, MOCK = ext_id, mock
    zen.goto_options = goto_options
    zen.hidpi = lambda d, on: d.set_window_size(1280, 900)
    zen.command_page = command_page
    more.MOCK = mock
    more.ext_eval = lambda d, js: d.main_world('(async (browser) => { %s })(chrome)' % js)
    more.shortcut = lambda d, bar=False: ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('Y').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
    def click_twice(d, first, second, gap):
        zen.click_xy(d, *first)
        time.sleep(gap / 1000)
        for t in ('mousePressed', 'mouseReleased'):  # no move before it: that one waits for the page
            d.cdp('Input.dispatchMouseEvent', {'type': t, 'x': second[0], 'y': second[1], 'button': 'left', 'clickCount': 1})
    zen.click_twice = click_twice
    more.ADDRESS_BAR = (False,)  # no such focus over CDP
    more.refuse_saves = refuse_saves
    more.worker_stops = stop_worker
    more.TRIES = 1
    more.allow_key = more.forbid_key = lambda d: None  # no such permission
    more.click_in = click_in
    more.slow_saves = slow_saves
    more.own_errors = lambda d: []  # run.py looks after every case
    more.color_scheme = lambda d, scheme: d.cdp('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-color-scheme', 'value': scheme or ''}]})
    zen.set_storage = lambda d, area, values: d.main_world(f'chrome.storage.{area}.set({json.dumps(values)})')


def goto_options(d):
    d.get(f'chrome-extension://{EXT_ID}/options.html')
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.engine'), msg='options page did not open')


@contextlib.contextmanager
def command_page(d, path):
    """path in a second tab, the options page in the first. Yields send(delay_ms): what the background sends for the shortcut."""
    ext = d.current_window_handle
    goto_options(d)
    ext_session = d.session
    d.switch_to.new_window('tab')
    page = d.current_window_handle

    def send(delay=0):
        d.pipe.send('Runtime.evaluate', {'expression': "{ const say = (tab, to, only) => chrome.tabs.sendMessage(tab, { type: 'command', name: 'translate-selection', if: only }, to);"
                    " setTimeout(async () => { for (const t of await chrome.tabs.query({})) say(t.id, { frameId: 0 }).then((r) => { if (r) say(t.id, r.frame ? { frameId: r.frame } : {}, r.if); }).catch(() => {}); }, %d) }" % delay}, ext_session)
    try:
        d.get(f'{PAGES}/{path}')
        yield send
    finally:
        d.switch_to.window(page)
        d.close()
        d.switch_to.window(ext)


def refuse_saves(d, on):
    d.main_world("""(() => { const area = chrome.storage.sync;
        window.realSet ??= area.set;
        if (%s) area.set = () => Promise.reject(new Error('This request exceeds the MAX_WRITE_OPERATIONS_PER_MINUTE quota.'));
        else area.set = window.realSet; })()""" % json.dumps(on))


def slow_saves(d):
    d.main_world("""(() => { const area = chrome.storage.sync, set = area.set.bind(area);
        area.set = (x) => { set(x); return new Promise((r) => setTimeout(r, 3000)); }; })()""")


def shields(d):
    """Brave's default for a new site is Shields up; the whole run uses that. Up is visible to the page: made-up plugin names."""
    d.get(f'{PAGES}/basic.html')
    if not d.main_world('!!navigator.brave'):
        return print('   not Brave: no Shields')
    real = {'PDF Viewer', 'Chrome PDF Viewer', 'Chromium PDF Viewer', 'Microsoft Edge PDF Viewer', 'WebKit built-in PDF'}
    names = set(d.main_world('[...navigator.plugins].map((p) => p.name)'))
    print(f'   Shields {"up" if names - real else "DOWN"}, languages shown to the page: {d.main_world("navigator.languages")}')
    assert names - real, f'Shields is down on the test pages: plugins {names}'


def strict_csp(d):
    """Page policy forbids styles, scripts, images, media and connections: the bubble must look and work the same."""
    d.get(f'{PAGES}/csp/basic.html')
    out = open_panel(d, 'pl')
    assert 'cómo' in out.text.lower(), out.text
    time.sleep(0.3)
    panel = q(d, '[data-testid=panel]')
    bg = d.execute_script('return getComputedStyle(arguments[0]).backgroundColor', panel)
    assert bg == 'rgb(27, 31, 42)', f'bubble CSS blocked by the page policy: {bg}'
    q(d, '[data-testid=listen]').click()
    assert_played(d)


def clipboard(d):
    """Paste with the keyboard into the page's field, replacing what is there."""
    f = d.find_element(By.ID, 'field')
    f.send_keys(Keys.CONTROL, 'a')
    f.send_keys(Keys.CONTROL, 'v')
    return d.execute_script('return arguments[0].value', f)


def copy_on_http(d):
    """navigator.clipboard is missing on plain http: the fallback must fill the clipboard, not only say so."""
    for base in (PAGES, PAGES.replace('127.0.0.1', 'plain.test')):
        d.get(f'{base}/basic.html')
        secure = d.main_world('isSecureContext')
        assert secure == ('plain' not in base), f'{base}: isSecureContext {secure}'
        f = d.find_element(By.ID, 'field')
        f.send_keys(Keys.CONTROL, 'a')
        f.send_keys(Keys.CONTROL, 'c')  # something else in the clipboard first
        text = open_panel(d, 'pl').text
        q(d, '[data-testid=copy]').click()
        wait(d, lambda: q(d, '.toast'), msg='copy did not confirm')
        f.clear()
        got = clipboard(d)
        assert got == text, f'{base}: clipboard has {got!r}, the bubble {text!r}'


def shortcut_key(d):
    """The real key combination, in shortcut-only mode. Chromium drops a suggested key it uses itself, without a warning."""
    goto_options(d)
    key = d.main_world('chrome.commands.getAll()')[0]['shortcut']
    assert key in ('Shift+Alt+Y', 'Alt+Shift+Y'), f'the browser gave the command the key {key!r}'
    text = d.find_element(By.TAG_NAME, 'main').text
    assert 'Alt+Shift+Y' in text and 'chrome://extensions/shortcuts' in text and 'about:addons' not in text, text
    d.find_elements(By.CSS_SELECTOR, 'input[name=trigger]')[1].click()
    toast(d)
    try:
        d.get(f'{PAGES}/basic.html')
        select_paragraph(d, 'pl')
        ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('Y').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
        assert 'cómo' in wait_result(d).text.lower()
    finally:
        goto_options(d)
        d.find_elements(By.CSS_SELECTOR, 'input[name=trigger]')[0].click()
        toast(d)


def listening(d):
    return 'on' in (q(d, '[data-testid=listen]').get_attribute('class') or '').split()


def assert_played(d):
    """Headless Brave runs Web Audio on a fake output device, so unlike Zen the playback itself can be checked."""
    wait(d, lambda: not listening(d) and d.execute_script('return document.documentElement.dataset.burbujaAudio'), 20, 'listen button stuck')
    tts, audio = d.execute_script('const s=document.documentElement.dataset;return [s.burbujaTts, s.burbujaAudio]')
    m = re.fullmatch(r'chunks:([0-9]+)/([0-9]+)', tts or '')
    assert m and m[1] == m[2] and int(m[1]) >= 1, f'TTS download: {tts or "no mark"}'
    assert audio == 'ended', f'playback: {audio}'


def listen(d):
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    t0 = time.perf_counter()
    q(d, '[data-testid=listen]').click()
    wait(d, lambda: listening(d), msg='listen did not start')
    assert_played(d)
    s = time.perf_counter() - t0
    assert s > 0.8, f'a sentence cannot be spoken in {s:.2f} s'
    # stop in the middle
    q(d, '[data-testid=listen]').click()
    wait(d, lambda: listening(d), msg='listen did not start again')
    time.sleep(0.5)
    q(d, '[data-testid=listen]').click()
    wait(d, lambda: not listening(d), 1, 'stop did not stop')


def listen_fallback(d):
    """Google's voice unreachable: the browser's own voice, or nothing, but the button must come back."""
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    # the reader itself is replaced in the content script's world: headless has no voices, so speak() would say nothing
    in_content_script(d, "speechSynthesis.speak = (u) => { globalThis.said = [u.text, u.lang]; setTimeout(() => u.onend()); }")
    MOCK.fail['translate.google.com'] = 503
    try:
        q(d, '[data-testid=listen]').click()
        wait(d, lambda: d.execute_script('return document.documentElement.dataset.burbujaTts') == 'tts-failed', msg='no failed download')
        wait(d, lambda: not listening(d), 10, 'listen button stuck after the fallback voice')
        said, text = in_content_script(d, 'globalThis.said'), q(d, '[data-testid=out]').text
        assert said == [text, 'es'], f'the voice was given {said}, the bubble shows {text!r}'
    finally:
        MOCK.well()


def listen_breaks_off(d):
    """The browser's voice fails: the bubble speaks of no voice only if nothing at all was heard since the press. The reader is replaced
    as in listen_fallback; each step says what becomes of one utterance."""
    with more.canned():
        MOCK.db.text = 'Uno, dos y tres. ' * 400
        MOCK.fail['translate.google.com'] = 503
        d.get(f'{PAGES}/more.html')
        more.own_text(d, 'late', 'Czytaj, aż głos zamilknie.')
        more.ask(d, 'late')
        wait_result(d)
        for steps, note, parts in (('error', True, 1), ('start error', False, 1), ('start end,error', False, 2), ('error', True, 1)):
            in_content_script(d, """globalThis.steps = %s; globalThis.n = 0; speechSynthesis.speak = (u) => { n++;
                (steps.shift() ?? []).forEach((s, i) => setTimeout(() => u['on' + s]?.(), 30 * (i + 1))); }""" % json.dumps([p.split() for p in steps.split(',')]))
            q(d, '[data-testid=listen]').click()
            wait(d, lambda: in_content_script(d, 'n') == parts and not listening(d), 5, f'{steps}: listen does not end')
            time.sleep(0.1)
            assert (q(d, '[data-testid=no-voice]') is not None) == note and in_content_script(d, 'n') == parts, f'{steps}: note {not note}'


def excluded_subdomains(d):
    """An excluded name counts for what is under it, not for every name that ends like it."""
    page = PAGES.replace('127.0.0.1', 'plain.test')
    for name, ours in (('test', False), ('ain.test', True)):
        with more.settings(d, excludedHosts=[name]):
            d.get(f'{page}/basic.html')
            select_paragraph(d, 'pl')
            if ours:
                more.icon_at(d)
            else:
                more.no_icon(d, f'icon on plain.test with {name} excluded')


def deepl_result(d):
    return 'ok' in zen.deepl_test_class(d).split()


def storage(d, area):
    return d.main_world(f'chrome.storage.{area}.get(null)')


def toast(d):
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')


def deepl_key(d):
    """No consent step in Chrome: Save stores the key at once, on this device only, and DeepL works until it is removed."""
    goto_options(d)
    assert not deepl_result(d), 'DeepL answered without a key'
    set_deepl_key(d, 'e2e-key:fx')
    wait(d, lambda: not opt(d, '#deepl-save').is_enabled(), msg='key not saved')
    try:
        assert not d.find_elements(By.ID, 'deepl-consent')
        assert storage(d, 'local').get('deeplKey') == 'e2e-key:fx'
        assert 'e2e-key' not in str(storage(d, 'sync')), 'the DeepL key is in storage.sync'
        assert deepl_result(d), 'DeepL with a key must answer'
        zen.move_deepl(d, 1, 3)
        d.get(f'{PAGES}/basic.html')
        open_panel(d, 'pl')
        assert q(d, '[data-testid=engine]').text.startswith('DeepL'), q(d, '[data-testid=engine]').text
        assert q(d, '[data-testid=blocked]') is None
    finally:
        goto_options(d)
        zen.move_deepl(d, 2, 3)
        set_deepl_key(d, '')
        toast(d)
    assert not deepl_result(d), 'DeepL key still used after it was removed'


def in_content_script(d, expression):
    """In the world of the add-on's own content script in the current page."""
    with d.pipe.cond:
        worlds = [e['params']['context'] for e in d.pipe.events if e['method'] == 'Runtime.executionContextCreated' and e.get('sessionId') == d.session]
    ctx = [c['id'] for c in worlds if c['origin'] == f'chrome-extension://{EXT_ID}'][-1]
    r = d.cdp('Runtime.evaluate', {'expression': expression, 'contextId': ctx, 'returnByValue': True, 'awaitPromise': True})
    return r['result'].get('value')


def key_hidden_from_pages(d):
    """Content scripts share a process with the page: they get no access to storage.local, where the DeepL key is, nor to storage.session, where its pause is. Asked again
    with the worker stopped and with a fresh one."""
    read = "chrome.storage.local.get(null).then((v) => 'read ' + JSON.stringify(v), (e) => 'refused: ' + e.message)"
    session = "(async () => chrome.storage.session.get(null))().then((v) => 'read ' + JSON.stringify(v), (e) => 'refused: ' + e.message)"
    goto_options(d)
    d.main_world("chrome.storage.local.set({ deeplKey: 'e2e-key:fx' })")
    try:
        d.get(f'{PAGES}/basic.html')
        got = [in_content_script(d, read), in_content_script(d, session)]
        assert in_content_script(d, "chrome.storage.sync.get(null).then(() => 'ok')") == 'ok', 'the settings must stay readable'
        stop_worker(d)
        got.append(in_content_script(d, read))
        open_panel(d, 'pl')
        assert workers(d)
        got += [in_content_script(d, read), in_content_script(d, session)]
        assert all(g.startswith('refused: ') for g in got), got
        print(f'   {got[0]}; {got[1]}')
    finally:
        goto_options(d)
        d.main_world("chrome.storage.local.remove('deeplKey')")


def workers(d):
    return [t['targetId'] for t in d.targets('service_worker') if EXT_ID in t['url']]


def click_in(d, frame, x, y, times):
    r = more.rect(d, d.find_element(By.ID, frame))
    more.click_at(d, r[0] + x, r[1] + y, times)


def stop_worker(d):
    """What the browser does after 30 s without events. Measured by sw_real_idle: the target disappears the same way."""
    for t in workers(d):
        d.cdp('Target.closeTarget', {'targetId': t}, browser=True)
    wait(d, lambda: not workers(d), 5, 'the service worker did not stop')


def sw_stopped(d):
    """Stopped before the click, and again with the bubble open."""
    d.get(f'{PAGES}/basic.html')
    select_paragraph(d, 'pl')
    icon = wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
    stop_worker(d)
    MOCK.seen.clear()
    icon.click()
    assert 'cómo' in wait_result(d).text.lower()
    assert workers(d), 'no service worker after a translation'
    assert any('translate-pa' in s for s in MOCK.seen), f'answer did not come from a fresh worker: {MOCK.seen}'
    stop_worker(d)
    q(d, '[data-testid=engine]').click()
    wait(d, lambda: q(d, '.menu [data-engine=bing]')).click()
    wait(d, lambda: q(d, '[data-testid=engine]') and q(d, '[data-testid=engine]').text.startswith('Bing'), msg='no switch to Bing')
    stop_worker(d)
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, msg='Esc did not close')


def google_boxes(d):
    for b in d.find_elements(By.CSS_SELECTOR, '.engine input[type=checkbox]')[:2]:
        b.click()
    time.sleep(0.2)


@contextlib.contextmanager
def next_worker(d, js):
    """js runs in the next service worker before its own code does: stopped at its first line, because at the start of the
    worker itself there is no `chrome` yet."""
    with d.pipe.cond:
        n = len(d.pipe.events)
    d.cdp('Target.setAutoAttach', {'autoAttach': True, 'waitForDebuggerOnStart': True, 'flatten': True, 'filter': [{'type': 'service_worker'}]}, browser=True)
    try:
        yield
        e = d.pipe.wait_event(lambda e: e['method'] == 'Target.attachedToTarget' and e in d.pipe.events[n:] and e['params']['waitingForDebugger'], 5, 'no new worker')
        s = e['params']['sessionId']
        d.pipe.send('Debugger.enable', session=s)
        point = d.pipe.send('Debugger.setInstrumentationBreakpoint', {'instrumentation': 'beforeScriptExecution'}, s)['breakpointId']
        d.pipe.send('Runtime.runIfWaitingForDebugger', session=s)
        d.pipe.wait_event(lambda e: e['method'] == 'Debugger.paused' and e.get('sessionId') == s, 5, 'the worker runs no script')
        got = d.pipe.send('Runtime.evaluate', {'expression': js, 'returnByValue': True}, s)
        assert got['result'].get('value') == 'ready', got
        d.pipe.send('Debugger.removeBreakpoint', {'breakpointId': point}, s)
        d.pipe.send('Debugger.resume', session=s)
        d.pipe.send('Debugger.disable', session=s)
    finally:
        d.cdp('Target.setAutoAttach', {'autoAttach': False, 'waitForDebuggerOnStart': False, 'flatten': True}, browser=True)


SLOW_KEY = """(() => { const get = chrome.storage.local.get.bind(chrome.storage.local);
    chrome.storage.local.get = async (k) => { if (k === 'deeplKey') await new Promise((r) => setTimeout(r, 400)); return get(k); };
    return 'ready'; })()"""


def translate_with_fresh_worker(d, js=None):
    d.get(f'{PAGES}/basic.html')
    select_paragraph(d, 'pl')
    icon = wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
    stop_worker(d)
    MOCK.seen.clear()
    with next_worker(d, js) if js else contextlib.nullcontext():
        icon.click()
    return wait_result(d).text.lower(), q(d, '[data-testid=engine]').text


def sw_stopped_settings(d):
    """Settings survive the worker: the target language (the page sends it), then the switched off engines (the worker reads them)."""
    goto_options(d)
    set_select(d, '#target', 'fr')
    try:
        text, _ = translate_with_fresh_worker(d)
        assert 'bonjour' in text or 'comment' in text, text
        goto_options(d)
        set_select(d, '#target', '')
        google_boxes(d)
        try:
            text, engine = translate_with_fresh_worker(d)
            assert 'cómo' in text and engine.startswith('Bing'), (text, engine)
            assert not any('google' in s for s in MOCK.seen), f'asked a disabled engine: {MOCK.seen}'
        finally:
            goto_options(d)
            google_boxes(d)
    finally:
        goto_options(d)
        if opt(d, '#target').get_property('value'):  # no change event, no toast when it is already ''
            set_select(d, '#target', '')


def sw_stopped_deepl(d):
    """A fresh worker waits for the stored key before its first translation, also when reading it takes long."""
    goto_options(d)
    set_deepl_key(d, 'e2e-key:fx')
    wait(d, lambda: not opt(d, '#deepl-save').is_enabled(), msg='key not saved')
    try:
        zen.move_deepl(d, 1, 3)
        _, engine = translate_with_fresh_worker(d, SLOW_KEY)
        assert engine.startswith('DeepL'), engine
    finally:
        goto_options(d)
        zen.move_deepl(d, 2, 3)
        set_deepl_key(d, '')
        toast(d)


def sw_stopped_listen(d):
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    stop_worker(d)
    q(d, '[data-testid=listen]').click()
    assert_played(d)


# --- the consent before the first translation. The run gives it once (run.py); these cases take it away first.

@contextlib.contextmanager
def without_consent(d):
    """The options page in the first tab, the case in a second one. Yields ext(js), which runs in the options page: the pages
    have no chrome.storage. Also empties the log of requests, and
    stops the worker: an answer from its cache would be no request. The consent is back afterwards, for the other cases."""
    goto_options(d)
    ext_session = d.session

    def ext(js):
        return d.pipe.send('Runtime.evaluate', {'expression': js, 'returnByValue': True, 'awaitPromise': True}, ext_session)['result'].get('value')
    ext("chrome.storage.local.remove('consent')")
    stop_worker(d)
    MOCK.seen.clear()
    MOCK.full.clear()
    d.switch_to.new_window('tab')
    try:
        yield ext
    finally:
        d.reset()
        goto_options(d)
        d.main_world('chrome.storage.local.set({ consent: 1 })')


def asks(d):
    return q(d, '[data-testid=ask]')


def ask_by_icon(d, el_id='pl'):
    select_paragraph(d, el_id)
    wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear').click()


def wait_asks(d):
    n = wait(d, lambda: asks(d), 3, 'the bubble does not ask')
    assert q(d, '[data-testid=out]') is None, 'a translation next to the question'
    return n


def notices(d):
    return [t['targetId'] for t in d.targets('page') if t['url'].startswith(f'chrome-extension://{EXT_ID}/options.html#consent')]


def to_notice(d):
    """Presses the button of the bubble and goes to our page. Returns its notice."""
    q(d, '[data-testid=ask-open]').click()
    d.switch_to.window(wait(d, lambda: notices(d), 3, 'the button opens nothing')[0])
    return wait(d, lambda: d.find_elements(By.ID, 'consent'), msg='no notice on our page')[0]


def answer(d, page, yes=True):
    """On our page. Its button does nothing for the first half second. Then `page` again, which must be in front already."""
    n = d.find_element(By.ID, 'consent')
    time.sleep(0.6)
    n.find_elements(By.CSS_SELECTOR, 'button')[0 if yes else 1].click()
    wait(d, lambda: not notices(d), 3, 'our page stays after the answer')
    d.session = d.sessions[page]  # not switch_to: that brings the tab to the front itself
    d.ctx = None
    wait(d, lambda: d.main_world('document.visibilityState') == 'visible', 2, 'the user is not back on the page')
    d.switch_to.window(page)


def agree(d):
    page = d.current_window_handle
    to_notice(d)
    answer(d, page)


def stored(ext):
    return ext("chrome.storage.local.get('consent')").get('consent')


def nothing_sent(when):
    time.sleep(0.3)
    assert not MOCK.full, f'sent {when}: {MOCK.full}'


def consent_button(d):
    """Nothing leaves before the answer on our page, whatever is pressed in the bubble; then the pending translation, by itself, and
    nothing more. Two presses open one page, and a click that comes with it, the second one of a double click, is no answer."""
    with without_consent(d) as ext:
        d.get(f'{PAGES}/basic.html')
        page = d.current_window_handle
        ask_by_icon(d)
        n = wait_asks(d)
        assert 'not been sent' in n.text and [b.text for b in n.find_elements(By.CSS_SELECTOR, 'button')] == ['Read and decide', 'Not now'], n.text
        assert d.execute_script('return getSelection().toString().trim()') == 'Dzień dobry, jak się masz dzisiaj?', 'page selection lost'
        nothing_sent('by the icon')
        for menu, code in (('from', 'cs'), ('to', 'fr')):
            Select(q(d, f'[data-testid={menu}]')).select_by_value(code)
            wait_asks(d)
        assert not q(d, '[data-testid=listen]').is_enabled() and not q(d, '[data-testid=copy]').is_enabled()
        q(d, '[data-testid=swap]').click()
        wait_asks(d)
        nothing_sent('by a language change or swap')
        Select(q(d, '[data-testid=from]')).select_by_value('auto')
        wait_asks(d)
        at = middle(d, q(d, '[data-testid=ask-open]'))
        d.click_at(*at)
        d.click_at(*at)
        wait(d, lambda: notices(d), 3, 'the button opens nothing')
        time.sleep(0.7)
        assert len(notices(d)) == 1, f'two presses opened {len(notices(d))} pages'
        assert stored(ext) is None and asks(d), 'the button in the bubble gave the consent'
        nothing_sent('by the button of the bubble')
        d.switch_to.window(page)
        n = to_notice(d)
        assert len(notices(d)) == 1
        for word in ('Google', 'Microsoft Bing', 'DeepL', 'your own key', 'Listen', 'developer receives nothing'):
            assert word in n.text, f'{word!r} is not in the notice: {n.text}'
        a = n.find_element(By.CSS_SELECTOR, 'a')
        assert a.get_attribute('href') == 'https://github.com/akunito/burbuja/blob/main/docs/privacy-policy.md' and 'noreferrer' in a.get_attribute('rel')
        d.refresh()
        n = wait(d, lambda: d.find_elements(By.ID, 'consent'))[0]
        assert d.execute_script('return document.activeElement.id') == 'consent', 'the notice has not the focus'
        ActionChains(d).send_keys(Keys.ENTER).perform()
        n.find_element(By.CSS_SELECTOR, 'button').click()
        time.sleep(0.2)
        assert stored(ext) is None and notices(d), 'a click that came with the page was taken for an answer'
        nothing_sent('before the answer')
        answer(d, page)
        wait_result(d)
        assert asks(d) is None, 'the question is still there'
        time.sleep(0.3)
        assert len(MOCK.full) == 1 and 'source_language=auto' in MOCK.full[0] and 'target_language=fr' in MOCK.full[0], MOCK.full
        assert stored(ext) == 1 and 'consent' not in str(ext('chrome.storage.sync.get(null)'))
        close_bubble(d)
        assert 'cómo' in open_panel(d, 'pl').text.lower()  # not asked again
        d.get(f'{PAGES}/basic.html')
        assert 'cómo' in open_panel(d, 'pl').text.lower()


def consent_refused(d):
    """Not now, Esc and a click outside: nothing sent, nothing stored, and the next time it asks again."""
    with without_consent(d) as ext:
        d.get(f'{PAGES}/basic.html')
        for how, act in (('Not now', lambda: q(d, '[data-testid=not-now]').click()), ('Esc', lambda: ActionChains(d).send_keys(Keys.ESCAPE).perform()),
                         ('a click outside', lambda: d.click_at(10, 500))):
            ask_by_icon(d)
            wait_asks(d)
            act()
            wait(d, lambda: q(d, '[data-testid=panel]') is None, 2, f'{how} does not close')
            nothing_sent(f'after {how}')
            assert stored(ext) is None, f'{how} stored a consent'
        ask_by_icon(d)
        wait_asks(d)


def consent_page_closed(d):
    """Our page is closed without an answer, by its button or by its tab: the bubble asks as before, and its button works again."""
    with without_consent(d) as ext:
        d.get(f'{PAGES}/basic.html')
        page = d.current_window_handle
        ask_by_icon(d)
        wait_asks(d)
        to_notice(d)
        answer(d, page, yes=False)
        wait_asks(d)
        to_notice(d)
        d.close()
        d.switch_to.window(page)
        wait_asks(d)
        nothing_sent('without an answer')
        assert stored(ext) is None
        agree(d)
        assert 'cómo' in wait_result(d).text.lower() and stored(ext) == 1


# As in Chrome 140, the oldest one we support: no addresses of tabs without the "tabs" permission, not even of our own pages.
NO_ADDRESSES = """(() => { const query = chrome.tabs.query.bind(chrome.tabs);
    chrome.tabs.query = async (x) => (await query(x)).map(({ url, pendingUrl, ...t }) => t); return 'ready'; })()"""


def consent_one_page(d):
    """However often the button is pressed, at once or later, there is one page of ours. A tab of ours that the user took to another
    address is not that page any more."""
    with without_consent(d):
        d.get(f'{PAGES}/basic.html')
        page = d.current_window_handle
        with next_worker(d, NO_ADDRESSES):
            ask_by_icon(d)
        wait_asks(d)
        at = middle(d, q(d, '[data-testid=ask-open]'))
        d.click_at(*at)
        d.click_at(*at)
        wait(d, lambda: notices(d), 3, 'the button opens nothing')
        time.sleep(0.7)
        assert len(notices(d)) == 1, f'a double click opened {len(notices(d))} pages'
        d.switch_to.window(page)
        to_notice(d)
        time.sleep(0.5)
        assert len(notices(d)) == 1, f'pressed again later: {len(notices(d))} pages'
        d.get(f'{PAGES}/edge.html')
        elsewhere = d.current_window_handle
        d.switch_to.window(page)
        to_notice(d)
        assert d.current_window_handle != elsewhere and [t['url'] for t in d.targets('page') if t['targetId'] == elsewhere] == [f'{PAGES}/edge.html']


def consent_other_text(d):
    """The question was opened for one text; back on the page another text is selected and its question left alone. The consent is given
    on our page, but nobody has pressed anything for that second text: nothing is sent until its own button is, which asks no more."""
    with without_consent(d) as ext:
        d.get(f'{PAGES}/basic.html')
        page = d.current_window_handle
        ask_by_icon(d)
        wait_asks(d)
        to_notice(d)
        notice = d.current_window_handle
        d.switch_to.window(page)
        d.click_at(10, 500)
        wait(d, lambda: q(d, '[data-testid=panel]') is None, 2, 'a click outside does not close')
        ActionChains(d).double_click(d.find_element(By.ID, 'word')).perform()
        wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear').click()
        wait_asks(d)
        d.switch_to.window(notice)
        answer(d, page)
        assert stored(ext) == 1
        nothing_sent('for a text that nobody confirmed')
        wait_asks(d)
        q(d, '[data-testid=ask-open]').click()
        assert wait_result(d).text.strip().lower() == 'casa'
        assert not notices(d) and len(MOCK.full) == 1 and 'query.text=house' in MOCK.full[0], MOCK.full


def consent_last_tab(d):
    """The web page is gone and ours is the last tab: closing it would close the user's window. It goes on as the settings page. With
    another tab beside it, it closes."""
    with own_browser() as (b, ext):
        ours = lambda: [t['url'] for t in b.targets('page') if t['url'].startswith('chrome-extension://')]
        for yes, others in ((False, False), (True, True), (True, False)):
            b.switch_to.new_window('tab')
            page = b.current_window_handle
            b.get(f'{PAGES}/basic.html')
            ask_by_icon(b)
            wait_asks(b)
            to_notice(b)
            me = b.current_window_handle
            for t in b.targets('page'):
                if t['targetId'] == page or (not others and t['targetId'] != me):
                    b.cdp('Target.closeTarget', {'targetId': t['targetId']}, browser=True)
            wait(b, lambda: page not in b.window_handles, 2)
            time.sleep(0.6)
            b.find_elements(By.CSS_SELECTOR, '#consent button')[0 if yes else 1].click()
            if others:
                wait(b, lambda: me not in b.window_handles, 2, 'our page stays beside another tab')
                b.switch_to.window(b.window_handles[0])
                b.main_world("chrome.storage.local.remove('consent')")
                continue
            time.sleep(0.5)
            assert me in b.window_handles, "our page closed, and the user's window with it"
            assert not b.find_elements(By.ID, 'consent'), 'the notice stays after the answer'
            assert ours() == [f'chrome-extension://{ext}/options.html'] and b.find_elements(By.CSS_SELECTOR, '.engine'), ours()
            assert b.main_world("chrome.storage.local.get('consent').then((x) => x.consent)") == (1 if yes else None)


def consent_updated(d):
    """The add-on is updated while the bubble asks: its button cannot open our page any more, so the bubble goes."""
    from tests.e2e_chrome.run import EXT, our_errors
    with own_browser() as (b, _):
        b.get(f'{PAGES}/basic.html')
        ask_by_icon(b)
        wait_asks(b)
        b.cdp('Extensions.loadUnpacked', {'path': EXT}, browser=True)
        time.sleep(0.5)
        q(b, '[data-testid=ask-open]').click()
        wait(b, lambda: q(b, '[data-testid=panel]') is None, 2, 'the button does nothing')
        assert not (e := our_errors(b)), e


def consent_other_tab(d):
    """Two tabs ask, both have pressed the button: one page of ours, and it goes back to the one that pressed last. The other bubble
    waits for its own button, which then translates at once."""
    with without_consent(d):
        first = d.current_window_handle
        d.get(f'{PAGES}/basic.html')
        ask_by_icon(d)
        wait_asks(d)
        to_notice(d)
        d.switch_to.window(first)
        d.switch_to.new_window('tab')
        second = d.current_window_handle
        d.get(f'{PAGES}/basic.html')
        ask_by_icon(d)
        wait_asks(d)
        to_notice(d)
        assert len(notices(d)) == 1, 'a second page of ours'
        wait(d, lambda: d.execute_script('return document.visibilityState') == 'visible', 2)
        nothing_sent('from two tabs')
        answer(d, second)
        wait_result(d)
        time.sleep(0.3)
        assert len(MOCK.full) == 1, f'the other tab sent something too: {MOCK.full}'
        d.switch_to.window(first)
        wait_asks(d)
        q(d, '[data-testid=ask-open]').click()
        wait_result(d)
        assert not notices(d), 'asked again'


def focused(d):
    return d.execute_script("""
        const inner = document.querySelector('burbuja-ui')?.shadowRoot?.activeElement;
        return inner ? inner.dataset.testid ?? inner.localName : document.activeElement?.id || document.activeElement?.localName;""")


def consent_in_dialog(d):
    """The question takes the focus and gives it back, over a page dialog that wants to keep it, and when our host has to move
    because the page put something after it."""
    def shortcut():
        ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('Y').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
        wait_asks(d)
        wait(d, lambda: focused(d) == 'ask-text', 2, f'focus on {focused(d)}')
    field = "const f = document.createElement('input'); f.id = 'field'; f.value = 'house'; arguments[0].append(f); f.focus(); f.select()"
    with without_consent(d):
        d.get(f'{PAGES}/layers.html')
        d.execute_script("document.getElementById('modal').showModal()")
        d.execute_script(field, d.find_element(By.ID, 'modal'))
        shortcut()
        assert zen.hosts(d) == ['in modal popover'], zen.hosts(d)
        ActionChains(d).send_keys(Keys.TAB).perform()
        assert focused(d) == 'ask-open', focused(d)
        close_bubble(d)
        assert focused(d) == 'field', f'focus on {focused(d)} after closing'
        assert d.execute_script("return document.getElementById('modal').open"), 'Esc closed the dialog too'
        d.get(f'{PAGES}/layers.html')
        d.execute_script(field, d.find_element(By.TAG_NAME, 'body'))
        shortcut()
        d.execute_script("document.documentElement.append(document.createElement('div')); getSelection().selectAllChildren(document.getElementById('pl'))")
        shortcut()  # the question of the first time is still there, so nothing above has waited for the second
        wait(d, lambda: zen.hosts(d) == ['last in html'], 2, 'our host did not move behind what the page put after it')
        close_bubble(d)
        assert focused(d) == 'field', f'focus on {focused(d)} after our host moved'
        # the button works also where the page has a label around its dialog, and does not press that
        zen.layers_with(d, f'<label><input type="checkbox" id="chk"><dialog id="box"><p id="box-t">{zen.TEXT}</p></dialog></label>')
        d.execute_script("document.getElementById('box').showModal(); getSelection().selectAllChildren(document.getElementById('box-t'))")
        shortcut()
        agree(d)
        wait_result(d)
        assert not d.execute_script("return document.getElementById('chk').checked"), 'the button pressed the label around the dialog'


def consent_in_frame(d):
    """The question in a frame, which has taken the focus there, closed by a press in the page: the focus stays in the page."""
    with without_consent(d):
        more.frames_page(d)
        d.execute_script("const i = document.createElement('input'); i.id = 'top'; i.style.cssText = 'position:absolute;left:600px;top:600px;width:200px;height:30px'; document.body.append(i)")
        more.in_field(d)
        before = d.execute_script("return document.getElementById('plain').contentDocument.getElementById('field').value")
        more.shortcut(d)
        wait(d, lambda: more.in_frame(d, 'plain', '[data-testid=ask]'), 3, 'no question')
        time.sleep(0.3)
        more.click_at(d, 650, 615)
        wait(d, lambda: more.panels(d) == [], 2, 'a press in the page does not close the bubble')
        time.sleep(0.2)
        ActionChains(d).send_keys('xyz').perform()
        got = d.execute_script("return [document.getElementById('top').value, document.getElementById('plain').contentDocument.getElementById('field').value]")
        assert got == ['xyz', before], f'what is typed goes to {got}'


def consent_by_keyboard(d):
    """The shortcut, then Tab and Enter: the text of the question has the focus, not its button, so Enter alone does nothing. The same on
    our page. Afterwards the page has its focus back."""
    def keys(*ks):
        for k in ks:
            ActionChains(d).send_keys(k).perform()
    with without_consent(d) as ext:
        d.get(f'{PAGES}/basic.html')
        page = d.current_window_handle
        d.execute_script("const f = document.getElementById('field'); f.value = 'house'; f.focus(); f.select()")
        ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('Y').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
        wait_asks(d)
        wait(d, lambda: focused(d) == 'ask-text', 2, f'focus on {focused(d)}')
        keys(Keys.ENTER)
        nothing_sent('by Enter on the text')
        assert not notices(d), 'Enter on the text presses the button'
        wait_asks(d)
        order = []
        for _ in range(2):
            keys(Keys.TAB)
            order.append(focused(d))
        assert order == ['ask-open', 'not-now'], order
        ring = d.execute_script('return getComputedStyle(arguments[0]).outlineStyle', q(d, '[data-testid=not-now]'))
        assert ring == 'solid', f'the focused button shows no outline: {ring}'
        keys(Keys.ENTER)
        wait(d, lambda: q(d, '[data-testid=panel]') is None, 2, 'Enter on "Not now" does not close')
        assert focused(d) == 'field', f'focus on {focused(d)} after closing'
        nothing_sent('after "Not now"')
        ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('Y').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
        wait_asks(d)
        wait(d, lambda: focused(d) == 'ask-text', 2, 'no focus the second time')
        keys(Keys.TAB, Keys.ENTER)
        d.switch_to.window(wait(d, lambda: notices(d), 3, 'Enter on the button opens nothing')[0])
        wait(d, lambda: d.find_elements(By.ID, 'consent'))
        time.sleep(0.6)
        keys(Keys.ENTER)
        time.sleep(0.2)
        assert stored(ext) is None and notices(d), 'Enter alone was taken for an answer'
        keys(Keys.TAB, Keys.TAB, Keys.ENTER)
        wait(d, lambda: not notices(d), 3, 'Enter on the button is no answer')
        d.switch_to.window(page)
        assert wait_result(d).text.strip().lower() == 'casa'
        got = d.execute_script('const a = document.activeElement; return [a.id, a.selectionStart, a.selectionEnd]')
        assert got == ['field', 0, 5], f'the field lost its focus or selection: {got}'


def consent_worker_stopped(d):
    """The worker stops while the bubble asks, and again while our page is open: it had been told where to go back to."""
    with without_consent(d):
        d.get(f'{PAGES}/basic.html')
        page = d.current_window_handle
        ask_by_icon(d)
        wait_asks(d)
        stop_worker(d)
        Select(q(d, '[data-testid=to]')).select_by_value('fr')
        time.sleep(0.5)
        wait_asks(d)
        nothing_sent('by a fresh worker')
        stop_worker(d)
        to_notice(d)
        stop_worker(d)
        d.switch_to.window(page)
        to_notice(d)  # pressed again: a fresh worker finds the page of the one before
        assert len(notices(d)) == 1
        time.sleep(0.3)
        stop_worker(d)
        answer(d, page)
        wait_result(d)
        assert len(MOCK.full) == 1 and 'target_language=fr' in MOCK.full[0], MOCK.full
        close_bubble(d)
        stop_worker(d)
        open_panel(d, 'pl')


def consent_listen(d):
    """Listen asks too, if the consent is gone by then, and does not fall back to the browser's voice: that can be Google's."""
    with without_consent(d) as ext:
        ext('chrome.storage.local.set({ consent: 1 })')
        d.get(f'{PAGES}/basic.html')
        open_panel(d, 'pl')
        ext("chrome.storage.local.remove('consent')")
        MOCK.full.clear()
        q(d, '[data-testid=listen]').click()
        wait_asks(d)
        nothing_sent('by listen')
        assert not listening(d) and d.execute_script('return document.documentElement.dataset.burbujaTts ?? null') is None
        agree(d)
        assert_played(d)
        assert len(MOCK.full) == 1 and '/translate_tts' in MOCK.full[0], MOCK.full
        assert q(d, '[data-testid=out]'), 'the translation is gone'


def consent_not_for_test(d):
    """Test in the options sends a fixed sentence, never the user's text: no consent needed, and none given by it."""
    with without_consent(d) as ext:
        zen.options_engine_test(d)
        assert MOCK.full and all('Good morning, how are you?' in r for r in MOCK.full), MOCK.full
        assert stored(ext) is None


def middle(d, el):
    r = zen.rect(d, el)
    return (r[0] + r[2]) / 2, (r[1] + r[3]) / 2


def consent_not_from_page(d):
    """The page around the bubble cannot give the consent: not with a click of its own, not with a real one on a bubble that it hides,
    shrinks or moves under the pointer, and a message from the content script is refused."""
    cover = "const c = document.createElement('div'); c.id = 'cover'; document.documentElement.append(c); c.style.cssText = 'position:fixed;inset:0;z-index:2147483647;pointer-events:none;background:#fff'"
    root = "document.documentElement.style.cssText = '%s'"
    tricks = {'covered': cover, 'transparent': root % 'opacity:.01', 'cut away': root % 'clip-path:inset(0 0 99% 0)', 'masked': root % 'mask-image:linear-gradient(transparent,transparent)',
              'tiny': root % 'zoom:.1', 'under the pointer': root % 'transform:translate(300px,200px)',
              'moved': "const w = document.createElement('div'); w.id = 'cover'; w.style.opacity = '.01'; document.body.append(w); w.append(document.querySelector('burbuja-ui'))"}
    with without_consent(d) as ext:
        page = d.current_window_handle
        for name, js in tricks.items():
            d.get(f'{PAGES}/basic.html')
            ask_by_icon(d)
            wait_asks(d)
            time.sleep(0.2)
            d.execute_script('arguments[0].click()', q(d, '[data-testid=ask-open]'))
            d.main_world("document.querySelector('burbuja-ui').shadowRoot.querySelector('[data-testid=ask-open]').click()")
            time.sleep(0.2)
            assert not notices(d), 'a click made by a script opens our page'
            d.execute_script(js)
            time.sleep(0.2)
            hit = middle(d, q(d, '[data-testid=ask-open]'))
            away = name in ('tiny', 'under the pointer')  # not where we have put it: the click does nothing, and the bubble goes back there
            d.click_at(*hit)
            if not away:
                d.click_at(*hit)
            time.sleep(0.6)
            assert stored(ext) is None, f'{name}: a consent by a click in the page'
            nothing_sent(f'while the bubble was {name}')
            opened = notices(d)
            if away:
                assert not opened, f'{name}: a click on a bubble that the page has moved counts'
                d.click_at(*middle(d, q(d, '[data-testid=ask-open]')))
                opened = wait(d, lambda: notices(d), 3, f'{name}: the button is dead')
                assert stored(ext) is None, f'{name}: a consent by a click in the page'
                nothing_sent(f'while the bubble was {name}')
            assert name == 'cut away' or len(opened) == 1, f'{name}: {len(opened)} pages of ours'
            for t in opened:
                d.switch_to.window(t)
                d.close()
            d.switch_to.window(page)
        d.get(f'{PAGES}/basic.html')
        for m in ("{ type: 'consent' }", "{ type: 'consent', url: chrome.runtime.getURL('/options.html') }"):
            in_content_script(d, f'chrome.runtime.sendMessage({m}).catch(() => {{}})')
        time.sleep(0.2)
        assert stored(ext) is None, 'a message from the page\'s process is taken for the consent'
        ask_by_icon(d)
        wait_asks(d)
        nothing_sent('after a forged message')


@contextlib.contextmanager
def own_browser(lang='en-US', incognito=False):
    """A browser of its own, with the add-on and without the consent. Yields the driver and the id of the add-on."""
    from tests.e2e_chrome.run import driver, load_extension, wait_content_script
    b = driver(log=f'brave-{lang}.log', lang=lang)
    try:
        ext = load_extension(b, incognito)
        b.scripts_ready = wait_content_script
        yield b, ext
    finally:
        b.quit()


def consent_incognito(d):
    """An incognito window, where our pages do not open: a normal window gets the notice, the web page may stay visible all the time,
    and after the answer it translates by itself, in front again. Also with the worker stopped meanwhile."""
    with own_browser(incognito=True) as (b, ext):
        b.get(f'chrome-extension://{ext}/options.html')
        ext_session, tabs = b.session, set(b.window_handles)
        run = lambda js: b.pipe.send('Runtime.evaluate', {'expression': js, 'returnByValue': True, 'awaitPromise': True}, ext_session)['result'].get('value')
        window = run(f"chrome.windows.create({{ incognito: true, url: '{PAGES}/basic.html' }}).then((w) => w.id)")
        page = wait(b, lambda: set(b.window_handles) - tabs, 5, 'no incognito window').pop()
        b.switch_to.window(page)
        wait(b, lambda: b.execute_script('return document.documentElement?.dataset.burbuja') == 'loaded', 5, 'no content script')
        MOCK.full.clear()
        ask_by_icon(b)
        wait_asks(b)
        nothing_sent('from an incognito window')
        for yes in (False, True):
            to_notice(b)
            assert len(notices(b)) == 1
            print(f'   the web page is {b.pipe.send("Runtime.evaluate", {"expression": "document.visibilityState"}, b.sessions[page])["result"]["value"]} meanwhile')
            # headless calls every window focused: what our page asks for is written down instead
            b.main_world("(() => { const w = chrome.windows, set = w.update.bind(w); w.update = async (...a) => { await chrome.storage.session.set({ asked: a }); return set(...a); }; })()")
            for t in b.targets('service_worker'):
                b.cdp('Target.closeTarget', {'targetId': t['targetId']}, browser=True)
            answer(b, page, yes)
            asked = run("chrome.storage.session.get('asked').then((x) => { chrome.storage.session.clear(); return x.asked; })")
            assert asked == [window, {'focused': True}], f'asked for {asked}, the incognito window is {window}'
            if not yes:
                wait_asks(b)
                nothing_sent('after "Not now"')
        assert 'cómo' in wait_result(b).text.lower()
        time.sleep(0.3)
        assert len(MOCK.full) == 1, MOCK.full


def size(d, w=None, h=None):
    d.cdp('Emulation.clearDeviceMetricsOverride') if w is None else d.cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': False})


def consent_looks(d):
    """The question and the notice in every interface language and theme, each language in a browser of its own, in a wide and in a
    narrow window: whole, without scrolling, the notice above the settings."""
    words = {'en-US': ('Spanish', 'Read and decide', 'Not now', 'Agree and translate'), 'es': ('Español', 'Leer y decidir', 'Ahora no', 'Aceptar y traducir'),
             'pl': ('Hiszpański', 'Przeczytaj i zdecyduj', 'Nie teraz', 'Zgadzam się, przetłumacz')}
    for lang, (to, *labels, yes) in words.items():
        with own_browser(lang) as (b, ext):
            for theme, bg, body in (('dark', 'rgb(27, 31, 42)', 'rgb(18, 21, 29)'), ('light', 'rgb(255, 255, 255)', 'rgb(244, 246, 250)')):
                b.get(f'chrome-extension://{ext}/options.html')
                b.main_world("chrome.storage.sync.set({ settings: { theme: '%s' } })" % theme)
                for w, h in ((1280, 800), (360, 640)):
                    what = f'{lang[:2]}-{theme}-{w}'
                    size(b, w, h)
                    b.get(f'{PAGES}/basic.html')
                    ask_by_icon(b)
                    n = wait_asks(b)
                    time.sleep(0.3)
                    b.save_screenshot(f'{OUT}/ask-{what}.png')
                    got = (Select(q(b, '[data-testid=to]')).first_selected_option.text, *(x.text for x in n.find_elements(By.CSS_SELECTOR, 'button')))
                    assert got == (to, *labels), f'{what}: {got}'
                    panel = q(b, '[data-testid=panel]')
                    assert b.execute_script('return getComputedStyle(arguments[0]).backgroundColor', panel) == bg
                    bad = b.execute_script("""
                        const p = arguments[0].getBoundingClientRect(), body = arguments[0].querySelector('.body'), out = [];
                        if (body.scrollHeight > body.clientHeight || body.scrollWidth > body.clientWidth) out.push(`body scrolls: ${body.scrollWidth}x${body.scrollHeight} in ${body.clientWidth}x${body.clientHeight}`);
                        for (const e of arguments[1].querySelectorAll('p,button')) {
                          const r = e.getBoundingClientRect();
                          if (r.left < p.left || r.right > p.right || r.top < p.top || r.bottom > p.bottom || e.scrollWidth > e.clientWidth + 1) out.push(e.textContent);
                        }
                        return out;""", panel, n)
                    assert not bad, f'{what}: does not fit: {bad}'
                    assert not (over := covered(b, panel)), f'{what}: covered by {over}, panel {zen.rect(b, panel)}'
                    b.get(f'chrome-extension://{ext}/options.html#consent')
                    n = wait(b, lambda: b.find_elements(By.ID, 'consent'))[0]
                    wait(b, lambda: b.execute_script('return getComputedStyle(document.body).backgroundColor') == body, 1, f'{what}: another theme')
                    time.sleep(0.2)
                    b.save_screenshot(f'{OUT}/notice-{what}.png')
                    got = b.execute_script("""
                        const n = arguments[0], r = n.getBoundingClientRect(), v = document.scrollingElement;
                        return { focus: document.activeElement === n, scroll: scrollY, inside: r.left >= 0 && r.top >= 0 && r.right <= v.clientWidth && r.bottom <= v.clientHeight,
                          first: n === document.querySelector('section'), wide: v.scrollWidth > v.clientWidth || [...n.querySelectorAll('p,button')].some((e) => e.scrollWidth > e.clientWidth + 1),
                          buttons: [...n.querySelectorAll('button')].map((b) => b.textContent) };""", n)
                    assert got == {'focus': True, 'scroll': 0, 'inside': True, 'first': True, 'wide': False, 'buttons': [yes, labels[1]]}, f'{what}: {got}'
                    size(b)


# --- files on the disk

SWITCH = "document.querySelector('extensions-manager')?.shadowRoot?.querySelector('extensions-detail-view')?.shadowRoot?.querySelector('#allow-on-file-urls')"


def file_access(b, ext, on):
    """An unpacked copy starts with it, one from the store does not."""
    b.get('chrome://extensions/')
    b.main_world('chrome.developerPrivate.updateProfileConfiguration({ inDeveloperMode: true })')  # else an unpacked copy is off after the reload
    b.main_world(f"chrome.developerPrivate.updateExtensionConfiguration({{ extensionId: '{ext}', fileAccess: {str(on).lower()} }})")
    wait(b, lambda: b.main_world(f"chrome.developerPrivate.getExtensionInfo('{ext}').then((i) => i.state === 'ENABLED' && i.fileAccess.isActive === {str(on).lower()})"), 5, 'the switch for files')


def files_switch(d):
    """Files on the disk: the row in the options has the browser's own name for the switch, in each language; its button opens the page
    with it, the browser closes our tab as the row says, and the next one says that it is on. The notice has a line about it and still fits."""
    for lang, off in (('en-US', 'Off'), ('es', 'Desactivado'), ('pl', 'Wyłączone')):
        with own_browser(lang) as (b, ext):
            page = f'chrome-extension://{ext}/options.html'
            file_access(b, ext, False)
            for w, h in ((1280, 800), (360, 640)):
                size(b, w, h)
                b.get(f'{page}#consent')
                n = wait(b, lambda: b.find_elements(By.ID, 'consent'))[0]
                line = wait(b, lambda: b.find_elements(By.ID, 'consent-files'), 3, 'no line about files in the notice')[0]
                time.sleep(0.2)
                b.save_screenshot(f'{OUT}/notice-files-{lang[:2]}-{w}.png')
                assert b.execute_script("""const n = arguments[0].getBoundingClientRect(), l = arguments[1].getBoundingClientRect(), v = document.scrollingElement;
                    return n.top >= 0 && n.bottom <= v.clientHeight && v.scrollWidth <= v.clientWidth && l.top > document.querySelector('.agree').getBoundingClientRect().bottom""", n, line), f'{lang} {w}: the notice does not fit'
                b.get('about:blank')
            size(b)
            b.get(page)
            row = wait(b, lambda: b.find_elements(By.ID, 'files'), 3, 'no row about files')[0]
            state = lambda: b.find_element(By.CSS_SELECTOR, '#files [role=status]').text
            assert state() == off, f'{lang}: {state()}'
            steps, ours = row.find_element(By.CSS_SELECTOR, '.help').text, b.current_window_handle
            b.execute_script("document.getElementById('files').scrollIntoView({ block: 'end' })")
            b.save_screenshot(f'{OUT}/files-{lang[:2]}.png')
            row.find_element(By.TAG_NAME, 'button').click()
            tab = wait(b, lambda: [t['targetId'] for t in b.targets('page') if t['url'] == f'chrome://extensions/?id={ext}'], 5, 'the button does not open the page of the browser')[0]
            b.scripts_ready = None
            b.switch_to.window(tab)
            name = wait(b, lambda: b.main_world(f"{SWITCH}?.innerText.trim()"), 5, 'no switch on that page')
            assert name in steps, f'{lang}: {name!r} is not in {steps!r}'
            b.click_at(*b.main_world(f"{SWITCH}.scrollIntoView({{ block: 'center' }}); (() => {{ const r = {SWITCH}.shadowRoot.querySelector('cr-toggle').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()"))
            wait(b, lambda: ours not in b.window_handles, 5, 'our tab stays open: the row says that it closes')
            wait(b, lambda: b.main_world(f"chrome.developerPrivate.getExtensionInfo('{ext}').then((i) => i.state === 'ENABLED' && i.fileAccess.isActive)"), 5, 'the switch does nothing')
            assert b.main_world(f"{SWITCH}.innerText.trim()") == name, 'the browser says more than the name now: does it want a restart?'
            b.get(page)
            wait(b, lambda: b.find_elements(By.ID, 'files') and state() not in ('', off), 5, f'{lang}: still off')
            assert not b.find_elements(By.CSS_SELECTOR, '#files button'), 'a button with nothing left to do'
            print(f'   {lang}: {name!r}, then {state()!r}')
            b.get('about:blank')  # else only the end of the address changes and the page stays
            b.get(f'{page}#consent')
            wait(b, lambda: b.find_elements(By.ID, 'consent'))
            time.sleep(0.3)
            assert not b.find_elements(By.ID, 'consent-files'), 'the line about files with the switch on'


def files_markdown(d):
    """A .md on the disk: nothing without the switch; with it the open page needs a reload, and nothing else."""
    from tests.e2e_chrome.run import give_consent
    url = more.markdown()
    with own_browser() as (b, ext):
        file_access(b, ext, False)
        give_consent(b, ext)
        first = b.current_window_handle
        b.switch_to.new_window('tab')
        b.get(url)
        md = b.current_window_handle
        assert not more.select_file(b), 'an icon without the switch: nothing tested'
        b.switch_to.window(first)
        file_access(b, ext, True)
        b.switch_to.window(md)
        assert not more.select_file(b), 'an icon in a page of before: the texts say that it needs a reload'
        b.refresh()
        wait(b, lambda: b.execute_script('return document.documentElement.dataset.burbuja') == 'loaded', 5, 'no content script after the reload')
        wait(b, lambda: more.select_file(b), 5, 'no icon after the reload').click()
        assert 'cómo' in wait_result(b).text.lower()


# --- on demand, not in ALL

EXTRA = ['sw_real_idle', 'real_write_limits']


def sw_real_idle(d):
    """~35 s: the browser's own idle stop, then a translation."""
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    t0 = time.monotonic()
    wait(d, lambda: not workers(d), 60, 'the service worker never went idle')
    print(f'   idle stop after {time.monotonic()-t0:.1f} s')
    open_panel(d, 'pl')
    assert workers(d)


def real_write_limits(d):
    """~70 s: the browser's own limits, which save_refused and save_too_long play. 8192 bytes are stored and 8193 are not; the
    121st write in a minute is refused, and what was clicked by then is stored once the minute is over."""
    goto_options(d)
    set_ = "chrome.storage.sync.set({ settings: { x: '%s' } }).then(() => 'ok', (e) => e.message)"
    room = 8192 - len('settings' + '{"x":""}')
    got = [d.main_world(set_ % ('a' * n)) for n in (room, room + 1)]
    print(f'   {room} characters: {got[0]}, one more: {got[1]}')
    assert got[0] == 'ok' and got[1] != 'ok', got
    d.main_world('chrome.storage.sync.set({ settings: {} })')
    d.refresh()
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.engine'))
    t0 = time.monotonic()
    # each click waits for the write of the one before: clicks during a write go together in the next one
    d.main_world("(async () => { for (let i = 0; i < 131; i++) { document.getElementById('dict').click(); await new Promise((r) => setTimeout(r, 25)); } })()")
    said = wait(d, lambda: more.alert(d), 5, 'no message')
    print(f'   131 clicks in {time.monotonic() - t0:.1f} s: {said!r}, stored {more.stored(d).get("showDict")}')
    wait(d, lambda: not more.alert(d), 75, 'never stored')
    print(f'   stored after {time.monotonic() - t0:.0f} s')
    assert more.stored(d)['showDict'] is False and not opt(d, '#dict').is_selected()
    zen.set_storage(d, 'sync', {'settings': {}})


def updated_under_open_page(d):
    """The add-on is updated while a bubble is open: Chrome leaves the old content script running without a background, and
    sendMessage and i18n throw there. The bubble must still close, and nothing may throw afterwards."""
    from tests.e2e_chrome.run import EXT
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    d.cdp('Extensions.loadUnpacked', {'path': EXT}, browser=True)
    time.sleep(0.5)
    stuck = []
    for how, act in (('Esc', lambda: ActionChains(d).send_keys(Keys.ESCAPE).perform()), ('a click outside', lambda: d.click_at(10, 500)),
                     ('the close button', lambda: q(d, '[data-testid=close]').click())):
        act()
        time.sleep(0.3)
        if not q(d, '[data-testid=panel]'):
            break
        stuck.append(how)
    assert not stuck, f'the bubble does not close with {", ".join(stuck)}'
    select_paragraph(d, 'pl')
    time.sleep(0.4)
