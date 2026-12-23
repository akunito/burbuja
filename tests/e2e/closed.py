"""The build that is shipped, against a page that wants our controls (pages/greedy.html). In Firefox events give a page the nodes of
our closed shadow root; in Chrome they do not, and this holds it so. Not the WXT_E2E build, whose root is open anyway.
Everything the page does alone must send nothing and open nothing; then the user's own presses must work."""
import json, sys, time
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.keys import Keys
from tests.e2e.cases import PAGES
from tests.e2e.cases_more import click_at

ICON = (600, 420)  # a click on empty page, and where the page sees to it that our icon comes
KEYS = (Keys.ENTER, ' ')


def check(d, mock, has_root, find):
    """has_root: the page must get our root, else nothing is tested here. find(test_id): the middle of an element of ours, or None."""
    def do(what, x=''):
        d.execute_script("document.dispatchEvent(new CustomEvent('do', { detail: arguments[0] }))", f'{what}|{x}')

    def icon():
        """A new one: it stays for 4 s only."""
        click_at(d, *ICON)
        time.sleep(0.25)
        at = find('icon')
        assert at, 'no icon: nothing tested'
        hover(at)
        return at

    def hover(at):
        a = ActionBuilder(d, duration=0)
        for dx in (-3, 0, 3):
            a.pointer_action.move_to_location(int(at[0]) + dx, int(at[1]))
        a.perform()

    def nothing(how, seconds=0.3):
        time.sleep(seconds)
        assert not mock.seen, f'{how}: sent {mock.full}'
        assert len(d.window_handles) == tabs, f'{how}: opened a tab'

    def by_page(sel, far, what):
        """All that the page can do with the controls `sel`: `far` is a point where they are not."""
        do('press', sel)
        do('out', sel)
        nothing(f'{what} pressed by script')
        for trick in ('cover', 'label'):
            do(trick, sel)
            click_at(d, *far)
            nothing(f'{what}, a click elsewhere with "{trick}"')
            do('uncover')

    d.get(f'{PAGES}/greedy.html')
    time.sleep(0.5)  # no mark of the content script in this build
    tabs = len(d.window_handles)
    mock.seen.clear()
    mock.full.clear()
    icon()
    held = d.execute_script('return document.documentElement.dataset.root')
    assert held == ('true' if has_root else 'false'), f'the page has our root: {held}, expected {has_root}'
    do('press', '.icon')
    do('out', '.icon')
    nothing('icon pressed by script')
    for trick in ('cover', 'label'):
        icon()
        do(trick, '.icon')
        click_at(d, 200, 700)
        nothing(f'icon, a click elsewhere with "{trick}"')
        do('uncover')
    for key in KEYS:
        icon()
        do('focus', '.icon')
        ActionChains(d).send_keys(key).perform()
        nothing(f'icon with the focus from the page, key {key!r}')

    at = icon()
    do('picks', 'false')
    click_at(d, *at)
    time.sleep(0.6)
    assert len(mock.seen) == 1 and find('out'), f'a click of the user on the icon: {mock.seen}'
    mock.seen.clear()
    mock.full.clear()
    if has_root:  # Chrome: no way in, as the icon has shown
        far = (1000, 40)
        do('press', '.chip')
        by_page('.foot button, .menu button', far, 'controls')
        for sel in ('[data-testid=swap]', '[data-testid=settings]', '[data-testid=listen]'):
            do('cover', sel)
            click_at(d, *far)
            nothing(f'{sel} over the window, a click outside of the bubble', 0.15)
            do('uncover')
            for key in KEYS:
                do('focus', sel)
                ActionChains(d).send_keys(key).perform()
            nothing(f'{sel} with the focus from the page', 0.15)
        do('form', '[data-testid=swap]')
        ActionChains(d).send_keys(Keys.TAB).perform()
        time.sleep(0.2)
        assert d.execute_script("return document.activeElement.matches('#form input') && document.querySelectorAll('#form button').length") == 1, 'not in the form: nothing tested'
        ActionChains(d).send_keys(Keys.ENTER).perform()
        nothing('Enter in a field of the page, with a control of ours as its submit button')
        do('unform')
        do('focus', '[data-testid=to]')
        ActionChains(d).send_keys('f').perform()
        nothing('a letter for a select with the focus from the page')
        do('focus', '.chip')
        ActionChains(d).send_keys(Keys.ARROW_DOWN, Keys.ENTER).perform()
        nothing('an arrow key and Enter on the engine button with the focus from the page')
        click_at(d, *find('engine'))
        do('focus', '.menu button')
        ActionChains(d).send_keys(Keys.ARROW_DOWN, Keys.ENTER).perform()
        nothing('the same in the engine menu, opened by the user')
        click_at(d, *find('engine'))
        # the focus is on the engine button by the user: an Enter closes its menu, wherever the page would like to have it
        click_at(d, *find('engine'))
        do('keys', 'ArrowDown,ArrowDown,ArrowDown')
        ActionChains(d).send_keys(Keys.ENTER).perform()
        nothing('arrow keys made by script in the engine menu, then Enter')
        for what, events in (('Tab', 'keydown Tab,FOCUS,keyup Tab'), ('blur and focus of the window', 'blur,focus,FOCUS,keyup Tab')):
            do('steps', events)
            ActionChains(d).send_keys(Keys.ENTER).perform()
            nothing(f'{what} made by script, the focus from the page on the swap button, then Enter')
        assert find('out'), 'the bubble is gone: nothing tested'
    click_at(d, *find('swap'))
    time.sleep(0.5)
    assert len(mock.seen) == 1, f'a click of the user on a control: {mock.seen}'
    click_at(d, *find('settings'))
    time.sleep(0.5)
    assert len(d.window_handles) == tabs + 1, 'a click of the user on the gear opens nothing'


def report(run):
    t = time.perf_counter()
    try:
        run()
    except Exception as e:
        print(f'FAIL closed_root ({time.perf_counter() - t:.2f}s)\n{type(e).__name__}: {e}')
        sys.exit(1)
    print(f'PASS closed_root ({time.perf_counter() - t:.2f}s)')


def main():
    from tests.e2e.engines_mock import Mock
    from tests.e2e.run import driver, serve_pages, xpi
    serve_pages()
    mock = Mock('replay').start()
    d = driver()

    def find(name):
        d.execute_script("document.dispatchEvent(new CustomEvent('do', { detail: arguments[0] }))", f'where|[data-testid={name}]')
        got = d.execute_script('return document.documentElement.dataset.where')
        return json.loads(got) if got else (620, 444) if name == 'icon' and d.execute_script("return document.documentElement.dataset.root") != 'true' else None
    try:
        d.install_addon(xpi(), temporary=True)
        check(d, mock, True, find)
    finally:
        d.quit()


if __name__ == '__main__':
    report(main)
