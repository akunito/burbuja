"""Real input against the built add-on in Zen. Engines: recorded replies by default, live with E2E_ENGINES=live."""
import contextlib
import functools
import json
import re
import time
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select, WebDriverWait

PAGES = 'http://127.0.0.1:8765'
OUT = '/app/.output/e2e'

ALL = ['loads', 'translate_paragraph', 'change_source', 'switch_engine', 'swap', 'word_dictionary', 'copy',
       'close_paths', 'input_ignored', 'hostile_page', 'covering_page', 'beside_scrollbars', 'root_transform', 'root_zoom', 'rtl_page', 'source_label_fits', 'listen',
       'drag_moves', 'drag_stays_put', 'drag_clamped', 'drag_reset_on_new_selection', 'drag_not_from_controls',
       'press_does_not_block_next_icon', 'cancelled_press_does_not_block_next_icon', 'command_reopens_moved', 'command_during_drag', 'drag_keeps_field_focus', 'drag_when_page_stops_mousedown', 'page_drag_after_cut_drag', 'engine_menu_at_once',
       'options_render', 'options_engine_test', 'options_deepl_consent', 'deepl_first_without_consent', 'options_target', 'options_excluded', 'options_shortcut_mode', 'options_light_theme',
       'options_two_tabs', 'options_quick_moves', 'options_typing', 'options_typing_then_other_tab', 'options_leave_at_once',
       'live_target', 'live_excluded', 'live_trigger', 'live_engines', 'live_icon', 'live_after_back']
BLOCKED = ['fallback_when_google_blocked']
OPTIONS = 'moz-extension://0b0b0b0b-0000-4000-8000-000000000001/options.html'


def wait(d, fn, timeout=10, msg=''):
    return WebDriverWait(d, timeout, poll_frequency=0.05).until(lambda _: fn(), msg)


def root(d):
    return d.execute_script("const h=document.querySelector('burbuja-ui');return h&&h.shadowRoot")


def q(d, sel):
    r = root(d)
    if not r:
        return None
    els = r.find_elements(By.CSS_SELECTOR, sel)
    return els[0] if els else None


def select_paragraph(d, el_id):
    el = d.find_element(By.ID, el_id)
    ActionChains(d).move_to_element(el).click().click().click().perform()  # triple click: real pointerup
    wait(d, lambda: d.execute_script('return getSelection().toString().trim()'), msg='no selection')


def open_panel(d, el_id):
    select_paragraph(d, el_id)
    icon = wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
    icon.click()
    return wait_result(d)


def wait_result(d, timeout=12):
    def done():
        o = q(d, '[data-testid=out]')
        if o and o.text.strip():
            return o
        e = q(d, '[data-testid=error]')
        if e:
            raise AssertionError('error shown: ' + e.text)
    return wait(d, done, timeout, 'no translation')


def from_label(d):
    s = Select(q(d, '[data-testid=from]'))
    return s.first_selected_option.text


def loads(d):
    d.get(f'{PAGES}/basic.html')
    assert d.find_element(By.ID, 'pl').text.startswith('Dzień')


def translate_paragraph(d):
    d.get(f'{PAGES}/basic.html')
    t0 = time.perf_counter()
    out = open_panel(d, 'pl')
    ms = (time.perf_counter() - t0) * 1000
    assert 'cómo' in out.text.lower(), out.text
    assert 'Polish' in from_label(d), from_label(d)
    assert q(d, '[data-testid=engine]').text.startswith('Google'), q(d, '[data-testid=engine]').text
    bg = d.execute_script("return getComputedStyle(arguments[0]).backgroundColor", q(d, '[data-testid=panel]'))
    assert bg == 'rgb(27, 31, 42)', f'dark theme expected, got {bg}'
    assert d.execute_script('return getSelection().toString().trim()') != '', 'page selection collapsed by the icon click'
    time.sleep(0.3)
    d.save_screenshot(f'{OUT}/panel-basic.png')
    print(f'   select→icon→translation {ms:.0f} ms: {out.text!r}')


def change_source(d):
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    first = q(d, '[data-testid=out]').text
    Select(q(d, '[data-testid=from]')).select_by_value('cs')
    wait(d, lambda: q(d, '[data-testid=out]') and q(d, '[data-testid=out]').text != first or q(d, '[data-testid=out]') and Select(q(d, '[data-testid=from]')).first_selected_option.get_attribute('value') == 'cs', msg='no re-translation')
    wait_result(d)
    assert q(d, '[data-testid=panel]'), 'panel closed on source change'
    assert Select(q(d, '[data-testid=from]')).first_selected_option.get_attribute('value') == 'cs'


def switch_engine(d):
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    q(d, '[data-testid=engine]').click()
    wait(d, lambda: q(d, '.menu [data-engine=bing]')).click()
    wait(d, lambda: q(d, '[data-testid=engine]') and q(d, '[data-testid=engine]').text.startswith('Bing'), msg='engine chip did not switch to Bing')
    assert 'cómo' in wait_result(d).text.lower()


def swap(d):
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    q(d, '[data-testid=swap]').click()
    wait(d, lambda: Select(q(d, '[data-testid=to]')).first_selected_option.get_attribute('value') == 'pl', msg='target not swapped to Polish')
    out = wait_result(d)
    assert Select(q(d, '[data-testid=from]')).first_selected_option.get_attribute('value') == 'es'
    assert any(w in out.text.lower() for w in ('dzień', 'dobry', 'jak', 'się')), out.text


def word_dictionary(d):
    d.get(f'{PAGES}/basic.html')
    ActionChains(d).double_click(d.find_element(By.ID, 'word')).perform()
    wait(d, lambda: q(d, '[data-testid=icon]')).click()
    out = wait_result(d)
    assert out.text.strip().lower() == 'casa', out.text
    dic = wait(d, lambda: q(d, '[data-testid=dict]'), msg='no dictionary for a single word')
    assert 'casa' in dic.text


def copy(d):
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    q(d, '[data-testid=copy]').click()
    wait(d, lambda: q(d, '.toast'), msg='copy did not confirm')


def close_paths(d):
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, msg='Esc did not close')
    open_panel(d, 'pl')
    a = ActionBuilder(d)
    a.pointer_action.move_to_location(10, 500).click()
    a.perform()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, msg='outside click did not close')
    open_panel(d, 'pl')
    q(d, '[data-testid=close]').click()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, msg='close button did not close')


def input_ignored(d):
    d.get(f'{PAGES}/basic.html')
    f = d.find_element(By.ID, 'field')
    ActionChains(d).double_click(f).perform()
    time.sleep(0.6)
    assert q(d, '[data-testid=icon]') is None, 'icon shown for a selection inside an input'


