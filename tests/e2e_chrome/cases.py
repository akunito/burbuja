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
CONSENT = ['consent_button', 'consent_refused', 'consent_other_tab', 'consent_by_keyboard', 'consent_in_dialog', 'consent_worker_stopped', 'consent_listen', 'consent_not_for_test', 'consent_looks', 'consent_unseen', 'consent_elsewhere', 'consent_scaled_pages']
OWN = ['shields', 'strict_csp', 'copy_on_http', 'shortcut_key', 'listen_fallback', 'excluded_subdomains', 'deepl_key', 'key_hidden_from_pages', 'sw_stopped', 'sw_stopped_settings', 'sw_stopped_deepl', 'sw_stopped_listen', *CONSENT, 'updated_under_open_page']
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
    more.refuse_saves = refuse_saves
    more.slow_saves = slow_saves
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
        d.pipe.send('Runtime.evaluate', {'expression': "setTimeout(async () => { for (const t of await chrome.tabs.query({})) "
                    "chrome.tabs.sendMessage(t.id, { type: 'command', name: 'translate-selection' }).catch(() => {}); }, %d)" % delay}, ext_session)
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
    assert key == 'Shift+Alt+Y', f'the browser gave the command the key {key!r}'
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
    """Content scripts share a process with the page: they get no access to storage.local, where the DeepL key is. Asked again
    with the worker stopped and with a fresh one."""
    read = "chrome.storage.local.get(null).then((v) => 'read ' + JSON.stringify(v), (e) => 'refused: ' + e.message)"
    goto_options(d)
    d.main_world("chrome.storage.local.set({ deeplKey: 'e2e-key:fx' })")
    try:
        d.get(f'{PAGES}/basic.html')
        got = [in_content_script(d, read)]
        assert in_content_script(d, "chrome.storage.sync.get(null).then(() => 'ok')") == 'ok', 'the settings must stay readable'
        stop_worker(d)
        got.append(in_content_script(d, read))
        open_panel(d, 'pl')
        assert workers(d)
        got.append(in_content_script(d, read))
        assert all(g.startswith('refused: ') for g in got), got
        print(f'   {got[0]}')
    finally:
        goto_options(d)
        d.main_world("chrome.storage.local.remove('deeplKey')")


def workers(d):
    return [t['targetId'] for t in d.targets('service_worker') if EXT_ID in t['url']]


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


# --- the data notice before the first translation. The run gives the consent once (run.py); these cases take it away first.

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


def notice(d):
    return q(d, '[data-testid=notice]')


def readable(d):
    """The notice in view for the half second before which its button does nothing (src/seen.ts)."""
    wait(d, lambda: (d.execute_script('return document.documentElement.dataset.burbujaVisible') or '').startswith('true'), 3, 'the browser does not call the notice visible')
    time.sleep(0.6)


def ask_by_icon(d, el_id='pl'):
    select_paragraph(d, el_id)
    wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear').click()


def wait_notice(d):
    n = wait(d, lambda: notice(d), 3, 'no data notice')
    assert q(d, '[data-testid=out]') is None, 'a translation next to the notice'
    return n


def stored(ext):
    return ext("chrome.storage.local.get('consent')").get('consent')


def nothing_sent(when):
    time.sleep(0.3)
    assert not MOCK.full, f'sent {when}: {MOCK.full}'


