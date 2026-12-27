"""Engine endpoints for the e2e. scripts/e2e points the engine hosts at 127.0.0.2 (--add-host) and the browser
accepts the self-signed cert (acceptInsecureCerts), so the built add-on talks to this server unchanged.
replay: answer from tests/e2e/fixtures/engines.json; a request with no recording is a MISS and fails the run.
record: forward to the real host (IPs resolved on the host, E2E_UPSTREAM) and save the 2xx replies; any other
status is a MISS. The cases can make a host fail, hang or answer late, and read what was asked."""
import base64, hashlib, http.client, json, os, select, socket, ssl, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote_plus

FIXTURES = '/app/tests/e2e/fixtures/engines.json'
CERT, KEY = '/etc/burbuja-e2e/cert.pem', '/etc/burbuja-e2e/key.pem'
FORWARD = ('Content-Type', 'User-Agent', 'Accept')


def key(method: str, host: str, path: str, body: bytes) -> str:
    k = f'{method} {host}{path}'
    return k + ' #' + hashlib.sha256(body).hexdigest()[:16] if body else k


class _Upstream(http.client.HTTPSConnection):
    """TLS to a fixed IP with the real host as SNI: inside the container the name resolves to the mock."""

    def __init__(self, host: str, ip: str):
        super().__init__(host, 443, timeout=15, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        self.sock = self._context.wrap_socket(socket.create_connection((self._ip, 443), self.timeout), server_hostname=self.host)


class Mock:
    def __init__(self, mode: str):
        self.mode = mode
        self.misses: list[str] = []
        self.recorded = 0
        self.fail: dict[str, int] = {}  # host → status. 503 and 429 also make the add-on leave the engine alone for 60 s while its background runs, 456 of DeepL for an hour
        self.hang: set[str] = set()  # hosts that never answer
        self.drop: dict[str, int] = {}  # host → how many new connections are closed without an answer; on a used one a browser asks again by itself
        self.late: list[float] = []  # seconds that the next requests wait, one each
        self.gone: list[str] = []  # hosts of late requests that the add-on gave up before the answer
        self.seen: list[str] = []  # 'METHOD host/path' without the query
        self.full: list[str] = []  # the same requests with their query and body
        self.made_up = ''  # words of a translation that a case made up: its voice may still be asked for when the case is over, and that is no miss
        self.lock = threading.Lock()
        try:
            with open(FIXTURES, encoding='utf-8') as f:
                self.db = json.load(f)
        except FileNotFoundError:
            self.db = {}
        self.upstream = dict(p.split('=', 1) for p in os.environ.get('E2E_UPSTREAM', '').split(',') if '=' in p)

    def handle(self, h: BaseHTTPRequestHandler):
        body = h.rfile.read(int(h.headers.get('Content-Length') or 0))
        host = (h.headers.get('Host') or '').split(':')[0]
        self.seen.append(f"{h.command} {host}{h.path.split('?')[0]}")
        self.full.append(f'{h.command} {host}{unquote_plus(h.path)} {body.decode(errors="replace")}')
        with self.lock:
            wait = self.late.pop(0) if self.late else 0
        new = not hasattr(h, 'used')
        h.used = True
        if self.drop.get(host):
            self.drop[host] -= new
            h.close_connection = True
            return
        if host in self.hang:
            time.sleep(20)
            h.close_connection = True
            return
        if status := self.fail.get(host):
            h.send_response(status)
            h.send_header('Content-Length', '0')
            h.end_headers()
            return
        time.sleep(wait)
        if wait and select.select([h.connection], [], [], 0)[0]:  # closed: a browser sends nothing more on it before the answer
            self.gone.append(host)
        k = key(h.command, host, h.path, body)
        if (h.headers.get('Origin') or '').startswith('moz-extension'):  # src/engines/types.ts ANONYMOUS
            with self.lock:
                self.misses.append(f'{k} (Origin gives the engine this installation\'s permanent uuid)')
        rec = self.db.get(k)
        if self.mode == 'record':
            rec = self.fetch(h, host, body)
            with self.lock:
                if 200 <= rec['status'] < 300:
                    self.db[k] = rec
                    self.recorded += 1
                else:  # an error reply would be replayed for ever: not stored, fails the run
                    self.misses.append(f'{k} (upstream {rec["status"]})')
        elif rec is None:
            if not (self.made_up and self.made_up in unquote_plus(h.path)):
                with self.lock:
                    self.misses.append(k)
            h.send_response(502)
            h.send_header('Content-Length', '0')
            h.end_headers()
            return
        data = base64.b64decode(rec['b64']) if 'b64' in rec else rec['text'].encode()
        h.send_response(rec['status'])
        h.send_header('Content-Type', rec['type'])
        h.send_header('Content-Length', str(len(data)))
        try:
            h.end_headers()
            h.wfile.write(data)
        except OSError:  # the add-on gave the request up while it was late
            h.close_connection = True

    def fetch(self, h: BaseHTTPRequestHandler, host: str, body: bytes) -> dict:
        c = _Upstream(host, self.upstream[host])
        try:
            c.request(h.command, h.path, body=body or None, headers={n: h.headers[n] for n in FORWARD if h.headers.get(n)})
            r = c.getresponse()
            data = r.read()
            t = r.getheader('Content-Type', 'application/octet-stream')
        finally:
            c.close()
        textual = 'json' in t or t.startswith('text/')
        return {'status': r.status, 'type': t, **({'text': data.decode()} if textual else {'b64': base64.b64encode(data).decode()})}

    def well(self):
        """Every host answers again."""
        self.fail.clear()
        self.hang.clear()
        self.drop.clear()
        self.late.clear()
        self.gone.clear()

    def save(self):
        with open(FIXTURES, 'w', encoding='utf-8') as f:
            json.dump(self.db, f, ensure_ascii=False, indent=1, sort_keys=True)
            f.write('\n')

    def start(self):
        mock = self

        class H(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def do_GET(self):
                mock.handle(self)

            do_POST = do_GET

            def log_message(self, *a):
                pass

        class Server(ThreadingHTTPServer):
            def finish_request(self, request, client_address):
                # In the thread of the connection: in accept() one that the browser opens ahead and says nothing on holds up all others.
                try:
                    request.do_handshake()
                except OSError:  # closed without a word
                    return
                super().finish_request(request, client_address)

        srv = Server(('127.0.0.2', 443), H)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(CERT, KEY)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return self