def hostile_page(d):
    d.get(f'{PAGES}/hostile.html')
    out = open_panel(d, 'pl')
    panel = q(d, '[data-testid=panel]')
    w = d.execute_script('return arguments[0].getBoundingClientRect().width', panel)
    fs = d.execute_script('return getComputedStyle(arguments[0]).fontSize', out)
    color = d.execute_script('return getComputedStyle(arguments[0]).color', out)
    assert 390 <= w <= 402, f'panel width {w}'
    assert fs == '15px', f'font-size leaked: {fs}'
    assert color != 'rgb(255, 0, 0)', 'page color leaked into the panel'
    top_el = d.execute_script('const r=arguments[0].getBoundingClientRect();const e=document.elementFromPoint(r.left+20,r.top+20);return e&&e.tagName', panel)
    assert top_el == 'BURBUJA-UI', f'panel covered by {top_el}'
    time.sleep(0.3)  # entry animation is 120 ms
    bg = d.execute_script('return getComputedStyle(arguments[0]).backgroundColor', panel)
    assert bg == 'rgb(27, 31, 42)', f'panel background leaked: {bg}'
    d.save_screenshot(f'{OUT}/panel-hostile.png')


def covered(d, el):
    """What the page paints over el, on a 5x5 grid inside its box."""
    return d.execute_script("""
        const r = arguments[0].getBoundingClientRect(), hits = new Set();
        for (let i = 0; i < 5; i++) for (let j = 0; j < 5; j++) {
          const e = document.elementFromPoint(r.left + 4 + (r.width - 8) * i / 4, r.top + 4 + (r.height - 8) * j / 4);
          if (e?.localName !== 'burbuja-ui') hits.add(e ? e.className || e.localName : 'nothing');
        }
        return [...hits];""", el)


def covering_page(d):
    """Icon and panel over a sticky z-index:1 header and a z-index:2147483647 overlay that comes earlier in the DOM."""
    d.get(f'{PAGES}/covering.html')
    select_paragraph(d, 'pl')
    icon = wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
    host = d.execute_script("const c=getComputedStyle(document.querySelector('burbuja-ui'));return `position:${c.position} z-index:${c.zIndex} display:${c.display}`")
    print(f'   host {host}')
    d.save_screenshot(f'{OUT}/covering-icon.png')
    bad = {'icon': covered(d, icon)}
    d.execute_script('arguments[0].click()', icon)  # a covered icon takes no real click, and the panel is checked too
    wait_result(d)
    time.sleep(0.3)
    d.save_screenshot(f'{OUT}/covering-panel.png')
    bad['panel'] = covered(d, q(d, '[data-testid=panel]'))
    assert not any(bad.values()), f'covered by {bad}, host {host}'


def free_area(d):
    """The window without the page's scrollbars."""
    return d.execute_script('const v = document.scrollingElement; return [v.clientWidth, v.clientHeight]')


def box(d):
    return rect(d, q(d, '[data-testid=panel]'))


def press_drag(d, start, *points, release=True):
    a = ActionBuilder(d, duration=30)
    a.pointer_action.move_to_location(*map(int, start)).pointer_down()
    for x, y in points:
        a.pointer_action.move_to_location(int(x), int(y))
    if release:
        a.pointer_action.pointer_up()
    a.perform()


def bar_point(d):
    """Left padding of the top bar: not on a select."""
    b = box(d)
    return b[0] + 6, b[1] + 22


def foot_point(d):
    r = rect(d, q(d, '.spacer'))
    return (r[0] + r[2]) / 2, box(d)[3] - 20


def near(a, b, tol=1.5):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def drag_by(d, start, dx, dy):
    b = box(d)
    press_drag(d, start, (start[0] + dx / 2, start[1] + dy / 2), (start[0] + dx, start[1] + dy))
    assert q(d, '[data-testid=panel]'), 'the drag closed the bubble'
    got = box(d)
    assert near(got[:2], (b[0] + dx, b[1] + dy)), f'moved from {b[:2]} to {got[:2]}, expected +{dx},+{dy}'
    return got


def open_settled(d, el_id):
    open_panel(d, el_id)
    time.sleep(0.3)  # entry animation is 120 ms


def drag_moves(d):
    d.get(f'{PAGES}/basic.html')
    open_settled(d, 'pl')
    sel = d.execute_script('return getSelection().toString()')
    drag_by(d, bar_point(d), 300, 200)
    drag_by(d, foot_point(d), -120, 60)
    time.sleep(0.3)  # the pointerup handler checks the selection in a timeout
    assert d.execute_script('return getSelection().toString()') == sel, 'page selection changed by the drag'
    assert q(d, '[data-testid=panel]') and q(d, '[data-testid=icon]') is None
    d.save_screenshot(f'{OUT}/drag-moved.png')
    # Esc in the middle of a drag, button released over the page: no icon
    p = bar_point(d)
    press_drag(d, p, (p[0] + 40, p[1] + 40), release=False)
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, msg='Esc did not close during a drag')
    a = ActionBuilder(d)
    a.pointer_action.pointer_up()
    a.perform()
    time.sleep(0.4)
    assert q(d, '[data-testid=icon]') is None, 'icon shown by the end of a drag'


def drag_stays_put(d):
    d.get(f'{PAGES}/basic.html')
    open_settled(d, 'pl')
    at = drag_by(d, bar_point(d), 260, 180)[:2]
    q(d, '[data-testid=engine]').click()
    wait(d, lambda: q(d, '.menu [data-engine=bing]')).click()
    wait(d, lambda: q(d, '[data-testid=engine]') and q(d, '[data-testid=engine]').text.startswith('Bing'), msg='no switch to Bing')
    assert near(box(d)[:2], at), f'engine change moved it: {at} -> {box(d)[:2]}'
    for code in ('cs', 'auto'):
        Select(q(d, '[data-testid=from]')).select_by_value(code)
        wait_result(d)
        assert near(box(d)[:2], at), f'source {code} moved it: {at} -> {box(d)[:2]}'
    q(d, '[data-testid=swap]').click()
    wait(d, lambda: Select(q(d, '[data-testid=to]')).first_selected_option.get_attribute('value') == 'pl', msg='no swap')
    wait_result(d)
    assert near(box(d)[:2], at), f'swap moved it: {at} -> {box(d)[:2]}'


def drag_clamped(d):
    d.get(f'{PAGES}/basic.html')
    open_settled(d, 'pl')
    vw, vh = free_area(d)
    press_drag(d, bar_point(d), (vw - 2, vh - 2))
    b = box(d)
    assert near(b[2:], (vw - 8, vh - 8)), f'bottom right: {b} in {vw}x{vh}'
    press_drag(d, foot_point(d), (1, 1))
    assert near(box(d)[:2], (8, 8)), f'top left: {box(d)}'
    press_drag(d, bar_point(d), (vw - 2, vh - 2))
    size = d.get_window_size()
    try:
        d.set_window_size(size['width'] - 300, size['height'] - 200)
        wait(d, lambda: free_area(d)[0] < vw, msg='window not resized')
        vw, vh = free_area(d)
        wait(d, lambda: near(box(d)[2:], (vw - 8, vh - 8)), 3, 'left outside after a window resize')
    finally:
        d.set_window_size(size['width'], size['height'])


def drag_reset_on_new_selection(d):
    d.get(f'{PAGES}/basic.html')
    open_settled(d, 'pl')
    home = box(d)[:2]
    drag_by(d, bar_point(d), 300, 250)
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, msg='Esc did not close')
    open_settled(d, 'pl')
    assert near(box(d)[:2], home), f'not next to the text again: {home} -> {box(d)[:2]}'