def consent_button(d):
    """Nothing leaves before the button, whatever else is pressed; then the pending translation and nothing more."""
    with without_consent(d) as ext:
        d.get(f'{PAGES}/basic.html')
        ask_by_icon(d)
        n = wait_notice(d)
        for word in ('Google', 'Microsoft Bing', 'DeepL', 'your own key', 'Listen', 'developer receives nothing'):
            assert word in n.text, f'{word!r} is not in the notice: {n.text}'
        a = n.find_element(By.CSS_SELECTOR, 'a')
        assert a.get_attribute('href') == 'https://github.com/akunito/burbuja/blob/main/docs/privacy-policy.md'
        assert 'noreferrer' in a.get_attribute('rel'), 'the link tells GitHub the address of the page'
        assert d.execute_script('return getSelection().toString().trim()') == 'Dzień dobry, jak się masz dzisiaj?', 'page selection lost'
        nothing_sent('by the icon')
        for menu, code in (('from', 'cs'), ('to', 'fr')):
            Select(q(d, f'[data-testid={menu}]')).select_by_value(code)
            wait_notice(d)
        assert not q(d, '[data-testid=listen]').is_enabled() and not q(d, '[data-testid=copy]').is_enabled()
        q(d, '[data-testid=swap]').click()
        wait_notice(d)
        nothing_sent('by a language change or swap')
        Select(q(d, '[data-testid=from]')).select_by_value('auto')
        wait_notice(d)
        assert stored(ext) is None
        readable(d)
        d.execute_script("const b = arguments[0]; b.click(); b.click()", q(d, '[data-testid=agree]'))  # a double click asks once
        wait_result(d)
        assert notice(d) is None, 'the notice is still there'
        time.sleep(0.3)
        assert len(MOCK.full) == 1 and 'source_language=auto' in MOCK.full[0] and 'target_language=fr' in MOCK.full[0], MOCK.full
        assert stored(ext) == 1 and 'consent' not in str(ext('chrome.storage.sync.get(null)'))
        close_bubble(d)
        assert 'cómo' in open_panel(d, 'pl').text.lower()  # no second notice
        d.get(f'{PAGES}/basic.html')
        assert 'cómo' in open_panel(d, 'pl').text.lower()


def consent_refused(d):
    """Not now, Esc and a click outside: nothing sent, nothing stored, and the next time it asks again."""
    with without_consent(d) as ext:
        d.get(f'{PAGES}/basic.html')
        for how, act in (('Not now', lambda: q(d, '[data-testid=not-now]').click()), ('Esc', lambda: ActionChains(d).send_keys(Keys.ESCAPE).perform()),
                         ('a click outside', lambda: d.click_at(10, 500))):
            ask_by_icon(d)
            wait_notice(d)
            act()
            wait(d, lambda: q(d, '[data-testid=panel]') is None, 2, f'{how} does not close')
            nothing_sent(f'after {how}')
            assert stored(ext) is None, f'{how} stored a consent'
        ask_by_icon(d)
        wait_notice(d)


def consent_other_tab(d):
    """Both tabs are open before the consent, one of them with the notice on screen."""
    with without_consent(d):
        first = d.current_window_handle
        d.get(f'{PAGES}/basic.html')
        ask_by_icon(d)
        wait_notice(d)
        d.switch_to.new_window('tab')
        d.get(f'{PAGES}/basic.html')
        ask_by_icon(d)
        wait_notice(d)
        nothing_sent('from a second tab')
        readable(d)
        q(d, '[data-testid=agree]').click()
        wait_result(d)
        assert len(MOCK.full) == 1, f'the other tab sent something too: {MOCK.full}'
        d.switch_to.window(first)
        wait_notice(d)
        close_bubble(d)
        open_panel(d, 'pl')


def focused(d):
    return d.execute_script("""
        const inner = document.querySelector('burbuja-ui')?.shadowRoot?.activeElement;
        return inner ? inner.dataset.testid ?? inner.localName : document.activeElement?.id || document.activeElement?.localName;""")


