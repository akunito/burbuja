"""0.1.0 (self-distributed, polls updates.json) -> first AMO version -> the next one from AMO: `./scripts/e2e migration`.

Real: the Mozilla-signed 0.1.0 xpi, the browser's own periodic update check, the release package, and updates.json as
scripts/ci/updates-json.mjs writes it, update_hash included (scripts/e2e runs it with fake_amo.mjs). Faked: the servers
(127.0.0.2, container without network) and the new versions' signature, because only AMO can sign them: signature
enforcement is off after 0.1.0 is installed, which release Firefox does not allow and Zen does."""
import hashlib, io, json, os, ssl, sys, threading, time, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from tests.e2e import cases, run
from tests.e2e.engines_mock import CERT, KEY

ID = 'burbuja@akunito.com'
OLD = '/app/.output/e2e/burbuja-0.1.0.xpi'
NEW_VERSION = json.load(open('/app/package.json'))['version']
NEXT_VERSION = NEW_VERSION + '.1'
AMO_FILE = 'https://addons.mozilla.org/firefox/downloads/file/1/burbuja-{}.xpi'


def repack(path, version):
    out = io.BytesIO()
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as b:
        for n in a.namelist():
            data = a.read(n)
            if n == 'manifest.json':
                data = json.dumps({**json.loads(data), 'version': version}).encode()
            b.writestr(n, data)
    return out.getvalue()


class Servers:
    def __init__(self):
        new = f'/app/.output/burbuja-{NEW_VERSION}-firefox.zip'
        self.log = []
        self.amo_offers = NEW_VERSION
        self.xpi = {NEW_VERSION: open(new, 'rb').read(), NEXT_VERSION: repack(new, NEXT_VERSION)}

    def answer(self, host, path):
        def updates(v):
            return json.dumps({'addons': {ID: {'updates': [{'version': v, 'update_link': AMO_FILE.format(v)}]}}}).encode()
        if host == 'akunito.github.io' and path == '/burbuja/updates.json':
            return 'application/json', open('/app/.output/e2e/updates.json', 'rb').read()
        if host.startswith('versioncheck') and ID.replace('@', '%40') in path or host.startswith('versioncheck') and ID in path:
            return 'application/json', updates(self.amo_offers)
        for v, data in self.xpi.items():
            if host == 'addons.mozilla.org' and path.endswith(f'burbuja-{v}.xpi'):
                return 'application/x-xpinstall', data
        return None

    def start(self):
        me = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                host = (self.headers.get('Host') or '').split(':')[0]
                a = me.answer(host, self.path)
                if 'burbuja' in self.path:
                    me.log.append(f'{host}{self.path.split("?")[0]}')
                self.send_response(200 if a else 404)
                self.send_header('Content-Type', a[0] if a else 'text/plain')
                self.send_header('Content-Length', str(len(a[1]) if a else 0))
                self.end_headers()
                if a:
                    self.wfile.write(a[1])

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(('127.0.0.2', 443), H)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(CERT, KEY)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return self


def chrome(d, script, *args):
    with d.context(d.CONTEXT_CHROME):
        return d.execute_script(script, *args)


def addon(d):
    with d.context(d.CONTEXT_CHROME):
        return d.execute_async_script("""
            const done = arguments[arguments.length - 1];
            ChromeUtils.importESModule('resource://gre/modules/AddonManager.sys.mjs').AddonManager.getAddonByID(arguments[0])
              .then(a => done(a && { version: a.version, signed: a.signedState, active: a.isActive, temporary: a.temporarilyInstalled }), e => done(String(e)));""", ID)


def periodic_check(d, expect):
    # AddonManagerPrivate.backgroundUpdateCheck() is what the daily timer calls, consent handling included.
    chrome(d, "ChromeUtils.importESModule('resource://gre/modules/AddonManager.sys.mjs').AddonManagerPrivate.backgroundUpdateCheck()")
    cases.wait(d, lambda: (addon(d) or {}).get('version') == expect and addon(d)['active'], 20, f'no update to {expect}: {addon(d)}')
    print('   after the periodic check:', addon(d))


def settings(d):
    cases.goto_options(d)
    cases.wait(d, lambda: d.find_elements(By.ID, 'deepl'))
    return {i: cases.opt(d, f'#{i}').get_attribute('value') for i in ('target', 'second', 'deepl', 'excl', 'max')}


def migration(d, srv):
    entry = json.load(open('/app/.output/e2e/updates.json'))['addons'][ID]['updates'][-1]
    assert entry == {'version': NEW_VERSION, 'update_link': AMO_FILE.format(NEW_VERSION), 'update_hash': 'sha256:' + hashlib.sha256(srv.xpi[NEW_VERSION]).hexdigest()}, entry
    d.install_addon(OLD, temporary=False)
    a = addon(d)
    print('   installed:', a)
    assert a['version'] == '0.1.0' and a['signed'] == 2 and not a['temporary'], a
    settings(d)
    cases.set_select(d, '#target', 'fr')
    cases.opt(d, '#deepl').send_keys('e2e-key:fx', Keys.TAB)
    cases.opt(d, '#excl').send_keys('example.com', Keys.TAB)
    time.sleep(0.5)
    before = settings(d)
    assert before['target'] == 'fr' and before['deepl'] == 'e2e-key:fx' and before['excl'] == 'example.com', before
    d.get('about:blank')

    chrome(d, "Services.prefs.setBoolPref('xpinstall.signatures.required', false)")
    periodic_check(d, NEW_VERSION)
    assert srv.log == ['akunito.github.io/burbuja/updates.json', f'addons.mozilla.org/firefox/downloads/file/1/burbuja-{NEW_VERSION}.xpi'], srv.log
    after = settings(d)
    assert after == before, f'{before} -> {after}'
    print('   settings kept:', after)
    assert cases.opt(d, '#deepl-consent').is_displayed(), '0.1.0 never asked for the key consent: the options page must say so'
    d.get('about:blank')

    # update_url is gone: the same check now asks AMO, never updates.json again
    srv.log.clear()
    srv.amo_offers = NEXT_VERSION
    periodic_check(d, NEXT_VERSION)
    assert srv.log and all('mozilla.org' in x for x in srv.log), srv.log
    print('   asked only:', srv.log)
    assert settings(d) == before


def main():
    srv = Servers().start()
    d = run.driver({
        'xpinstall.signatures.required': True, 'extensions.update.enabled': True, 'extensions.update.autoUpdateDefault': True,
        'extensions.update.background.url': 'https://versioncheck-bg.addons.mozilla.org/update/VersionCheck.php?id=%ITEM_ID%&version=%ITEM_VERSION%',
        # the fake servers have no public certificate
        'extensions.update.requireBuiltInCerts': False, 'extensions.install.requireBuiltInCerts': False,
    })
    try:
        migration(d, srv)
        print('PASS migration')
    except Exception:
        print('requests:', srv.log)
        d.save_screenshot(f'{run.OUT}/migration.png')
        raise
    finally:
        d.quit()


if __name__ == '__main__':
    main()