def drag_not_from_controls(d):
    d.get(f'{PAGES}/basic.html')
    open_settled(d, 'pl')
    drag_by(d, bar_point(d), 100, 100)  # dragging works at all
    at = box(d)[:2]
    for sel in ('[data-testid=swap]', '[data-testid=copy]', '[data-testid=engine]', '[data-testid=from]'):
        r = rect(d, q(d, sel))
        p = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
        press_drag(d, p, (p[0] + 60, p[1] + 90))
        assert q(d, '[data-testid=panel]') and near(box(d)[:2], at), f'dragged from {sel}'


def icon_after_selecting_word(d):
    ActionChains(d).double_click(d.find_element(By.ID, 'word')).perform()
    return wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'no icon for a selection made after a press in the bubble')


def press_does_not_block_next_icon(d):
    """The page hides its own pointerdowns from the document: the press in the bubble is the last one we saw."""
    d.get(f'{PAGES}/stops_pointerdown.html')
    open_settled(d, 'pl')
    drag_by(d, bar_point(d), 200, 200)
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, msg='Esc did not close')
    icon_after_selecting_word(d)


def cancelled_press_does_not_block_next_icon(d):
    """The same with a native drag of the bubble's own text: pointercancel, no pointerup."""
    d.get(f'{PAGES}/stops_pointerdown.html')
    open_settled(d, 'pl')
    d.execute_script("window.seen=[];for(const t of ['pointercancel','pointerup','dragstart'])addEventListener(t,(e)=>seen.push(t),true)")
    r = rect(d, q(d, '[data-testid=out]'))
    p = (r[0] + 20, r[1] + 10)
    a = ActionBuilder(d)
    a.pointer_action.move_to_location(int(p[0]), int(p[1])).double_click()
    a.perform()
    time.sleep(0.6)  # else the next press is a third click
    press_drag(d, p, (p[0] + 40, 500), (p[0] + 80, 520))  # over the page: Marionette refuses the 0x0 host as a drop target
    seen = d.execute_script('return seen')
    assert 'pointercancel' in seen and 'pointerup' not in seen[seen.index('pointercancel'):], f'no native drag: {seen}'
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, msg='Esc did not close')
    r = rect(d, d.find_element(By.ID, 'word'))
    y = (r[1] + r[3]) / 2
    press_drag(d, (r[0] + 1, y), (r[0] + 20, y), (r[2] + 2, y))  # one press: a double click has a second pointerup
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'no icon for a selection made after a cancelled press in the bubble')


@contextlib.contextmanager
def options_and_page(d, path):
    """The options page in the first tab, path in a second one (browser.tabs.query leaves out the harness's first tab, a
    zen-empty-tab). Yields their handles, the page selected."""
    ext = d.current_window_handle
    goto_options(d)
    d.switch_to.new_window('tab')
    page = d.current_window_handle
    try:
        d.get(f'{PAGES}/{path}')
        yield ext, page
    finally:
        d.switch_to.window(page)
        d.close()
        d.switch_to.window(ext)


@contextlib.contextmanager
def command_page(d, path):
    """Yields send(delay_ms): the message the background sends for the keyboard shortcut."""
    with options_and_page(d, path) as (ext, page):
        def send(delay=0):
            d.switch_to.window(ext)
            d.execute_script("""
                const b = window.wrappedJSObject?.browser ?? browser;
                setTimeout(async () => { for (const t of await b.tabs.query({})) b.tabs.sendMessage(t.id, { type: 'command', name: 'translate-selection' }).catch(() => {}); }, arguments[0]);""", delay)
            d.switch_to.window(page)
        yield send


def select_by_script(d, el_id):
    """No pointer event: the bubble stays open."""
    d.execute_script("getSelection().selectAllChildren(document.getElementById(arguments[0]))", el_id)


def next_to(d, el_id):
    r, b = rect(d, d.find_element(By.ID, el_id)), box(d)
    return near((b[0], b[1]), (r[0], r[3] + 8), 4)


def wait_text(d, text):
    wait(d, lambda: (o := q(d, '[data-testid=out]')) and o.text.strip().lower() == text, msg=f'no {text!r}')
    time.sleep(0.3)  # entry animation is 120 ms, and a reopened bubble plays it again


def command_reopens_moved(d):
    """The keyboard shortcut with a moved bubble open and other text selected: next to the new text."""
    with command_page(d, 'basic.html') as send:
        open_settled(d, 'pl')
        drag_by(d, bar_point(d), 300, 250)
        select_by_script(d, 'word')
        send()
        wait_text(d, 'casa')
        assert next_to(d, 'word'), f'not next to the new text: {box(d)}'


def command_during_drag(d):
    """The same in the middle of a drag: the drag ends there."""
    with command_page(d, 'basic.html') as send:
        open_settled(d, 'pl')
        send(1500)
        p = bar_point(d)
        press_drag(d, p, (p[0] + 200, p[1] + 200), release=False)
        select_by_script(d, 'word')
        wait_text(d, 'casa')
        assert next_to(d, 'word'), f'not next to the new text: {box(d)}'
        a = ActionBuilder(d, duration=30)
        a.pointer_action.move_to_location(int(p[0]) + 300, int(p[1]) + 300)
        a.perform()
        assert next_to(d, 'word'), f'the old drag still moves it: {box(d)}'
        a = ActionBuilder(d)
        a.pointer_action.pointer_up()
        a.perform()
        time.sleep(0.4)
        got = d.execute_script('return getSelection().toString()')
        assert next_to(d, 'word') and got == 'house', f'after the release: selection {got!r}, box {box(d)}'


def drag_keeps_field_focus(d):
    """Text selected in a page field (shortcut only): the field keeps focus, so its selection stays visible and usable."""
    with command_page(d, 'basic.html') as send:
        d.execute_script("const f=document.getElementById('field');f.value='house';f.focus();f.select()")
        send()
        wait_text(d, 'casa')
        for point in (bar_point, foot_point):
            drag_by(d, point(d), 100, 100)
            got = d.execute_script("const a=document.activeElement;return [a.id, a.selectionStart, a.selectionEnd]")
            assert got == ['field', 0, 5], f'after a drag from {point.__name__}: {got}'


def drag_when_page_stops_mousedown(d):
    """No mousedown reaches the bubble, so its preventDefault never runs."""
    d.get(f'{PAGES}/stops_mousedown.html')
    open_settled(d, 'pl')
    sel = d.execute_script('return getSelection().toString()')
    assert sel.strip(), 'nothing selected'
    for point in (bar_point, foot_point):
        drag_by(d, point(d), 100, 100)
        got = d.execute_script('return getSelection().toString()')
        assert got == sel, f'after a drag from {point.__name__}: {got!r}'