def consent_in_dialog(d):
    """The notice takes the focus and gives it back, over a page dialog that wants to keep it, and when our host has to move
    because the page put something after it."""
    def shortcut():
        ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('Y').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
        wait_notice(d)
        wait(d, lambda: focused(d) == 'consent-text', 2, f'focus on {focused(d)}')
    field = "const f = document.createElement('input'); f.id = 'field'; f.value = 'house'; arguments[0].append(f); f.focus(); f.select()"
    with without_consent(d):
        d.get(f'{PAGES}/layers.html')
        d.execute_script("document.getElementById('modal').showModal()")
        d.execute_script(field, d.find_element(By.ID, 'modal'))
        shortcut()
        assert zen.hosts(d) == ['in modal popover'], zen.hosts(d)
        ActionChains(d).send_keys(Keys.TAB).perform()
        assert focused(d) == 'a', focused(d)
        close_bubble(d)
        assert focused(d) == 'field', f'focus on {focused(d)} after closing'
        assert d.execute_script("return document.getElementById('modal').open"), 'Esc closed the dialog too'
        d.get(f'{PAGES}/layers.html')
        d.execute_script(field, d.find_element(By.TAG_NAME, 'body'))
        shortcut()
        d.execute_script("document.documentElement.append(document.createElement('div')); getSelection().selectAllChildren(document.getElementById('pl'))")
        shortcut()  # the notice of the first time is still there, so nothing above has waited for the second
        wait(d, lambda: zen.hosts(d) == ['last in html'], 2, 'our host did not move behind what the page put after it')
        close_bubble(d)
        assert focused(d) == 'field', f'focus on {focused(d)} after our host moved'
        # the only link of ours works also where the page has a label around its dialog, and does not press that
        zen.layers_with(d, f'<label><input type="checkbox" id="chk"><dialog id="box"><p id="box-t">{zen.TEXT}</p></dialog></label>')
        d.execute_script("document.getElementById('box').showModal(); getSelection().selectAllChildren(document.getElementById('box-t'))")
        shortcut()
        tabs = d.window_handles
        zen.click_middle(d, '.notice a')
        wait(d, lambda: len(d.window_handles) == len(tabs) + 1, 3, 'the link to the privacy policy does nothing')
        assert not d.execute_script("return document.getElementById('chk').checked"), 'the link pressed the label around the dialog'


def consent_by_keyboard(d):
    """The shortcut, then Tab and Enter: the text of the notice has the focus, not its button, so Enter alone agrees to nothing.
    Afterwards the page has its focus back."""
    def keys(*ks):
        for k in ks:
            ActionChains(d).send_keys(k).perform()
    with without_consent(d):
        d.get(f'{PAGES}/basic.html')
        d.execute_script("const f = document.getElementById('field'); f.value = 'house'; f.focus(); f.select()")
        ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('Y').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
        wait_notice(d)
        wait(d, lambda: focused(d) == 'consent-text', 2, f'focus on {focused(d)}')
        keys(Keys.ENTER)
        nothing_sent('by Enter on the text')
        wait_notice(d)
        order = []
        for _ in range(3):
            keys(Keys.TAB)
            order.append(focused(d))
        assert order == ['a', 'agree', 'not-now'], order
        ring = d.execute_script('return getComputedStyle(arguments[0]).outlineStyle', q(d, '[data-testid=not-now]'))
        assert ring == 'solid', f'the focused button shows no outline: {ring}'
        keys(Keys.ENTER)
        wait(d, lambda: q(d, '[data-testid=panel]') is None, 2, 'Enter on "Not now" does not close')
        assert focused(d) == 'field', f'focus on {focused(d)} after closing'
        nothing_sent('after "Not now"')
        ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('Y').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
        wait_notice(d)
        wait(d, lambda: focused(d) == 'consent-text', 2, 'no focus the second time')
        readable(d)
        keys(Keys.TAB, Keys.TAB, Keys.ENTER)
        assert wait_result(d).text.strip().lower() == 'casa'
        got = d.execute_script('const a = document.activeElement; return [a.id, a.selectionStart, a.selectionEnd]')
        assert got == ['field', 0, 5], f'the field lost its focus or selection: {got}'


def consent_worker_stopped(d):
    """The worker stops with the notice open, and again after the button."""
    with without_consent(d):
        d.get(f'{PAGES}/basic.html')
        ask_by_icon(d)
        wait_notice(d)
        stop_worker(d)
        Select(q(d, '[data-testid=to]')).select_by_value('fr')
        time.sleep(0.5)
        wait_notice(d)
        nothing_sent('by a fresh worker')
        stop_worker(d)
        readable(d)
        q(d, '[data-testid=agree]').click()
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
        wait_notice(d)
        nothing_sent('by listen')
        assert not listening(d) and d.execute_script('return document.documentElement.dataset.burbujaTts ?? null') is None
        readable(d)
        q(d, '[data-testid=agree]').click()
        assert_played(d)
        assert len(MOCK.full) == 1 and '/translate_tts' in MOCK.full[0], MOCK.full
        assert q(d, '[data-testid=out]'), 'the translation is gone'


