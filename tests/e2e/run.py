"""Zen/Firefox e2e: temporary add-on install + real selection/click on local fixture pages."""
import os, re, sys, time, glob, zipfile, io, traceback, threading, functools
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service

OUT = '/app/.output/e2e'
ENGINES = os.environ.get('E2E_ENGINES', 'replay')  # replay | record | live


def xpi() -> str:
    src = '/app/.output/firefox-mv2'
    path = f'{OUT}/burbuja-test.xpi'
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in glob.glob(f'{src}/**', recursive=True):
            if os.path.isfile(f):
                z.write(f, os.path.relpath(f, src))
    return path


def driver(prefs={}):
    o = Options()
    o.binary_location = os.environ['BROWSER_BIN']
    o.add_argument('-headless')
    o.set_preference('intl.locale.requested', 'en-US')
    o.set_preference('intl.accept_languages', 'es-ES, es, en')
    o.set_preference('extensions.experiments.enabled', False)
    o.set_preference('devtools.console.stdout.content', True)
    # fixed internal UUID so tests can open moz-extension://…/options.html
    o.set_preference('extensions.webextensions.uuids', '{"burbuja@akunito.com":"0b0b0b0b-0000-4000-8000-000000000001"}')
    o.set_preference('devtools.console.stdout.chrome', True)
    o.set_preference('ui.useOverlayScrollbars', 0)  # headless Zen 1.27.1b has overlay scrollbars, 1.22.1b had not (measured)
    for k, v in prefs.items():
        o.set_preference(k, v)
    if ENGINES != 'live':
        o.accept_insecure_certs = True  # engine hosts answer from tests/e2e/engines_mock.py with a self-signed cert
    # --allow-system-access: chrome context, used to open moz-extension:// pages
    svc = Service('/usr/local/bin/geckodriver', log_output=f'{OUT}/geckodriver.log', service_args=['--allow-system-access'])
    d = webdriver.Firefox(options=o, service=svc)
    d.set_window_size(1280, 900)
    return d


class Pages(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/slow.js':  # keeps the page around it from being loaded
            time.sleep(2.5)
        super().do_GET()


def serve_pages():
    # content scripts are not injected into file:// pages in Zen 1.22 (measured), so pages go over local HTTP
    h = functools.partial(Pages, directory='/app/tests/e2e/pages')
    h.log_message = lambda *a, **k: None
    srv = ThreadingHTTPServer(('127.0.0.1', 8765), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()


def main(names):
    serve_pages()
    mock = None
    if ENGINES != 'live':
        from tests.e2e.engines_mock import Mock
        mock = Mock(ENGINES).start()
    import tests.e2e.cases as cases
    import tests.e2e.cases_more as more
    more.MOCK = mock
    log = open(f'{OUT}/geckodriver.log', 'w+', encoding='utf-8', errors='replace')  # selenium appends to it
    d = driver()
    failed = 0
    try:
        addon = d.install_addon(xpi(), temporary=True)
        print('addon installed:', addon, '| browser', d.capabilities.get('browserName'), d.capabilities.get('browserVersion'), '| engines', ENGINES)
        default = cases.BLOCKED if os.environ.get('E2E_BLOCK_GOOGLE') == '1' else cases.ALL + more.ALL
        for name in names or default:
            t0 = time.perf_counter()
            try:
                (getattr(more, name, None) if name in more.ALL else getattr(cases, name))(d)
                # the log has every console, pages and background, with other letters than ASCII as \u0144 or \xE1
                lines = re.sub(r'\\(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2}))', lambda m: chr(int(m[1] or m[2], 16)), log.read()).splitlines()
                said = [line for line in lines if any(t in line for t in more.TEXTS)]
                assert not said, f'text of the user in the console: {said}'
                print(f'PASS {name} ({time.perf_counter()-t0:.2f}s)')
            except Exception:
                failed += 1
                d.save_screenshot(f'{OUT}/{name}.png')
                print(f'FAIL {name}\n{traceback.format_exc()}')
    finally:
        d.quit()
    if mock and mock.mode == 'record':
        mock.save()
        print(f'recorded {mock.recorded} engine replies into tests/e2e/fixtures/engines.json')
    if mock and mock.misses:
        failed += 1
        for k in sorted(set(mock.misses)):
            print(f'MISS {k[:200]}')
        print('FAIL engine replies not recorded (replay) or not 2xx (record): E2E_ENGINES=record ./scripts/e2e <cases> (live calls), review and commit the fixture')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main(sys.argv[1:])