def page_drag_after_cut_drag(d):
    """The bubble stops the page's native drags while it is dragged. A drag that ends because the bubble is reopened must
    give them back: its element is gone by then, so the end of the pointer capture may never reach it."""
    with command_page(d, 'native_drag.html') as send:
        open_settled(d, 'pl')
        send(1500)
        p = bar_point(d)
        press_drag(d, p, (p[0] + 60, p[1] + 60), release=False)
        select_by_script(d, 'word')
        wait_text(d, 'casa')
        a = ActionBuilder(d)
        a.pointer_action.pointer_up()
        a.perform()
        close_bubble(d)
        d.execute_script("window.stopped=[];addEventListener('dragstart',(e)=>stopped.push(e.defaultPrevented))")
        r = rect(d, d.find_element(By.ID, 'drag'))
        press_drag(d, (r[0] + 10, r[1] + 8), (r[0] + 40, r[1] + 20), (r[0] + 80, r[1] + 40))
        got = d.execute_script('return stopped')
        assert got == [False], f"the page's own drag: {'none started' if not got else 'stopped by the bubble'}"


def engine_menu_at_once(d):
    """The click arrives in the same task that paints the answer: the menu must stay open."""
    d.get(f'{PAGES}/basic.html')
    select_paragraph(d, 'pl')
    icon = wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
    d.execute_script("""
        const root = document.querySelector('burbuja-ui').shadowRoot;
        new MutationObserver((_, o) => { const b = root.querySelector('[data-testid=engine]'); if (b) { o.disconnect(); b.click(); } }).observe(root, { childList: true, subtree: true });""")
    icon.click()
    wait_result(d)
    time.sleep(0.3)
    assert q(d, '.menu [data-engine=bing]'), 'the menu closed itself'


def beside_scrollbars(d):
    """Text in the bottom right corner of a page with both scrollbars, in quirks and in standards mode: icon and panel keep clear of them."""
    for page in ('edge_quirks', 'edge'):
        d.get(f'{PAGES}/{page}.html')
        vw, vh = free_area(d)
        iw, ih = d.execute_script('return [innerWidth, innerHeight]')
        assert vw < iw and vh < ih, f'no scrollbars, nothing tested: {vw}x{vh} in {iw}x{ih}'
        select_paragraph(d, 'pl')
        icon = wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
        time.sleep(0.2)
        i = rect(d, icon)
        icon.click()
        wait_result(d)
        time.sleep(0.3)
        b = box(d)
        assert i[2] <= vw and i[3] <= vh, f'{page}: icon {i} under the scrollbars, free area {vw}x{vh}'
        assert b[2] <= vw and b[3] <= vh, f'{page}: panel {b} under the scrollbars, free area {vw}x{vh}'


def root_style(d, css):
    """Icon at the pointer, panel at the text, drag with the pointer, also where <html> has its own scale."""
    for scroll in (0, 20):  # further, and Selenium scrolls the text back into view
        d.get(f'{PAGES}/basic.html')
        d.execute_script("document.documentElement.style.cssText = arguments[0]; scrollTo(0, arguments[1])", css, scroll)
        select_paragraph(d, 'pl')
        t = rect(d, d.find_element(By.ID, 'pl'))
        icon = wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
        time.sleep(0.2)
        i, p = rect(d, icon), ((t[0] + t[2]) / 2, (t[1] + t[3]) / 2)
        assert near(i[:2], (p[0] + 6, p[1] + 10), 2), f'scroll {scroll}: icon at {i[:2]}, pointer at {p}'
        icon.click()
        wait_result(d)
        time.sleep(0.3)
        b = box(d)
        assert abs(b[0] - t[0]) < 3 and 0 <= b[1] - t[3] < 15, f'scroll {scroll}: panel at {b[:2]}, text {t}'
        drag_by(d, bar_point(d), 150, 100)
        vw, vh = free_area(d)
        press_drag(d, bar_point(d), (vw - 2, vh - 2))
        assert near(box(d)[2:], (vw - 8, vh - 8)), f'scroll {scroll}: bottom right {box(d)} in {vw}x{vh}'


def root_transform(d):
    root_style(d, 'transform: translate(40px, 30px) scale(1.1); transform-origin: 0 0')


def root_zoom(d):
    root_style(d, 'zoom: 1.25')


def rtl_page(d):
    """The bubble's own layout does not turn around with the page's direction."""
    d.get(f'{PAGES}/basic.html')
    d.execute_script("document.documentElement.dir = 'rtl'")
    open_settled(d, 'pl')
    b, close, grip = box(d), rect(d, q(d, '[data-testid=close]')), rect(d, q(d, '.grip'))
    assert b[2] - close[2] < 20 and grip[0] - b[0] < 20, f'mirrored: panel {b}, close button {close}, grip {grip}'


def source_label_fits(d):
    """The detected language is readable in full: the select is as wide as one with only that option would be."""
    d.get(f'{PAGES}/basic.html')
    open_settled(d, 'pl')
    has, needs = d.execute_script("""
        const s = arguments[0], needs = {};
        for (const name of arguments[1]) {
          const c = s.cloneNode(), o = document.createElement('option');
          o.text = name; c.append(o); c.style.cssText = 'position:absolute;flex:none;width:auto';
          s.parentNode.append(c); needs[name] = c.offsetWidth; c.remove();
        }
        return [s.offsetWidth, needs];""", q(d, '[data-testid=from]'), [f'{x} (detected)' for x in ('Polish', 'English', 'German', 'Japanese', 'Norwegian', 'Portuguese')])
    print(f'   has {has}px, needs {needs}')
    assert max(needs.values()) <= has, f'has {has}px, needs {needs}'


def listen(d):
    # Measured 2026-10-24: in the headless container Web Audio never leaves "suspended" (no output device,
    # also with a PulseAudio null sink). This checks the TTS download and that the button can never get stuck;
    # real playback is a hand test in Zen.
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    q(d, '[data-testid=listen]').click()
    wait(d, lambda: 'on' in (q(d, '[data-testid=listen]').get_attribute('class') or ''), msg='listen did not start')
    wait(d, lambda: 'on' not in (q(d, '[data-testid=listen]').get_attribute('class') or ''), 15, 'listen button stuck')
    # BUR-11: burbujaAudio ends as 'ended' also after a failed download (speechSynthesis fallback), so the
    # download has its own mark, chunks:<MP3 chunks>/<chunks>: Google TTS down, or a 200 that is not audio, fails here.
    tts = d.execute_script('return document.documentElement.dataset.burbujaTts') or ''
    m = re.fullmatch(r'chunks:([0-9]+)/([0-9]+)', tts)
    assert m and m[1] == m[2] and int(m[1]) >= 1, f'TTS download: {tts or "no mark"}'
    state = d.execute_script('return document.documentElement.dataset.burbujaAudio') or ''
    assert state.startswith(('ended', 'error:NotAllowedError')), state



def goto_options(d):
    # An options page already open looks like the new one until it is replaced, under the case (3 of 120 times).
    d.execute_script('document.documentElement.dataset.old = 1')
    # WebDriver refuses content→moz-extension:// navigation; the browser chrome may do it.
    with d.context(d.CONTEXT_CHROME):
        url = d.execute_script("""
            const p = WebExtensionPolicy.getByID('burbuja@akunito.com');
            const url = p.getURL('options.html');
            gBrowser.selectedBrowser.fixupAndLoadURIString(url, { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
            return url;""")
    wait(d, lambda: d.current_url.startswith('moz-extension://') and d.execute_script('return !document.documentElement?.dataset.old') and d.find_elements(By.CSS_SELECTOR, '.engine'), msg=f'options page did not open ({url} / {d.current_url})')

