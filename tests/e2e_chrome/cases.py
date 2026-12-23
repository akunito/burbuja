"""Chrome-only cases, and the few helpers of tests/e2e/cases.py that need the browser's own API there."""
import contextlib
import re
import time
import tests.e2e.cases as zen
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select
from tests.e2e.cases import PAGES, open_panel, opt, q, select_paragraph, set_deepl_key, set_select, wait, wait_result

OUT = zen.OUT = '/app/.output/e2e-chrome'
EXT_ID = ''
MOCK = None

# Chrome has no data-collection consent: the key is saved without a prompt (deepl_key below)
FIREFOX_ONLY = {'options_deepl_consent', 'deepl_first_without_consent'}
OWN = ['shields', 'strict_csp', 'copy_on_http', 'shortcut_key', 'listen_fallback', 'deepl_key', 'sw_stopped', 'sw_stopped_settings', 'sw_stopped_deepl', 'sw_stopped_listen']
ALL = [n for n in zen.ALL if n not in FIREFOX_ONLY] + OWN
BLOCKED = zen.BLOCKED
ERRORS_EXPECTED: set[str] = set()


def get(name):
    return globals()[name] if name in OWN or name in EXTRA or name == 'listen' else getattr(zen, name)


def setup(d, ext_id, mock):
    global EXT_ID, MOCK
    EXT_ID, MOCK = ext_id, mock
    zen.goto_options = goto_options
    zen.hidpi = lambda d, on: d.set_window_size(1280, 900)
    zen.command_page = command_page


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
    MOCK.down.add('translate.google.com')
    try:
        q(d, '[data-testid=listen]').click()
        wait(d, lambda: d.execute_script('return document.documentElement.dataset.burbujaTts') == 'tts-failed', msg='no failed download')
        wait(d, lambda: not listening(d), 10, 'listen button stuck after the fallback voice')
    finally:
        MOCK.down.clear()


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


def translate_with_fresh_worker(d):
    d.get(f'{PAGES}/basic.html')
    select_paragraph(d, 'pl')
    icon = wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
    stop_worker(d)
    MOCK.seen.clear()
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
    """A fresh worker waits for the stored key before its first translation."""
    goto_options(d)
    set_deepl_key(d, 'e2e-key:fx')
    wait(d, lambda: not opt(d, '#deepl-save').is_enabled(), msg='key not saved')
    try:
        zen.move_deepl(d, 1, 3)
        _, engine = translate_with_fresh_worker(d)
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


# --- on demand, not in ALL

EXTRA = ['sw_real_idle', 'updated_under_open_page']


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
