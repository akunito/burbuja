"""tests/e2e/closed.py in Brave, on the build of the gate: the consent is given on our page first."""
import time
from selenium.webdriver.common.by import By
import tests.e2e_chrome.run as run
from tests.e2e.closed import check, report
from tests.e2e_chrome.mock import ChromeMock
from tests.e2e_chrome.package import bubble

EXT = '/app/.output/chrome-mv3'


def main():
    run.serve_pages()
    mock = ChromeMock().start()
    d = run.driver(log='closed.log')

    def find(name):
        n = bubble(d, name)
        if not n:
            return None
        q = d.cdp('DOM.getContentQuads', {'backendNodeId': n['backendNodeId']})['quads'][0]
        return (q[0] + q[4]) / 2, (q[1] + q[5]) / 2
    try:
        ext = d.cdp('Extensions.loadUnpacked', {'path': EXT}, browser=True)['id']
        run.give_consent(d, ext)
        check(d, mock, False, find)
        assert not (e := run.our_errors(d)), e
    finally:
        d.quit()


if __name__ == '__main__':
    report(main)