def opt(d, sel):
    return d.find_element(By.CSS_SELECTOR, sel)


def set_select(d, sel, value):
    Select(opt(d, sel)).select_by_value(value)
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')


def options_render(d):
    goto_options(d)
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.engine'))
    names = [e.text for e in d.find_elements(By.CSS_SELECTOR, '.engine .name')]
    assert names == ['Google', 'Google (alt)', 'Bing', 'DeepL'], names
    bg = d.execute_script('return getComputedStyle(document.body).backgroundColor')
    assert bg == 'rgb(18, 21, 29)', bg
    d.save_screenshot(f'{OUT}/options.png')


def options_engine_test(d):
    goto_options(d)
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.engine'))
    rows = d.find_elements(By.CSS_SELECTOR, '.engine')
    bing_row = [r for r in rows if r.find_element(By.CSS_SELECTOR, '.name').text == 'Bing'][0]
    bing_row.find_element(By.XPATH, './/button[last()]').click()
    res = wait(d, lambda: bing_row.find_elements(By.CSS_SELECTOR, '.result'), 12, 'no test result')[0]
    assert 'ok' in res.get_attribute('class'), res.text
    deepl_row = [r for r in rows if r.find_element(By.CSS_SELECTOR, '.name').text == 'DeepL'][0]
    deepl_row.find_element(By.XPATH, './/button[last()]').click()
    res = wait(d, lambda: deepl_row.find_elements(By.CSS_SELECTOR, '.result'), 12, 'no test result')[0]
    assert 'bad' in res.get_attribute('class'), 'DeepL without key must fail: ' + res.text


def answer_prompt(d, allow):
    # The browser's own data-consent prompt (permissions.request). Its buttons ignore clicks for the first 500 ms.
    with d.context(d.CONTEXT_CHROME):
        n = wait(d, lambda: d.execute_script("const n=document.getElementById('addon-webext-permissions-notification');return n&&n.checkVisibility()&&n.textContent"), msg='no consent prompt')
        time.sleep(0.7)
        d.execute_script("const n=document.getElementById('addon-webext-permissions-notification');(arguments[0]?n.button:n.secondaryButton).click()", allow)
        wait(d, lambda: d.execute_script("const n=document.getElementById('addon-webext-permissions-notification');return !n||!n.checkVisibility()"), msg='prompt still open')


def deepl_test_class(d):
    row = [r for r in d.find_elements(By.CSS_SELECTOR, '.engine') if r.find_element(By.CSS_SELECTOR, '.name').text == 'DeepL'][0]
    for r in row.find_elements(By.CSS_SELECTOR, '.result'):
        d.execute_script('arguments[0].className = "stale"', r)
    row.find_element(By.XPATH, './/button[last()]').click()
    return wait(d, lambda: row.find_elements(By.CSS_SELECTOR, '.result'), 12, 'no test result')[0].get_attribute('class')


def set_deepl_key(d, v):
    i = wait(d, lambda: d.find_elements(By.ID, 'deepl'))[0]
    i.send_keys(Keys.CONTROL, 'a')  # clear() fires no input event, so the page would keep the old key
    i.send_keys(v or Keys.DELETE)
    opt(d, '#deepl-save').click()


def withdraw_consent(d):
    """What the switch in about:addons does."""
    with d.context(d.CONTEXT_CHROME):
        d.execute_async_script("""
            const done = arguments[arguments.length - 1];
            const { ExtensionPermissions } = ChromeUtils.importESModule('resource://gre/modules/ExtensionPermissions.sys.mjs');
            const id = 'burbuja@akunito.com';
            ExtensionPermissions.remove(id, { permissions: [], origins: [], data_collection: ['authenticationInfo'] }, WebExtensionPolicy.getByID(id).extension).then(done, done);""")
    time.sleep(0.2)


def move_deepl(d, button, times):
    for _ in range(times):
        row = [r for r in d.find_elements(By.CSS_SELECTOR, '.engine') if r.find_element(By.CSS_SELECTOR, '.name').text == 'DeepL'][0]
        row.find_element(By.XPATH, f'.//button[{button}]').click()
        time.sleep(0.1)


def deepl_first_without_consent(d):
    """A 0.1.0 user with DeepL first and a saved key: after the update another engine answers, the bubble says why, and
    Save + Allow with the same key brings DeepL back."""
    goto_options(d)
    set_deepl_key(d, 'e2e-key:fx')
    answer_prompt(d, True)
    wait(d, lambda: not opt(d, '#deepl-save').is_enabled(), msg='key not saved')
    move_deepl(d, 1, 3)
    withdraw_consent(d)
    try:
        d.get(f'{PAGES}/basic.html')
        open_panel(d, 'pl')
        assert q(d, '[data-testid=engine]').text.startswith('Google'), q(d, '[data-testid=engine]').text
        note = q(d, '[data-testid=blocked]')
        assert note and 'DeepL' in note.text and 'permission' in note.text, 'no note about the skipped DeepL'
        assert note.find_element(By.CSS_SELECTOR, '.link').text == 'Settings'
        d.save_screenshot(f'{OUT}/deepl-first-blocked.png')
        goto_options(d)
        d.refresh()
        assert wait(d, lambda: d.find_elements(By.ID, 'deepl'))[0].get_attribute('value') == 'e2e-key:fx'
        opt(d, '#deepl-save').click()  # same key, untouched
        answer_prompt(d, True)
        wait(d, lambda: not opt(d, '#deepl-save').is_enabled(), msg='consent not taken')
        d.get(f'{PAGES}/basic.html')
        open_panel(d, 'pl')
        assert q(d, '[data-testid=engine]').text.startswith('DeepL'), q(d, '[data-testid=engine]').text
        assert q(d, '[data-testid=blocked]') is None
    finally:
        goto_options(d)
        d.refresh()
        wait(d, lambda: d.find_elements(By.ID, 'deepl'))
        move_deepl(d, 2, 3)
        set_deepl_key(d, '')
        withdraw_consent(d)