def consent_not_for_test(d):
    """Test in the options sends a fixed sentence, never the user's text: no consent needed, and none given by it."""
    with without_consent(d) as ext:
        zen.options_engine_test(d)
        assert MOCK.full and all('Good morning, how are you?' in r for r in MOCK.full), MOCK.full
        assert stored(ext) is None


def consent_looks(d):
    """The notice in every interface language and theme, each language in a browser of its own: whole, without scrolling."""
    from tests.e2e_chrome.run import driver, load_extension, wait_content_script
    words = {'en-US': ('Spanish', 'Agree and translate', 'Not now'), 'es': ('Español', 'Aceptar y traducir', 'Ahora no'), 'pl': ('Hiszpański', 'Zgadzam się, przetłumacz', 'Nie teraz')}
    for lang, labels in words.items():
        b = driver(log=f'brave-{lang}.log', lang=lang)
        try:
            ext = load_extension(b)
            b.scripts_ready = wait_content_script
            for theme, bg in (('dark', 'rgb(27, 31, 42)'), ('light', 'rgb(255, 255, 255)')):
                b.get(f'chrome-extension://{ext}/options.html')
                b.main_world("chrome.storage.sync.set({ settings: { theme: '%s' } })" % theme)
                b.get(f'{PAGES}/basic.html')
                ask_by_icon(b)
                n = wait_notice(b)
                time.sleep(0.3)
                b.save_screenshot(f'{OUT}/notice-{lang[:2]}-{theme}.png')
                got = (Select(q(b, '[data-testid=to]')).first_selected_option.text, *(x.text for x in n.find_elements(By.CSS_SELECTOR, 'button')))
                assert got == labels, f'{lang}: {got}'
                panel = q(b, '[data-testid=panel]')
                assert b.execute_script('return getComputedStyle(arguments[0]).backgroundColor', panel) == bg
                bad = b.execute_script("""
                    const p = arguments[0].getBoundingClientRect(), body = arguments[0].querySelector('.body'), out = [];
                    if (body.scrollHeight > body.clientHeight || body.scrollWidth > body.clientWidth) out.push(`body scrolls: ${body.scrollWidth}x${body.scrollHeight} in ${body.clientWidth}x${body.clientHeight}`);
                    for (const e of arguments[1].querySelectorAll('p,a,button')) {
                      const r = e.getBoundingClientRect();
                      if (r.left < p.left || r.right > p.right || r.top < p.top || r.bottom > p.bottom || e.scrollWidth > e.clientWidth + 1 && e.localName !== 'a') out.push(e.textContent);
                    }
                    return out;""", panel, n)
                assert not bad, f'{lang} {theme}: does not fit: {bad}'
                assert not covered(b, panel), f'{lang} {theme}: covered'
        finally:
            b.quit()


def middle(d, el):
    r = zen.rect(d, el)
    return (r[0] + r[2]) / 2, (r[1] + r[3]) / 2


