"""tests/e2e/engines_mock.py in replay mode, with a switch per host and a log of what arrived."""
from tests.e2e.engines_mock import Mock


class ChromeMock(Mock):
    def __init__(self):
        super().__init__('replay')
        self.down: set[str] = set()  # hosts that answer 503
        self.seen: list[str] = []  # 'METHOD host/path' without the query

    def handle(self, h):
        host = (h.headers.get('Host') or '').split(':')[0]
        self.seen.append(f"{h.command} {host}{h.path.split('?')[0]}")
        if host in self.down:
            h.rfile.read(int(h.headers.get('Content-Length') or 0))
            h.send_response(503)
            h.send_header('Content-Length', '0')
            h.end_headers()
            return
        super().handle(h)
