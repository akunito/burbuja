"""Pictures of the Chrome Web Store page (docs/chrome-listing.md, Images). Run by scripts/store-images.

The bubble shows only recorded replies: tests/e2e/fixtures/engines.json and, for the English sentence, tests/fixtures. A text
without a recording fails the run. No recording goes into English, so both sets translate into Spanish."""
import base64, functools, io, json, os, threading, time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from PIL import Image
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
import tests.e2e.cases as zen
import tests.e2e_chrome.cases as cases
from tests.e2e.cases import from_label, open_panel, q, wait, wait_result
from tests.e2e_chrome.mock import ChromeMock
from tests.e2e_chrome.run import OUT, driver, give_consent, load_extension, our_errors, wait_content_script

DIR = f'{OUT}/store'
SITE = 'http://127.0.0.1:8766'
HERE = '/app/tests/e2e_chrome/store'
W, H = 1280, 800
ENGLISH = 'Good morning, how are you?'


class Files(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        return {'/icon.svg': '/app/assets-src/icon.svg', '/bubble.png': f'{DIR}/.bubble.png'}.get(path) or super().translate_path(path)

    def log_message(self, *a):
        pass


class StoreMock(ChromeMock):
    """Adds the captured reply for the English sentence under the request that the add-on sends for it."""

    def __init__(self):
        super().__init__()
        polish = next(k for k in self.db if 'source_language=auto&query.target_language=es' in k and 'Dzie%C5%84' in k)
        a, b = polish.index('query.text=') + len('query.text='), polish.index('&key=')
        with open('/app/tests/fixtures/google-en-es.json', encoding='utf-8') as f:
            text = f.read()
        assert json.loads(text)['sentences'][0]['orig'] == ENGLISH
        self.db[polish[:a] + ENGLISH.replace(' ', '+').replace(',', '%2C').replace('?', '%3F') + polish[b:]] = {'status': 200, 'type': 'application/json; charset=UTF-8', 'text': text}


def view(d, width):
    """The picture is always 1280×800 pixels; a narrower page means larger text."""
    d.cdp('Emulation.setDeviceMetricsOverride', {'width': width, 'height': width * H // W, 'deviceScaleFactor': W / width, 'mobile': False})


def grab(d, clip=None, alpha=False):
    if alpha:
        d.cdp('Emulation.setDefaultBackgroundColorOverride', {'color': {'r': 0, 'g': 0, 'b': 0, 'a': 0}})
    data = d.cdp('Page.captureScreenshot', {'format': 'png', **({'clip': clip} if clip else {})})['data']
    if alpha:
        d.cdp('Emulation.setDefaultBackgroundColorOverride', {})
    return Image.open(io.BytesIO(base64.b64decode(data)))


def save(im, name, size, mode='RGB'):
    im = im.convert(mode)
    assert im.size == size, f'{name}: {im.size}'
    im.save(f'{DIR}/{name}.png', optimize=True)
    print(f'{name}.png {im.size[0]}x{im.size[1]} {mode} {os.path.getsize(f"{DIR}/{name}.png")} bytes')


def shoot(d, name):
    time.sleep(0.4)  # the bubble's opening animation: 120 ms
    save(grab(d), name, (W, H))


def article(d, lang, top=None):
    d.get(f'{SITE}/{lang}.html')
    if top:
        d.execute_script("scrollTo({ top: document.getElementById(arguments[0]).getBoundingClientRect().top + scrollY - 24, behavior: 'instant' })", top)


def theme(d, name):
    cases.goto_options(d)
    d.main_world("chrome.storage.sync.set({ settings: { theme: '%s' } })" % name)


def screenshots(d, lang):
    first, other = ('en', 'pl') if lang == 'en' else ('pl', 'en')
    view(d, 640)

    article(d, lang)
    out = open_panel(d, first)
    print(f'   {from_label(d)}: {out.text!r}')
    shoot(d, f'{lang}-1-bubble')

    article(d, lang, 'word-top')
    ActionChains(d).double_click(d.find_element(By.ID, 'word')).perform()
    wait(d, lambda: q(d, '[data-testid=icon]')).click()
    wait_result(d)
    wait(d, lambda: q(d, '[data-testid=dict]'), msg='no dictionary')
    shoot(d, f'{lang}-2-dictionary')

    # on this bubble: high enough for the whole menu, which over a translation of one line covers the language bar
    q(d, '[data-testid=engine]').click()
    menu = wait(d, lambda: q(d, '.menu'))
    assert zen.rect(d, menu)[1] > zen.rect(d, q(d, '[data-testid=panel]'))[1], 'the engine menu is higher than the bubble'
    shoot(d, f'{lang}-3-engines')

    theme(d, 'light')
    article(d, lang, f'{other}-top')
    out = open_panel(d, other)
    print(f'   {from_label(d)}: {out.text!r}')
    shoot(d, f'{lang}-4-light')

    theme(d, 'dark')
    view(d, 840)
    cases.goto_options(d)
    d.find_elements(By.CSS_SELECTOR, '.engine')[2].find_elements(By.CSS_SELECTOR, 'button')[2].click()  # Test, on Bing
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.result.ok'), msg='the engine test did not answer')
    d.execute_script("document.activeElement.blur(); scrollTo({ top: 20, behavior: 'instant' })")
    d._move(2, 2)
    shoot(d, f'{lang}-5-options')


def icon(d):
    """Artwork 96×96, 16 transparent pixels around it. Drawn eight times larger and reduced: sharper than drawn at size."""
    view(d, 1024)
    d.get('about:blank')
    with open('/app/assets-src/icon.svg', encoding='utf-8') as f:
        d.main_world(f"document.body.style.margin = 0; document.body.innerHTML = {json.dumps(f.read())}; document.querySelector('svg').style.cssText = 'display:block;width:384px;height:384px'")
    big = grab(d, {'x': 0, 'y': 0, 'width': 384, 'height': 384, 'scale': 768 / 384 / (W / 1024)}, alpha=True).convert('RGBA')
    im = Image.new('RGBA', (128, 128), (0, 0, 0, 0))
    im.paste(big.resize((96, 96), Image.Resampling.LANCZOS), (16, 16))
    assert im.getchannel('A').getbbox() == (16, 16, 112, 112), im.getchannel('A').getbbox()
    save(im, 'store-icon-128', (128, 128), 'RGBA')


def tile(d):
    view(d, 640)
    article(d, 'en', 'pl-top')
    open_panel(d, 'pl')
    time.sleep(0.4)
    r = zen.rect(d, q(d, '[data-testid=panel]'))
    top = d.execute_script('return scrollY')  # a clip counts from the top of the document
    # Without the last row: it names an engine, and the tile may carry no brand of others.
    foot = zen.rect(d, q(d, '.foot'))[1]
    grab(d, {'x': r[0], 'y': r[1] + top, 'width': r[2] - r[0], 'height': foot - r[1], 'scale': 1}).save(f'{DIR}/.bubble.png')
    d.scripts_ready = None
    d.cdp('Emulation.setDeviceMetricsOverride', {'width': 440, 'height': 280, 'deviceScaleFactor': 2, 'mobile': False})
    d.get(f'{SITE}/tile.html')
    time.sleep(0.2)
    save(grab(d).convert('RGB').resize((440, 280), Image.Resampling.LANCZOS), 'promo-small-440x280', (440, 280))
    os.unlink(f'{DIR}/.bubble.png')


def main():
    os.makedirs(DIR, exist_ok=True)
    for f in os.listdir(DIR):
        os.unlink(f'{DIR}/{f}')
    threading.Thread(target=ThreadingHTTPServer(('127.0.0.1', 8766), functools.partial(Files, directory=HERE)).serve_forever, daemon=True).start()
    mock = StoreMock().start()
    for lang, locale in (('en', 'en-US'), ('es', 'es')):
        d = driver(['--disable-lcd-text', '--hide-scrollbars'], log=f'store-{lang}.log', lang=locale)
        try:
            cases.setup(d, load_extension(d), mock)
            give_consent(d, cases.EXT_ID)
            d.scripts_ready = wait_content_script
            screenshots(d, lang)
            if lang == 'en':
                tile(d)
                icon(d)
            errors = our_errors(d)
            assert not errors, errors
        finally:
            d.quit()
    assert not mock.misses, f'no recorded reply for: {mock.misses}'


if __name__ == '__main__':
    main()