def options_deepl_consent(d):
    """The DeepL key leaves the browser only while the authenticationInfo data permission is granted. A request sent
    without it is a MISS or a wrong 'ok' here. The DeepL reply in the fixture is hand-written from DeepL's API docs (no key to record with)."""
    key = functools.partial(set_deepl_key, d)
    goto_options(d)
    key('e2e-key:fx')
    answer_prompt(d, False)
    assert opt(d, '#deepl-consent').is_displayed()
    d.refresh()
    assert wait(d, lambda: d.find_elements(By.ID, 'deepl'))[0].get_attribute('value') == '', 'key stored after a refusal'
    assert 'bad' in deepl_test_class(d), 'DeepL answered without consent'
    key('e2e-key:fx')
    answer_prompt(d, True)
    wait(d, lambda: not d.find_elements(By.ID, 'deepl-consent') and not opt(d, '#deepl-save').is_enabled(), msg='key not saved')
    try:
        assert 'ok' in deepl_test_class(d), 'DeepL with key and consent must answer'
        withdraw_consent(d)
        assert 'bad' in deepl_test_class(d), 'DeepL key still sent after the consent was withdrawn'
        res = [r.text for r in d.find_elements(By.CSS_SELECTOR, '.engine .result')]
        assert any('permission' in r for r in res), f'Test does not say why DeepL is off: {res}'
        d.get(f'{PAGES}/basic.html')
        open_panel(d, 'pl')
        q(d, '[data-testid=engine]').click()
        wait(d, lambda: q(d, '.menu [data-engine=deepl]')).click()
        err = wait(d, lambda: q(d, '[data-testid=error]'), msg='no error for DeepL without permission')
        assert 'DeepL' in err.text and 'permission' in err.text, f'the bubble does not say why DeepL failed: {err.text!r}'
        d.save_screenshot(f'{OUT}/deepl-blocked.png')
    finally:
        goto_options(d)
        d.refresh()
        wait(d, lambda: d.find_elements(By.ID, 'deepl'))
        key('')
        wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')


def options_target(d):
    goto_options(d)
    wait(d, lambda: d.find_elements(By.ID, 'target'))
    set_select(d, '#target', 'fr')
    try:
        d.get(f'{PAGES}/basic.html')
        out = open_panel(d, 'pl')
        assert Select(q(d, '[data-testid=to]')).first_selected_option.get_attribute('value') == 'fr'
        assert 'bonjour' in out.text.lower() or 'comment' in out.text.lower(), out.text
    finally:
        hidpi(d, False)
        goto_options(d)
        wait(d, lambda: d.find_elements(By.ID, 'target'))
        set_select(d, '#target', '')
        set_select(d, '#second', 'en')


def options_excluded(d):
    goto_options(d)
    ta = wait(d, lambda: d.find_elements(By.ID, 'excl'))[0]
    ta.send_keys('127.0.0.1')
    d.find_element(By.TAG_NAME, 'h1').click()  # change fires on blur
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')
    try:
        d.get(f'{PAGES}/basic.html')
        select_paragraph(d, 'pl')
        time.sleep(0.6)
        assert q(d, '[data-testid=icon]') is None, 'icon on an excluded site'
    finally:
        goto_options(d)
        ta = wait(d, lambda: d.find_elements(By.ID, 'excl'))[0]
        ta.clear()
        d.find_element(By.TAG_NAME, 'h1').click()
        wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')


def options_shortcut_mode(d):
    goto_options(d)
    radios = wait(d, lambda: d.find_elements(By.CSS_SELECTOR, 'input[name=trigger]'))
    radios[1].click()
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')
    try:
        d.get(f'{PAGES}/basic.html')
        select_paragraph(d, 'pl')
        time.sleep(0.6)
        assert q(d, '[data-testid=icon]') is None, 'icon shown in shortcut-only mode'
    finally:
        goto_options(d)
        wait(d, lambda: d.find_elements(By.CSS_SELECTOR, 'input[name=trigger]'))[0].click()
        wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')


def options_light_theme(d):
    goto_options(d)
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, 'input[name=theme]'))[1].click()
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')
    try:
        d.get(f'{PAGES}/basic.html')
        open_panel(d, 'pl')
        time.sleep(0.3)
        bg = d.execute_script('return getComputedStyle(arguments[0]).backgroundColor', q(d, '[data-testid=panel]'))
        assert bg == 'rgb(255, 255, 255)', bg
        d.save_screenshot(f'{OUT}/panel-light.png')
    finally:
        goto_options(d)
        wait(d, lambda: d.find_elements(By.CSS_SELECTOR, 'input[name=theme]'))[0].click()
        wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')


@contextlib.contextmanager
def two_options_tabs(d):
    """Both opened before anything is changed. Yields their handles, the first one selected."""
    a = d.current_window_handle
    goto_options(d)
    d.switch_to.new_window('tab')
    b = d.current_window_handle
    try:
        goto_options(d)
        d.switch_to.window(a)
        yield a, b
    finally:
        d.switch_to.window(b)
        d.close()
        d.switch_to.window(a)


def set_storage(d, area, values):
    """From the options page. Without a wait: the page hears of it by event, like of a change made elsewhere."""
    d.execute_script('(window.wrappedJSObject?.browser ?? browser).storage[arguments[0]].set(JSON.parse(arguments[1]))', area, json.dumps(values))


def value(d, sel):
    return d.execute_script('return arguments[0].value', opt(d, sel))


def engine_order(d):
    return [e.text for e in d.find_elements(By.CSS_SELECTOR, '.engine .name')]


def options_two_tabs(d):
    """A change in one options tab shows in the other, and the next save there does not undo it."""
    with two_options_tabs(d) as (a, b):
        try:
            d.switch_to.window(b)
            set_select(d, '#target', 'fr')
            opt(d, '#en-bing').click()
            d.switch_to.window(a)
            opt(d, '#dict').click()
            wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')
            time.sleep(0.3)
            for tab in (a, b):
                d.switch_to.window(tab)
                for when in ('followed', 'stored'):
                    got = (value(d, '#target'), opt(d, '#en-bing').is_selected(), opt(d, '#dict').is_selected())
                    assert got == ('fr', False, False), f'{when}, {"first" if tab == a else "second"} tab: target, Bing, dictionary = {got}'
                    d.refresh()
                    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.engine'))
        finally:
            d.switch_to.window(a)
            goto_options(d)
            d.refresh()
            wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.engine'))
            if value(d, '#target'):
                set_select(d, '#target', '')
            for box_ in ('#en-bing', '#dict'):
                if not opt(d, box_).is_selected():
                    opt(d, box_).click()
            time.sleep(0.3)


def options_quick_moves(d):
    """Three clicks on the same arrow before the page is painted again: three places, on screen and stored."""
    goto_options(d)
    def three(button):
        d.execute_script("""
            const row = [...document.querySelectorAll('.engine')].find((r) => r.querySelector('.name').textContent === 'DeepL');
            const b = row.querySelectorAll('button')[arguments[0]];
            b.click(); b.click(); b.click();""", button)
        time.sleep(0.4)
        shown = engine_order(d)
        d.refresh()
        wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.engine'))
        return shown, engine_order(d)
    try:
        up = ['DeepL', 'Google', 'Google (alt)', 'Bing']
        got = three(0)
        assert got == (up, up), f'shown, stored = {got}'
    finally:
        for _ in range(3):
            if (i := engine_order(d).index('DeepL')) < 3:
                d.find_elements(By.CSS_SELECTOR, '.engine')[i].find_elements(By.CSS_SELECTOR, 'button')[1].click()
                time.sleep(0.2)
    assert engine_order(d) == ['Google', 'Google (alt)', 'Bing', 'DeepL']