def consent_unseen(d):
    """The page hides the notice and gets a real click on its button: that is no consent, and the question comes again in a tab
    that no page can cover. A click right after the notice comes into view counts for nothing either."""
    cover = """const c = document.createElement('div'); c.id = 'cover'; document.documentElement.append(c);
        c.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;background:#fff;' + arguments[0]"""
    tricks = {'transparent': ("document.documentElement.style.opacity = '0.01'", None), 'covered': (cover, 'inset:0'),
              'text covered, button not': (cover, 'left:0;top:0;width:100vw;height:%dpx'),
              'masked': ("document.documentElement.style.maskImage = 'linear-gradient(transparent, transparent)'", None)}
    with without_consent(d) as ext:
        page, options = d.current_window_handle, zen.wait(d, lambda: [t for t in d.window_handles if t != d.current_window_handle])[0]
        d.get(f'{PAGES}/basic.html')
        ask_by_icon(d)
        wait_notice(d)
        readable(d)
        at = middle(d, q(d, '[data-testid=agree]'))
        for name, (js, arg) in tricks.items():
            d.execute_script(js, arg and (arg % (at[1] - 14) if '%' in arg else arg))
            time.sleep(0.4)
            d.click_at(*at)
            new = wait(d, lambda: [w for w in d.window_handles if w not in (page, options)], 3, f'{name}: the question does not come again')
            nothing_sent(f'while the notice was {name}')
            assert stored(ext) is None, f'{name}: consent stored'
            d.switch_to.window(new[0])
            wait(d, lambda: d.find_elements(By.ID, 'consent'), msg='no notice in the options page')
            d.close()
            d.switch_to.window(page)
            wait_notice(d)
            d.execute_script("document.getElementById('cover')?.remove(); document.documentElement.style.cssText = ''")
            wait(d, lambda: (d.execute_script('return document.documentElement.dataset.burbujaVisible') or '').startswith('true'), 3, 'not visible again')
            if name == 'covered':
                d.click_at(*at)
                time.sleep(0.3)
                assert stored(ext) is None and len(d.window_handles) == 2 and notice(d), f'{name}: a click at once was taken for an answer'
        time.sleep(0.7)
        d.click_at(*at)
        wait_result(d)
        assert stored(ext) == 1


def consent_elsewhere(d):
    """A page with a filter of its own: the browser never calls the notice visible. The button leads to the options page, and
    after the answer there the translation comes by itself."""
    with without_consent(d) as ext:
        page = d.current_window_handle
        before = set(d.window_handles)
        d.get(f'{PAGES}/basic.html')
        d.execute_script("document.documentElement.style.filter = 'sepia(0.2)'")
        def ask():
            time.sleep(1.1)
            q(d, '[data-testid=agree]').click()
            d.switch_to.window(wait(d, lambda: set(d.window_handles) - before, 3, 'the user is stuck').pop())
            n = wait(d, lambda: d.find_elements(By.ID, 'consent'), msg='no notice in the options page')[0]
            for word in ('Google', 'Microsoft Bing', 'DeepL'):
                assert word in n.text, n.text
            return n.find_elements(By.CSS_SELECTOR, 'button')
        ask_by_icon(d)
        wait_notice(d)
        no = ask()[1]
        d.save_screenshot(f'{OUT}/consent-elsewhere.png')
        no.click()
        wait(d, lambda: set(d.window_handles) == before, 3, '"Not now" does not close the tab')
        d.switch_to.window(page)
        wait_notice(d)
        assert stored(ext) is None
        yes = ask()[0]
        yes.click()
        time.sleep(0.2)
        assert stored(ext) is None, 'a click that came with the tab was taken for an answer'
        time.sleep(0.7)
        yes.click()
        wait(d, lambda: set(d.window_handles) == before, 3, 'the tab stays after the answer')
        d.switch_to.window(page)
        assert 'cómo' in wait_result(d).text.lower() and stored(ext) == 1
        nothing = [r for r in MOCK.full if 'Dzie' not in r]
        assert len(MOCK.full) == 1 and not nothing, MOCK.full


def consent_scaled_pages(d):
    """A zoom, or a transform that only moves and enlarges, hides nothing: the button works where it is."""
    for css in ('zoom: 1.25', 'transform: translate(40px, 30px) scale(1.1); transform-origin: 0 0'):
        with without_consent(d) as ext:
            d.get(f'{PAGES}/basic.html')
            d.execute_script('document.documentElement.style.cssText = arguments[0]', css)
            ask_by_icon(d)
            wait_notice(d)
            readable(d)
            q(d, '[data-testid=agree]').click()
            wait_result(d)
            assert stored(ext) == 1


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
