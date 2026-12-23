"""The zip for the Chrome Web Store, exactly as it is, in the browser. Run by scripts/release-chrome after its checks.

Not the WXT_E2E build: the shadow root is closed and there are no marks, so the bubble is read through CDP."""
import glob, json, shutil, sys, tempfile, time, zipfile
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from tests.e2e.cases import PAGES, select_paragraph, wait
from tests.e2e_chrome.mock import ChromeMock
from tests.e2e_chrome.run import OUT, driver, our_errors, serve_pages


def load(d, path):
    """(id, what the browser's own extensions page reports, the shortcut the command got)"""
    ext = d.cdp('Extensions.loadUnpacked', {'path': path}, browser=True)['id']
    d.get('chrome://extensions/')
    info = d.main_world(f'chrome.developerPrivate.getExtensionInfo({json.dumps(ext)})')
    reports = [e.get('message', str(e)) if isinstance(e, dict) else e for k in ('installWarnings', 'manifestErrors', 'runtimeErrors') for e in info.get(k) or []]
    keys = [c['keybinding'] for c in info['commands'] if c['isActive'] and c['keybinding']] if info.get('commands') else []
    return ext, info, reports, keys


def bubble(d, test_id):
    """The element with this data-testid inside the closed shadow root: its CDP node."""
    def find(n):
        a = n.get('attributes', [])
        if ('data-testid', test_id) in zip(a[::2], a[1::2]):
            return n
        for c in (*n.get('children', ()), *n.get('shadowRoots', ())):
            if r := find(c):
                return r
    return find(d.cdp('DOM.getDocument', {'depth': -1, 'pierce': True})['root'])


def text(n):
    return n.get('nodeValue', '') + ''.join(map(text, n.get('children', ())))


def main():
    zips = glob.glob('/app/.output/burbuja-*-chrome.zip')
    with open('/app/package.json', encoding='utf-8') as f:
        version = json.load(f)['version']
    path = f'/app/.output/burbuja-{version}-chrome.zip'
    assert path in zips, f'no {path}: run scripts/release-chrome'
    good, broken = tempfile.mkdtemp(), tempfile.mkdtemp()
    zipfile.ZipFile(path).extractall(good)
    shutil.copytree(good, broken, dirs_exist_ok=True)
    with open(f'{broken}/manifest.json', encoding='utf-8') as f:
        m = json.load(f)
    m['not_a_key'] = 1
    m['commands']['translate-selection']['suggested_key']['default'] = 'Alt+Shift+T'
    with open(f'{broken}/manifest.json', 'w', encoding='utf-8') as f:
        json.dump(m, f)

    serve_pages()
    mock = ChromeMock().start()
    d = driver(log='package.log')
    try:
        d.get('chrome://extensions/')
        d.main_world('chrome.developerPrivate.updateProfileConfiguration({ inDeveloperMode: true })')  # errors are collected only then

        # the probe itself first: a manifest with a wrong key and Chrome's own shortcut must show up as such
        ext, _, reports, keys = load(d, broken)
        assert reports and not keys, f'a broken package was not noticed: {reports} {keys}'
        print(f'broken copy: {reports}, shortcut {keys}')
        d.cdp('Extensions.uninstall', {'id': ext}, browser=True)

        ext, info, reports, keys = load(d, good)
        assert not reports, reports
        assert keys == ['Alt+Shift+Y'] or keys == ['Shift+Alt+Y'], f'shortcut {keys}'
        assert info['version'] == version and info['state'] == 'ENABLED', info
        print(f'loaded {info["name"]} {info["version"]} in {d.caps["browserVersion"]}: no warnings, no errors, shortcut {keys[0]}')

        our_errors(d)
        d.get(f'{PAGES}/basic.html')
        time.sleep(0.5)  # no mark of the content script in this build
        select_paragraph(d, 'pl')
        ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('Y').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
        ask = wait(d, lambda: bubble(d, 'ask-open'), msg='the shortcut did not bring the question')
        page = d.current_window_handle
        time.sleep(0.3)  # the opening animation: 120 ms
        x0, y0, x1, _, _, y1, *_ = d.cdp('DOM.getBoxModel', {'backendNodeId': ask['backendNodeId']})['model']['content']
        d.click_at((x0 + x1) / 2, (y0 + y1) / 2)
        notice = lambda: [t['targetId'] for t in d.targets('page') if t['url'].startswith(f'chrome-extension://{ext}/options.html#consent')]
        d.switch_to.window(wait(d, notice, msg='the button in the bubble did not open the notice')[0])
        n = wait(d, lambda: d.find_elements(By.ID, 'consent'), msg='no notice on our page')[0]
        assert all(x in n.text for x in ('Google', 'Microsoft Bing', 'DeepL')), n.text
        time.sleep(0.6)  # the button does nothing in the first half second
        assert not mock.seen, f'sent before the consent: {mock.seen}'
        n.find_element(By.CSS_SELECTOR, 'button').click()
        wait(d, lambda: not notice(), msg='our page stays after the answer')
        d.switch_to.window(page)
        out = text(wait(d, lambda: bubble(d, 'out'), msg='no translation after the consent'))
        time.sleep(0.3)
        d.save_screenshot(f'{OUT}/package.png')
        d.get('chrome://extensions/')
        late = d.main_world(f'chrome.developerPrivate.getExtensionInfo({json.dumps(ext)})')
        errors = our_errors(d) + (late.get('runtimeErrors') or [])
        assert not errors and not mock.misses, (errors, mock.misses)
        print(f'shortcut → question → notice on our page → agree → {out!r}, no errors')
    finally:
        d.quit()


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f'FAIL package in the browser: {type(e).__name__}: {e}')
        sys.exit(1)