def options_typing(d):
    """Half typed text stays while a change made elsewhere arrives, and saving it keeps what was added there. Written to the
    storage directly, as the browser's sync does: going to another tab takes the focus, which saves the field."""
    goto_options(d)
    try:
        opt(d, '#deepl').send_keys('half-a-key')
        opt(d, '#excl').send_keys('mine.exam')
        set_storage(d, 'sync', {'settings': {'targetLang': 'fr', 'maxChars': 70, 'excludedHosts': ['other.example']}})
        wait(d, lambda: value(d, '#target') == 'fr', 3, 'a change made elsewhere does not arrive')
        got = [value(d, x) for x in ('#deepl', '#max', '#excl')]
        assert got == ['half-a-key', '70', 'mine.exam'], got
        opt(d, '#excl').send_keys('ple')
        opt(d, 'h1').click()
        time.sleep(0.3)
        assert value(d, '#excl') == 'mine.example\nother.example', value(d, '#excl')
        opt(d, '#max').send_keys(Keys.CONTROL, 'a')
        opt(d, '#max').send_keys('80')
        set_storage(d, 'sync', {'settings': {'targetLang': 'de', 'maxChars': 90, 'excludedHosts': ['mine.example', 'other.example']}})
        wait(d, lambda: value(d, '#target') == 'de', 3, 'the second change does not arrive')
        assert value(d, '#max') == '80', value(d, '#max')
        opt(d, 'h1').click()
        time.sleep(0.3)
        # the key: a change elsewhere fills an untouched field, not one with typed text
        set_storage(d, 'local', {'deeplKey': 'other:fx'})
        time.sleep(0.3)
        assert value(d, '#deepl') == 'half-a-key', f'typed key gone: {value(d, "#deepl")!r}'
        d.refresh()
        wait(d, lambda: d.find_elements(By.ID, 'excl'))
        set_storage(d, 'local', {'deeplKey': 'third:fx'})
        wait(d, lambda: value(d, '#deepl') == 'third:fx', 3, 'a key saved elsewhere does not arrive')
        got = [value(d, x) for x in ('#target', '#max', '#excl')]
        assert got == ['de', '80', 'mine.example\nother.example'], f'stored: {got}'
    finally:
        set_storage(d, 'local', {'deeplKey': ''})
        set_storage(d, 'sync', {'settings': {}})
        time.sleep(0.2)


def options_typing_then_other_tab(d):
    """Going to another tab in the middle of typing loses nothing."""
    with two_options_tabs(d) as (a, b):
        try:
            opt(d, '#excl').send_keys('mine.example')
            d.switch_to.window(b)
            set_select(d, '#target', 'fr')
            d.switch_to.window(a)
            assert value(d, '#excl') == 'mine.example', f'typed text gone: {value(d, "#excl")!r}'
            opt(d, 'h1').click()
            time.sleep(0.3)
            d.refresh()
            wait(d, lambda: d.find_elements(By.ID, 'excl'))
            got = (value(d, '#target'), value(d, '#excl'))
            assert got == ('fr', 'mine.example'), f'stored: {got}'
        finally:
            set_storage(d, 'sync', {'settings': {}})
            time.sleep(0.2)


def options_leave_at_once(d):
    """A change is written in the task of its click: leaving or closing the page right after it must not lose it."""
    goto_options(d)
    try:
        d.execute_script("document.documentElement.dataset.old = 1; document.getElementById('dict').click(); location.reload()")
        time.sleep(0.5)
        wait(d, lambda: d.execute_script('return !document.documentElement.dataset.old') and d.find_elements(By.ID, 'dict'), msg='no reload')
        assert not opt(d, '#dict').is_selected(), 'the change is lost'
    finally:
        set_storage(d, 'sync', {'settings': {}})
        time.sleep(0.2)


# Settings changed in the options page reach a tab where Burbuja was already used, without a reload.

def in_options(d, tabs, fn):
    d.switch_to.window(tabs[0])
    wait(d, lambda: not d.find_elements(By.CSS_SELECTOR, '.toast'), 3, 'the note of the last change stays')  # else it is taken for the one of this change
    fn()
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')
    d.switch_to.window(tabs[1])


def set_excluded(d, v):
    ta = opt(d, '#excl')
    ta.clear()
    if v:
        ta.send_keys(v)
    opt(d, 'h1').click()  # change fires on blur


def close_bubble(d):
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, msg='Esc did not close')


def target_of(d):
    return Select(q(d, '[data-testid=to]')).first_selected_option.get_attribute('value')


def no_icon(d, why):
    select_paragraph(d, 'pl')
    time.sleep(0.6)
    assert q(d, '[data-testid=icon]') is None, why


def live_target(d):
    with options_and_page(d, 'basic.html') as tabs:
        try:
            before = open_panel(d, 'pl').text
            in_options(d, tabs, lambda: Select(opt(d, '#target')).select_by_value('fr'))
            time.sleep(0.5)
            assert target_of(d) == 'es' and q(d, '[data-testid=out]').text == before, 'the open bubble re-translated by itself'
            close_bubble(d)
            open_panel(d, 'pl')
            assert target_of(d) == 'fr', f'opened with the old target {target_of(d)!r}'
        finally:
            in_options(d, tabs, lambda: Select(opt(d, '#target')).select_by_value(''))


def live_excluded(d):
    with options_and_page(d, 'basic.html') as tabs:
        try:
            open_panel(d, 'pl')
            close_bubble(d)
            in_options(d, tabs, lambda: set_excluded(d, '127.0.0.1'))
            no_icon(d, 'icon on a site excluded after its tab was opened')
        finally:
            in_options(d, tabs, lambda: set_excluded(d, ''))
        open_panel(d, 'pl')  # and back


def live_trigger(d):
    def trigger(i):
        in_options(d, tabs, lambda: d.find_elements(By.CSS_SELECTOR, 'input[name=trigger]')[i].click())
    with options_and_page(d, 'basic.html') as tabs:
        try:
            open_panel(d, 'pl')
            close_bubble(d)
            trigger(1)
            no_icon(d, 'icon after switching to shortcut only')
        finally:
            trigger(0)
        open_panel(d, 'pl')  # and back


def live_engines(d):
    """An open bubble must not offer an engine switched off meanwhile: its menu asks for that engine by name, which skips
    the list of enabled ones."""
    with options_and_page(d, 'basic.html') as tabs:
        try:
            before = open_panel(d, 'pl').text
            in_options(d, tabs, lambda: opt(d, '#en-bing').click())
            q(d, '[data-testid=engine]').click()
            wait(d, lambda: q(d, '.menu [data-engine=google]'), msg='no menu')
            assert q(d, '.menu [data-engine=bing]') is None, 'the open bubble still offers Bing'
            assert q(d, '[data-testid=out]').text == before
        finally:
            in_options(d, tabs, lambda: opt(d, '#en-bing').click())


def fallback_when_google_blocked(d):
    d.get(f'{PAGES}/basic.html')
    t0 = time.perf_counter()
    out = open_panel(d, 'pl')
    ms = (time.perf_counter() - t0) * 1000
    chip = q(d, '[data-testid=engine]').text
    assert chip.startswith('Bing'), f'expected Bing after Google failures, got {chip}'
    assert 'cómo' in out.text.lower(), out.text
    print(f'   google blocked → {chip} in {ms:.0f} ms')


# README/AMO screenshots: run on demand (`./scripts/e2e screenshots`), never part of ALL.
SHOTS = '/app/docs/screenshots'


