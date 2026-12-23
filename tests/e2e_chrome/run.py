"""Brave/Chromium e2e of the Chrome MV3 build: the cases of tests/e2e/cases.py plus the Chrome-only ones in cases.py here."""
import functools, json, os, sys, threading, time, traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from tests.e2e_chrome.cdp import Brave

OUT = '/app/.output/e2e-chrome'
EXT = '/app/.output/chrome-mv3-e2e'
ENGINES = os.environ.get('E2E_ENGINES', 'replay')  # replay | live
# base64(sha256(SPKI)) of the mock's certificate: the browser trusts this one key only, every other TLS check stays on
SPKI = os.environ.get('E2E_SPKI', '')
CSP = "default-src 'none'; script-src 'none'; style-src 'none'; img-src 'none'; media-src 'none'; connect-src 'none'; frame-src 'none'; sandbox allow-same-origin allow-scripts"


class Pages(SimpleHTTPRequestHandler):
    """tests/e2e/pages; the same files under /csp/ with a policy that forbids everything."""

    def do_GET(self):
        if self.path == '/slow.js':  # keeps the page around it from being loaded
            time.sleep(2.5)
        super().do_GET()

    def translate_path(self, path):
        return super().translate_path(path.removeprefix('/csp'))

    def end_headers(self):
        if self.path.startswith('/csp/'):
            self.send_header('Content-Security-Policy', CSP)
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, *a):
        pass


def serve_pages():
    srv = ThreadingHTTPServer(('127.0.0.1', 8765), functools.partial(Pages, directory='/app/tests/e2e/pages'))
    threading.Thread(target=srv.serve_forever, daemon=True).start()


def wait_content_script(d):
    """The content script runs at document_idle, which may come after the load event: a pointerup before that is lost. It leaves
    documents that are not HTML alone."""
    end = time.monotonic() + 5
    while d.js('return location.protocol.startsWith("http") && document.documentElement instanceof HTMLElement && document.documentElement.dataset.burbuja !== "loaded"'):
        if time.monotonic() > end:
            raise AssertionError('content script did not load')
        time.sleep(0.01)


def driver(args=(), log='brave.log', updates=False, lang='en-US'):
    """updates: let Brave fetch its components, so Shields has its block lists (scripts/sites); here there is no network."""
    # intl.accept_languages: the add-on's default target follows it, as in the Zen run. lang: the interface. On Linux
    # it comes from LANGUAGE; --lang alone changes the add-on's messages but not i18n.getUILanguage()
    prefs = {'intl': {'accept_languages': 'es-ES,es,en', 'selected_languages': 'es-ES,es,en'}}
    offline = [] if updates else ['--disable-background-networking', '--disable-component-update']
    return Brave(os.environ['BROWSER_BIN'], [f'--lang={lang}', '--disable-sync', f'--ignore-certificate-errors-spki-list={SPKI}', *offline, *args], prefs, f'{OUT}/{log}', env={'LANGUAGE': lang})


def load_extension(d, incognito=False):
    return d.cdp('Extensions.loadUnpacked', {'path': EXT, 'enableInIncognito': incognito}, browser=True)['id']


def give_consent(d, ext_id):
    """What the button on our page stores: without it the bubble asks instead of translating."""
    d.get(f'chrome-extension://{ext_id}/options.html')
    d.main_world('chrome.storage.local.set({ consent: 1 })')


def our_errors(d):
    """Uncaught exceptions and console errors of the add-on's own code in the pages since the last call."""
    out = []
    with d.pipe.cond:
        events, d.pipe.events[:] = list(d.pipe.events), []
    for e in events:
        p = e.get('params', {})
        if e['method'] == 'Runtime.exceptionThrown':
            x = p['exceptionDetails']
            text = str(x)
            if 'chrome-extension://' in text:
                out.append((x.get('exception', {}).get('description') or x['text']).split('\n')[0])
        elif e['method'] == 'Runtime.consoleAPICalled' and p['type'] in ('error', 'assert') and 'chrome-extension://' in str(p.get('stackTrace')):
            out.append('console.error: ' + ' '.join(str(a.get('value', a.get('description'))) for a in p['args'])[:300])
    return out


def consoles(d):
    """What was written to the consoles of the pages since our_errors(), and of the worker that runs now: a new session gets
    what a console already holds. Attached for a moment only, because a worker with a debugger never goes idle."""
    with d.pipe.cond:
        said = [e['params'] for e in d.pipe.events if e['method'] == 'Runtime.consoleAPICalled']
    for t in d.targets('service_worker'):
        s = d.cdp('Target.attachToTarget', {'targetId': t['targetId'], 'flatten': True}, browser=True)['sessionId']
        with d.pipe.cond:
            n = len(d.pipe.events)
        d.pipe.send('Runtime.enable', session=s)
        with d.pipe.cond:
            said += [e['params'] for e in d.pipe.events[n:] if e['method'] == 'Runtime.consoleAPICalled']
        d.cdp('Target.detachFromTarget', {'sessionId': s}, browser=True)
    return [json.dumps(p['args'], ensure_ascii=False) for p in said]


def main(names):
    serve_pages()
    mock = None
    if ENGINES != 'live':
        from tests.e2e_chrome.mock import ChromeMock
        mock = ChromeMock().start()
    import tests.e2e_chrome.cases as cases
    t = time.perf_counter()
    d = driver()
    failed = 0
    try:
        cases.setup(d, load_extension(d), mock)
        give_consent(d, cases.EXT_ID)
        d.scripts_ready = wait_content_script
        print('addon installed:', cases.EXT_ID, '| browser', d.caps['browserVersion'], '| engines', ENGINES, f'| ready in {time.perf_counter()-t:.2f}s')
        for name in names or (cases.BLOCKED if os.environ.get('E2E_BLOCK_GOOGLE') == '1' else cases.ALL):
            t0 = time.perf_counter()
            try:
                our_errors(d)
                cases.get(name)(d)
                said = [t for t in consoles(d) if any(x in t for x in cases.more.TEXTS)]
                assert not said, f'text of the user in the console: {said}'
                errors = our_errors(d)
                assert name in cases.ERRORS_EXPECTED or not errors, f'errors from the add-on: {errors}'
                print(f'PASS {name} ({time.perf_counter()-t0:.2f}s)')
            except Exception:
                failed += 1
                text = traceback.format_exc()
                try:
                    d.save_screenshot(f'{OUT}/{name}.png')
                    d.reset()
                except Exception as e:
                    text += f'\n(no screenshot or reset: {e})'
                print(f'FAIL {name}\n{text}')
    finally:
        d.quit()
    if mock and mock.misses:
        failed += 1
        for k in sorted(set(mock.misses)):
            print(f'MISS {k[:200]}')
        print('FAIL engine replies not recorded: record them with the Zen run (E2E_ENGINES=record ./scripts/e2e <cases>), both builds send the same requests')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main(sys.argv[1:])