def rect(d, el):
    return d.execute_script('const r=arguments[0].getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]', el)


def shot(d, name, boxes, pad=24, full=False):
    """Crop the union of boxes (viewport px) + pad out of a screenshot, in-browser via canvas (no PIL in the image)."""
    import base64, os
    os.makedirs(SHOTS, exist_ok=True)
    b64 = d.get_full_page_screenshot_as_base64() if full else d.get_screenshot_as_base64()
    x0 = min(b[0] for b in boxes) - pad; y0 = min(b[1] for b in boxes) - pad
    x1 = max(b[2] for b in boxes) + pad; y1 = max(b[3] for b in boxes) + pad
    data = d.execute_async_script("""
        const [b64, x0, y0, x1, y1, done] = arguments;
        const img = new Image();
        img.onload = () => {
          const k = devicePixelRatio;
          const x = Math.max(0, Math.round(x0 * k)), y = Math.max(0, Math.round(y0 * k));
          const w = Math.min(img.width, Math.round(x1 * k)) - x, h = Math.min(img.height, Math.round(y1 * k)) - y;
          const c = document.createElement('canvas'); c.width = w; c.height = h;
          c.getContext('2d').drawImage(img, x, y, w, h, 0, 0, w, h);
          done(c.toDataURL('image/png').split(',')[1]);
        };
        img.onerror = () => done(null);
        img.src = 'data:image/png;base64,' + b64;""", b64, x0, y0, x1, y1)
    assert data, 'crop failed'
    with open(f'{SHOTS}/{name}.png', 'wb') as f:
        f.write(base64.b64decode(data))


def set_radio(d, name, i):
    goto_options(d)
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, f'input[name={name}]'))[i].click()
    wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')


def hidpi(d, on):
    # 2x pixels for crisp README images; set_window_size stays in CSS px (measured: 2560 wide → innerWidth 2361 at 2x).
    with d.context(d.CONTEXT_CHROME):
        d.execute_script("arguments[0] ? Services.prefs.setCharPref('layout.css.devPixelsPerPx', '2') : Services.prefs.clearUserPref('layout.css.devPixelsPerPx')", on)
    d.set_window_size(1280, 900)


def screenshots(d):
    goto_options(d)
    wait(d, lambda: d.find_elements(By.ID, 'target'))
    set_select(d, '#target', 'en')
    set_select(d, '#second', 'es')
    hidpi(d, True)
    try:
        # icon right after selecting
        d.get(f'{PAGES}/demo.html')
        select_paragraph(d, 'pl')
        icon = wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
        time.sleep(0.3)
        p = rect(d, d.find_element(By.ID, 'pl'))
        i = rect(d, icon)
        shot(d, 'icon', [[p[0] - 24, i[1] - 100, i[2] + 320, i[3] + 24]], pad=0)
        # hero: dark panel over the article
        icon.click()
        wait_result(d)
        time.sleep(0.4)
        shot(d, 'panel-dark', [rect(d, d.find_element(By.ID, 'pl')), rect(d, q(d, '[data-testid=panel]'))], pad=28)
        # engine menu open
        q(d, '[data-testid=engine]').click()
        menu = wait(d, lambda: q(d, '.menu'))
        time.sleep(0.2)
        shot(d, 'engine-menu', [rect(d, q(d, '[data-testid=panel]')), rect(d, menu)], pad=16)
        # single-word dictionary
        d.get(f'{PAGES}/demo.html')
        ActionChains(d).double_click(d.find_element(By.ID, 'word')).perform()
        wait(d, lambda: q(d, '[data-testid=icon]')).click()
        wait_result(d)
        wait(d, lambda: q(d, '[data-testid=dict]'), msg='no dictionary')
        time.sleep(0.4)
        shot(d, 'dictionary', [rect(d, d.find_element(By.ID, 'es')), rect(d, q(d, '[data-testid=panel]'))], pad=28)
        # options page, dark
        goto_options(d)
        time.sleep(0.3)
        secs = d.find_elements(By.CSS_SELECTOR, 'section')
        hdr = rect(d, d.find_element(By.CSS_SELECTOR, 'header'))
        shot(d, 'options-engines', [hdr, rect(d, secs[1])], pad=20, full=True)
        shot(d, 'options-behaviour', [rect(d, secs[2]), rect(d, secs[3])], pad=20, full=True)
        shot(d, 'options', [hdr, rect(d, d.find_element(By.CSS_SELECTOR, '.privacy'))], pad=24, full=True)
        # light theme
        set_radio(d, 'theme', 1)
        try:
            d.get(f'{PAGES}/demo.html')
            out = open_panel(d, 'de')
            time.sleep(0.4)
            shot(d, 'panel-light', [rect(d, d.find_element(By.ID, 'de')), rect(d, q(d, '[data-testid=panel]'))], pad=28)
        finally:
            set_radio(d, 'theme', 0)
    finally:
        hidpi(d, False)
        goto_options(d)
        wait(d, lambda: d.find_elements(By.ID, 'target'))
        set_select(d, '#target', '')
        set_select(d, '#second', 'en')


def live_icon(d):
    """An icon already on screen goes away when the new settings would not show it. By itself it stays for 4 s."""
    def shortcut_only(on):
        d.find_elements(By.CSS_SELECTOR, 'input[name=trigger]')[on].click()
    with options_and_page(d, 'basic.html') as tabs:
        for what, change, back in (('excluding the site', lambda: set_excluded(d, '127.0.0.1'), lambda: set_excluded(d, '')),
                                   ('shortcut only', lambda: shortcut_only(1), lambda: shortcut_only(0))):
            select_paragraph(d, 'pl')
            t0 = time.monotonic()
            wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
            try:
                in_options(d, tabs, change)
                wait(d, lambda: q(d, '[data-testid=icon]') is None, 1, f'icon still there after {what}')
                assert time.monotonic() - t0 < 3.5, 'too slow to tell'
            finally:
                in_options(d, tabs, back)


def live_after_back(d):
    """A page kept by the back/forward cache is frozen: it gets no storage event, and comes back with what it knew."""
    with options_and_page(d, 'basic.html') as tabs:
        try:
            select_paragraph(d, 'pl')
            wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
            d.execute_script("addEventListener('pageshow', (e) => { document.documentElement.dataset.persisted = e.persisted; }); location.href = 'demo.html'")
            wait(d, lambda: d.current_url.endswith('/demo.html') and d.execute_script('return document.readyState') == 'complete', msg='no navigation')
            in_options(d, tabs, lambda: set_excluded(d, '127.0.0.1'))
            d.execute_script('history.back()')
            wait(d, lambda: d.current_url.endswith('/basic.html') and d.execute_script("return document.readyState === 'complete' && document.documentElement.dataset.burbuja === 'loaded'"), msg='no way back')
            persisted = d.execute_script('return document.documentElement.dataset.persisted')
            assert persisted == 'true', f'not from the back/forward cache ({persisted}): nothing tested'
            no_icon(d, 'icon on a site that was excluded while its page was in the back/forward cache')
        finally:
            in_options(d, tabs, lambda: set_excluded(d, ''))
        open_panel(d, 'pl')  # the restored page gets later changes again
