"""Real input against the built add-on in Zen. Engines: recorded replies by default, live with E2E_ENGINES=live."""
import contextlib
import functools
import json
import re
import time
from selenium.common.exceptions import StaleElementReferenceException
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
       'press_does_not_block_next_icon', 'cancelled_press_does_not_block_next_icon', 'command_reopens_moved', 'command_during_drag', 'drag_keeps_field_focus', 'drag_when_page_stops_mousedown', 'page_drag_after_cut_drag', 'engine_menu_at_once', 'engine_menu_fits',
       'layer_modal', 'layer_clipped', 'layer_popover', 'layer_nested', 'layer_popover_in_dialog', 'layer_fullscreen', 'layer_shadow', 'layer_slotted', 'layer_host_without_slot', 'shadow_text',
       'layer_root_scaled', 'layer_editable', 'layer_light_dismiss', 'layer_select_all', 'layer_not_selected', 'layer_closed_under_bubble', 'layer_rerendered', 'layer_nest', 'layer_counter', 'layer_host_removed', 'layer_host_always_removed', 'layer_command', 'later_sibling', 'host_stays_put',
       'our_ui_not_copied', 'lines_copied', 'copy_keeps_bubble', 'our_text_copied', 'copy_button', 'own_ends', 'layer_page_around', 'layer_close_button', 'layer_esc_keyup', 'layer_page_rules', 'layer_scrolled', 'layer_text_around', 'layer_reopened_at_once', 'layer_own_close_event',
       'layer_closed_with_menu', 'layer_form_events', 'layer_in_editor',
       'options_render', 'options_engine_test', 'options_deepl_consent', 'deepl_first_without_consent', 'options_target', 'options_excluded', 'options_shortcut_mode', 'options_light_theme',
       'options_two_tabs', 'options_quick_moves', 'options_typing', 'options_typing_then_other_tab', 'options_leave_at_once',
       'live_target', 'live_excluded', 'live_trigger', 'live_engines', 'live_icon', 'live_after_back']
BLOCKED = ['fallback_when_google_blocked']
OPTIONS = 'moz-extension://0b0b0b0b-0000-4000-8000-000000000001/options.html'


def wait(d, fn, timeout=10, msg=''):
    # stale: a render replaced the element between finding and reading it, so "not yet"
    return WebDriverWait(d, timeout, 0.05, [StaleElementReferenceException]).until(lambda _: fn(), msg)


def root(d):
    # also inside the page's own open shadow roots: the bubble follows a dialog into one
    return d.execute_script("""
        const find = (r) => { let h = r.querySelector('burbuja-ui'); if (!h) for (const e of r.querySelectorAll('*')) if (e.shadowRoot && (h = find(e.shadowRoot))) break; return h; };
        return find(document)?.shadowRoot ?? null;""")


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
    assert not bad['icon'], f'covered by {bad}, host {host}'  # it would take no click either
    icon.click()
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
                const say = (tab, to, only) => b.tabs.sendMessage(tab, { type: 'command', name: 'translate-selection', if: only }, to);
                setTimeout(async () => { for (const t of await b.tabs.query({})) say(t.id, { frameId: 0 }).then((r) => { if (r) say(t.id, r.frame ? { frameId: r.frame } : {}, r.if); }).catch(() => {}); }, arguments[0]);""", delay)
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


def click_twice(d, first, second, gap):
    """Real clicks at two points, `gap` ms from one to the other also when the page is busy. Through the window of the browser:
    WebDriver would wait for the page before the second."""
    with d.context(d.CONTEXT_CHROME):
        d.execute_script("""
            const [first, second, gap] = arguments, b = gBrowser.selectedBrowser.getBoundingClientRect();
            const click = ([x, y]) => { for (const t of ['mousemove', 'mousedown', 'mouseup']) window.synthesizeMouseEvent(t, b.left + x, b.top + y, t === 'mousemove' ? {} : { button: 0, clickCount: 1 }); };
            click(first); setTimeout(click, gap, second);""", first, second, gap)


def engine_menu_at_once(d):
    """A real click that waits behind the task that paints the answer: the menu must stay open. The page keeps that task busy
    for 0.6 s from the moment the button is there, and the click is sent meanwhile."""
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    time.sleep(0.3)
    chip = rect(d, q(d, '[data-testid=engine]'))
    close_bubble(d)
    select_paragraph(d, 'pl')
    icon = rect(d, wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear'))
    d.execute_script("""
        const root = document.querySelector('burbuja-ui').shadowRoot;
        new MutationObserver((_, o) => {
          if (!root.querySelector('[data-testid=engine]')) return;
          o.disconnect();
          for (const end = performance.now() + 600; performance.now() < end;);
          window.busyUntil = performance.now();
        }).observe(root, { childList: true, subtree: true });
        addEventListener('mousedown', (e) => { window.pressed = e.timeStamp; }, true);""")
    middle = lambda r: [(r[0] + r[2]) / 2, (r[1] + r[3]) / 2]
    click_twice(d, middle(icon), middle(chip), 200)  # answered from the cache: the button is there within some ms
    wait_result(d)
    time.sleep(0.3)
    pressed, busy = d.execute_script('return [window.pressed, window.busyUntil]')
    assert pressed < busy, f'the click came {pressed - busy:.0f} ms after the task: nothing tested'
    assert q(d, '.menu [data-engine=bing]'), 'the menu closed itself'


# Every entry of the open menu: its four corners and its middle belong to it on screen (nothing cuts or covers them).
MENU_CUT = """
  const root = arguments[0], bad = [];
  const all = [...root.querySelectorAll('.menu button')];
  for (const b of all) {
    const r = b.getBoundingClientRect(), v = document.scrollingElement;
    if (r.left < 0 || r.top < 0 || r.right > v.clientWidth || r.bottom > v.clientHeight) { bad.push(b.textContent + ' outside the window'); continue; }
    for (const [x, y] of [[8, 4], [r.width - 8, 4], [8, r.height - 4], [r.width - 8, r.height - 4], [r.width / 2, r.height / 2]])
      if (!b.contains(root.elementFromPoint(r.left + x, r.top + y))) { bad.push(`${b.textContent} cut at ${Math.round(x)},${Math.round(y)}`); break; }
  }
  return [all.map((b) => b.dataset.engine), bad];"""
ENGINES_SHOWN = ['google', 'google-gtx', 'bing', 'deepl']


def open_menu(d):
    q(d, '[data-testid=engine]').click()
    wait(d, lambda: q(d, '.menu button'), msg='no menu')


def engine_menu_fits(d):
    """Each entry is visible and takes a click: one-line and long bubble, at the text, right after a drag to every corner and
    along the top edge, in both themes, with one to four engines, in a low window."""
    size = d.get_window_size()

    def check(what, want):
        open_menu(d)
        shown, bad = d.execute_script(MENU_CUT, root(d))
        assert len(shown) == want and not bad, f'{what}: {want} engines, shown {shown}, {bad}, panel {box(d)}'
        m, b = rect(d, q(d, '.menu')), rect(d, q(d, '[data-testid=engine]'))
        assert m[3] <= b[1] or m[1] >= b[3] or 'low window' in what, f'{what}: the menu {m} covers its button {b}'

    def close_menu():
        q(d, '[data-testid=engine]').click()  # the button is not under its menu
        wait(d, lambda: q(d, '.menu') is None, msg='menu stays')

    try:
        for theme in ('dark', 'light'):
            for n in (4, 3, 2, 1):
                goto_options(d)
                set_storage(d, 'sync', {'settings': {'theme': theme, 'engines': [{'id': x, 'enabled': i < n} for i, x in enumerate(ENGINES_SHOWN)]}})
                time.sleep(0.2)
                d.get(f'{PAGES}/basic.html')
                open_settled(d, 'pl')
                assert box(d)[3] - box(d)[1] < 200, f'not a one-line bubble: {box(d)}'
                check(f'{theme}, at the text', n)
                d.save_screenshot(f'{OUT}/menu-{theme}-{n}.png')
                close_menu()
                vw, vh = free_area(d)
                for where in ((1, 1), (vw - 2, 1), (vw - 2, vh - 2), (1, vh - 2), (vw / 2, 60)):
                    press_drag(d, bar_point(d), where)
                    check(f'{theme}, dragged to {where} of {vw}x{vh}', n)
                    close_menu()
                # the menu follows a drag that starts while it is open
                open_menu(d)
                press_drag(d, bar_point(d), (1, 1))
                shown, bad = d.execute_script(MENU_CUT, root(d))
                assert len(shown) == n and not bad, f'{theme}, dragged open to the top: {bad}'
        d.set_window_size(size['width'], 330)
        goto_options(d)
        set_storage(d, 'sync', {'settings': {}})
        time.sleep(0.2)
        d.get(f'{PAGES}/basic.html')
        open_settled(d, 'pl')
        check(f'low window {free_area(d)}', 4)
        q(d, '.menu [data-engine=bing]').click()
        wait(d, lambda: q(d, '[data-testid=engine]') and q(d, '[data-testid=engine]').text.startswith('Bing'), msg='the entry took no click')
        # rounded corners, and a long text still scrolls inside
        d.set_window_size(size['width'], size['height'])
        out = q(d, '[data-testid=out]')
        d.execute_script("arguments[0].textContent = 'word '.repeat(2000)", out)
        r = d.execute_script("""
            const p = arguments[0], b = p.getBoundingClientRect(), root = p.getRootNode(), body = p.querySelector('.body');
            body.scrollTop = 1e6;
            const at = (x, y) => p.contains(root.elementFromPoint(x, y));
            return { height: b.height, scrolled: body.scrollTop > 100, corners: [at(b.left + 1, b.top + 1), at(b.right - 1, b.top + 1), at(b.left + 1, b.bottom - 1), at(b.right - 1, b.bottom - 1)] };""", q(d, '[data-testid=panel]'))
        assert r['height'] <= 381 and r['scrolled'] and not any(r['corners']), r
    finally:
        d.set_window_size(size['width'], size['height'])
        goto_options(d)
        set_storage(d, 'sync', {'settings': {}})
        time.sleep(0.2)


# Layers: the page has a modal dialog, a popover or a fullscreen element open (tests/e2e/pages/layers.html).

def js(d, body, *a):
    return d.execute_script(f'const $ = (id) => document.getElementById(id); {body}', *a)


def triple(d, x, y):
    a = ActionBuilder(d)
    a.pointer_action.move_to_location(int(x), int(y)).click().click().click()
    a.perform()


def hosts(d):
    """Where our host is: one, last in <html>, no trace of a popover; or the layer it is in."""
    return d.execute_script("""
        const all = [], walk = (r) => { for (const e of r.querySelectorAll('*')) { if (e.localName === 'burbuja-ui') all.push(e); if (e.shadowRoot) walk(e.shadowRoot); } };
        walk(document);
        return all.map((h) => `${h === document.documentElement.lastElementChild ? 'last in html' : 'in ' + ((e) => e ? e.id || e.localName : 'shadow root')(h.parentNode.closest?.('dialog,[popover],#fs') ?? h.parentNode.closest?.('*'))}${h.hasAttribute('popover') ? ' popover' : ''}`);""")


def at_home(d):
    assert hosts(d) == ['last in html'], f'host left at {hosts(d)}'


def in_layer(d, text, is_open, esc=True, width=400):
    """The whole use of the bubble over an open layer of the page: `text` and `is_open` are scripts that return the element
    with the text and whether the layer is still open."""
    seen = lambda: d.execute_script('return (window.wrappedJSObject ?? window).seen?.join()') if d.name == 'firefox' else d.main_world('seen.join()')
    t = d.execute_script(f'const r = ({text}).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]')
    p = (t[0] + 60, (t[1] + t[3]) / 2)
    before = seen()
    triple(d, *p)
    icon = wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear')
    time.sleep(0.2)
    i = rect(d, icon)
    assert near(i[:2], (int(p[0]) + 6, int(p[1]) + 10), 2), f'icon at {i[:2]}, pointer at {p}'
    a = ActionBuilder(d)  # real clicks at the place, no help from the driver
    a.pointer_action.move_to_location(int((i[0] + i[2]) / 2), int((i[1] + i[3]) / 2)).click()
    a.perform()
    wait_result(d)
    time.sleep(0.3)
    b = box(d)
    assert abs(b[0] - t[0]) < 3 and 0 <= b[1] - t[3] < 15, f'panel at {b[:2]}, text {t}'
    assert near((b[2] - b[0],), (width,)), f'panel {b}'
    drag_by(d, bar_point(d), 250, 150)
    r = rect(d, q(d, '[data-testid=copy]'))
    a = ActionBuilder(d)
    a.pointer_action.move_to_location(int((r[0] + r[2]) / 2), int((r[1] + r[3]) / 2)).click()
    a.perform()
    wait(d, lambda: q(d, '.toast'), 3, 'a click on Copy does nothing')
    assert d.execute_script(f'return {is_open}'), 'using the bubble closed the layer of the page'
    assert seen() == before, f'the page saw our events: {seen()}'
    assert d.execute_script('return getSelection().toString().trim()'), 'page selection gone'
    if not esc:
        return
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, 3, 'Esc did not close the bubble')
    time.sleep(0.2)
    assert d.execute_script(f'return {is_open}'), 'Esc closed the layer of the page together with the bubble'
    assert seen() == before, f'the page got the Esc of the bubble: {seen()}'
    at_home(d)


def esc_closes_layer(d, is_open):
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: not d.execute_script(f'return {is_open}'), 3, 'the next Esc is not the page\'s')


def by_id(x):
    return f"document.getElementById('{x}')"


def layer_modal(d):
    """Bubble outside the box of the dialog, whose page closes it on any click there and takes the focus back; twice, as the
    second time the host already exists."""
    d.get(f'{PAGES}/layers.html')
    js(d, "$('modal').showModal()")
    for _ in range(2):
        in_layer(d, by_id('modal-t'), "document.getElementById('modal').open")
    d.save_screenshot(f'{OUT}/layer-modal.png')
    esc_closes_layer(d, "document.getElementById('modal').open")
    open_panel(d, 'pl')  # and the page itself again


def layer_clipped(d):
    d.get(f'{PAGES}/layers.html')
    js(d, "$('clipped').showModal()")
    in_layer(d, by_id('clipped-t'), "document.getElementById('clipped').open")
    triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'clipped-t'))[:2]])
    wait(d, lambda: q(d, '[data-testid=icon]')).click()
    wait_result(d)
    time.sleep(0.3)
    assert not covered(d, q(d, '[data-testid=panel]')), covered(d, q(d, '[data-testid=panel]'))
    drag_by(d, foot_point(d), 300, 250)
    assert not covered(d, q(d, '[data-testid=panel]')), 'cut by the dialog'
    d.save_screenshot(f'{OUT}/layer-clipped.png')


def layer_popover(d):
    d.get(f'{PAGES}/layers.html')
    js(d, "$('auto').showPopover()")
    is_open = "document.getElementById('auto').matches(':popover-open')"
    in_layer(d, by_id('auto-t'), is_open)
    # the page styles [popover] and its backdrop: none of it on ours
    triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'auto-t'))[:2]])
    wait(d, lambda: q(d, '[data-testid=icon]')).click()
    wait_result(d)
    got = d.execute_script("""
        const h = document.querySelector('burbuja-ui'), c = getComputedStyle(h), r = h.getBoundingClientRect();
        return [h.matches(':popover-open'), [r.left, r.top, r.width, r.height].join(), c.backgroundColor, c.borderTopWidth, c.paddingTop, c.marginTop, c.overflow, c.transitionDuration, getComputedStyle(h, '::backdrop').display];""")
    assert got == [True, '0,0,100,0', 'rgba(0, 0, 0, 0)', '0px', '0px', '0px', 'visible', '0s', 'none'], got
    d.save_screenshot(f'{OUT}/layer-popover.png')
    close_bubble(d)
    esc_closes_layer(d, is_open)


def layer_nested(d):
    d.get(f'{PAGES}/layers.html')
    js(d, "$('outer').showModal(); $('inner').showModal()")
    in_layer(d, by_id('inner-t'), "document.getElementById('inner').open && document.getElementById('outer').open")
    esc_closes_layer(d, "document.getElementById('inner').open")  # Brave closes both: dialogs opened without a click share one Esc


def layer_popover_in_dialog(d):
    d.get(f'{PAGES}/layers.html')
    js(d, "$('outer').showModal(); $('within').showPopover()")
    in_layer(d, by_id('within-t'), "document.getElementById('within').matches(':popover-open') && document.getElementById('outer').open")


def layer_fullscreen(d):
    """Esc belongs to the browser there: it leaves fullscreen, and only what is left of the key press is ours."""
    d.get(f'{PAGES}/layers.html')
    d.find_element(By.ID, 'go-fs').click()
    wait(d, lambda: d.execute_script('return !!document.fullscreenElement'), 5, 'no fullscreen')
    time.sleep(0.5)
    try:
        in_layer(d, by_id('fs-t'), '!!document.fullscreenElement', esc=False)
        d.save_screenshot(f'{OUT}/layer-fullscreen.png')
        ActionChains(d).send_keys(Keys.ESCAPE).perform()
        time.sleep(0.7)
        full, there = d.execute_script('return !!document.fullscreenElement'), bool(q(d, '[data-testid=panel]'))
        print(f'   after one Esc: fullscreen {full}, bubble {there}')
        assert not full
        if there:  # out of fullscreen it is still usable, and the next Esc closes it
            assert not covered(d, q(d, '[data-testid=panel]'))
            close_bubble(d)
        at_home(d)
    finally:
        d.execute_script('if (document.fullscreenElement) document.exitFullscreen()')
        time.sleep(0.5)


def layer_shadow(d):
    """Dialog and text inside an open shadow root."""
    d.get(f'{PAGES}/layers.html')
    dlg = "document.getElementById('sh-own').shadowRoot.querySelector('dialog')"
    d.execute_script(f'{dlg}.showModal()')
    in_layer(d, f"{dlg}.querySelector('p')", f'{dlg}.open')


def layer_slotted(d):
    """Text of the page shown through a <slot> in a dialog, or in a popover, inside a shadow root."""
    dlg = "document.getElementById('sh-slot').shadowRoot.querySelector('dialog')"
    for show, is_open in ((f'{dlg}.showModal()', f'{dlg}.open'), (f"{dlg}.popover = 'auto'; {dlg}.showPopover()", f"{dlg}.matches(':popover-open')")):
        d.get(f'{PAGES}/layers.html')
        d.execute_script(show)
        in_layer(d, by_id('slot-t'), is_open)


def layer_host_without_slot(d):
    """The popover is a custom element: a child appended to it is not shown, its shadow root has no place for one."""
    d.get(f'{PAGES}/layers.html')
    js(d, "$('self').showPopover()")
    in_layer(d, by_id('self-t'), "document.getElementById('self').matches(':popover-open')")
    # the same with a closed root: no way in, but the text itself is displayed in there
    d.execute_script("""
        const e = document.createElement('div'); e.popover = 'auto';
        e.attachShadow({ mode: 'closed' }).innerHTML = '<slot name="title"></slot>';
        e.innerHTML = '<p slot="title" id="closed-t">Dzień dobry, jak się masz dzisiaj?</p>';
        document.body.append(e); e.id = 'closed'; e.showPopover();""")
    in_layer(d, by_id('closed-t'), "document.getElementById('closed').matches(':popover-open')")
    # no text there but in a button: the host stays in the page, displayed
    d.execute_script("const b = document.createElement('button'); b.slot = 'title'; b.id = 'closed-b'; b.style.userSelect = 'text'; b.textContent = 'house'; document.getElementById('closed').replaceChildren(b); getSelection().selectAllChildren(b)")
    ActionChains(d).send_keys(Keys.SHIFT).perform()
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear')
    at_home(d)


def layer_root_scaled(d):
    """A transform on <html> does not reach what is above the page, a zoom does."""
    for css, width in (('transform: translate(40px, 30px) scale(1.1); transform-origin: 0 0', 400), ('zoom: 1.25', 500)):
        d.get(f'{PAGES}/layers.html')
        js(d, "document.documentElement.style.cssText = arguments[0]; $('modal').showModal()", css)
        in_layer(d, by_id('modal-t'), "document.getElementById('modal').open", width=width)


def layer_editable(d):
    """The popover is itself the text being edited (only the shortcut translates there): our host must not become part of it."""
    with command_page(d, 'layers.html') as send:
        js(d, "const e = $('auto'); e.contentEditable = 'true'; e.showPopover(); e.focus(); window.edits = []; new MutationObserver((l) => edits.push(...l)).observe(e, { childList: true, subtree: true })")
        select_by_script(d, 'auto-t')
        send()
        wait_result(d)
        assert hosts(d) == ['last in html'] and d.execute_script('return edits.length') == 0, f'{hosts(d)}, {d.execute_script("return edits.length")} changes in the text'


def shadow_text(d):
    """No dialog at all: text inside a shadow root in a shadow root."""
    d.get(f'{PAGES}/basic.html')
    d.execute_script("""
        const a = document.createElement('div'); document.body.prepend(a);
        const b = a.attachShadow({ mode: 'open' }).appendChild(document.createElement('div'));
        b.attachShadow({ mode: 'open' }).innerHTML = '<p style="margin:0">Dzień dobry, jak się masz dzisiaj?</p>';""")
    triple(d, 100, 52)
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
    assert 'cómo' in wait_result(d).text.lower()
    close_bubble(d)
    triple(d, 100, 400)  # empty page: nothing selected, no icon
    time.sleep(0.4)
    assert q(d, '[data-testid=icon]') is None, 'icon without a selection'


def layer_light_dismiss(d):
    """<dialog closedby=any>: the browser itself closes it on a press outside."""
    d.get(f'{PAGES}/layers.html')
    js(d, "const e = $('inner'); document.body.append(e); e.setAttribute('closedby', 'any'); e.showModal()")
    in_layer(d, by_id('inner-t'), "document.getElementById('inner').open")


def layer_select_all(d):
    """Ctrl+A in a dialog. In Zen the selection then starts at <body>, outside of the dialog."""
    d.get(f'{PAGES}/layers.html')
    js(d, "$('modal-b').remove(); $('modal').showModal()")
    ActionChains(d).key_down(Keys.CONTROL).send_keys('a').key_up(Keys.CONTROL).perform()
    icon = wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear')
    assert hosts(d) == ['in modal popover'], hosts(d)
    time.sleep(0.2)
    at = rect(d, icon)
    ctrl(d, 'a')  # again, now with our host in it
    time.sleep(0.6)
    icon = wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon gone')
    assert near(rect(d, icon), at), f'icon at {rect(d, icon)}, the first time {at}'
    icon.click()
    wait(d, lambda: q(d, '[data-testid=panel]'), 3, 'the icon took no click')
    close_bubble(d)
    at_home(d)


def layer_not_selected(d):
    """Our host comes after the text, where a selection that runs to the end of the dialog (a triple click in Chromium, Ctrl+A)
    includes it: neither its place nor its words may count as the user's."""
    with command_page(d, 'layers.html') as send:
        for show, el, text in (("$('auto').showPopover()", 'auto', 'auto-t'), ("$('modal-b').remove(); $('modal').showModal()", 'modal', 'modal-t')):
            js(d, show)
            want = d.find_element(By.ID, text).text
            select = f"getSelection().setBaseAndExtent($('{text}'), 0, $('{el}'), $('{el}').childNodes.length)"
            js(d, select)
            assert d.execute_script('return getSelection().toString().trim()') == want
            send()
            wait_result(d)
            js(d, select)  # again, now with our host in it
            got = d.execute_script('return getSelection().toString().trim()')
            print(f'   {el}: selected with the bubble open: {got!r}')
            js(d, "window.old = arguments[0]; old.textContent = ''", q(d, '[data-testid=out]'))
            send()
            wait_result(d)
            time.sleep(0.3)
            assert next_to(d, text), f'{el}: bubble at {box(d)[:2]}, text at {rect(d, d.find_element(By.ID, text))}'
            assert got == want, f'{el}: the page has our words in its selection: {got!r}'
            d.save_screenshot(f'{OUT}/layer-spanned-{el}.png')
            for x in ('out', 'from', 'engine'):
                assert d.execute_script("return getComputedStyle(arguments[0]).userSelect", q(d, f'[data-testid={x}]')) == 'none', f"{x} is painted as part of the page's selection"
            r = rect(d, q(d, '[data-testid=out]'))  # our own text can still be selected
            a = ActionBuilder(d)
            a.pointer_action.move_to_location(int(r[0]) + 20, int(r[1]) + 10).double_click()
            a.perform()
            assert d.execute_script("return getComputedStyle(arguments[0]).userSelect", q(d, '[data-testid=out]')) == 'text'
            close_bubble(d)


def layer_closed_under_bubble(d):
    """The page closes its dialog (popover, the dialog around the popover) under the open bubble: the bubble goes too, and is
    not back when the dialog opens again."""
    for what, show, hide in (('dialog', "$('modal').showModal()", "$('modal').close()"), ('open attribute', "$('modal').showModal()", "$('modal').removeAttribute('open')"),
                             ('popover', "$('auto').showPopover()", "$('auto').hidePopover()"), ('dialog around', "$('outer').showModal(); $('within').showPopover()", "$('outer').close()")):
        d.get(f'{PAGES}/layers.html')
        js(d, show)
        text = {'popover': 'auto-t', 'dialog around': 'within-t'}.get(what, 'modal-t')
        triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, text))[:2]])
        wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
        wait_result(d)
        assert hosts(d) != ['last in html'], 'not in the layer: nothing tested'
        js(d, hide)
        wait(d, lambda: q(d, '[data-testid=panel]') is None, 3, f'{what}: the bubble stays, invisible')
        at_home(d)
        if what != 'open attribute':
            js(d, show)
            time.sleep(0.3)
            assert q(d, '[data-testid=panel]') is None and q(d, '[data-testid=icon]') is None, f'{what}: back by itself'
            js(d, hide)
        else:
            js(d, "$('modal').remove()")  # without the attribute close() does nothing and the page stays inert
        open_panel(d, 'pl')


def layer_rerendered(d):
    """A framework writes the dialog's content again, with the icon or the bubble in it: our host is gone with the old one."""
    d.get(f'{PAGES}/layers.html')
    js(d, "$('modal').showModal()")
    html = js(d, "return $('modal').innerHTML")
    for step in ('icon', 'panel', 'whole dialog'):
        triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'modal-t'))[:2]])
        icon = wait(d, lambda: q(d, '[data-testid=icon]'), 3, f'{step}: icon did not appear')
        if step != 'icon':
            icon.click()
            wait_result(d)
        assert hosts(d) == ['in modal popover'], f'{step}: {hosts(d)}'
        if step == 'whole dialog':
            js(d, "$('modal').remove()")
        else:
            js(d, "$('modal').innerHTML = arguments[0]", html)
        time.sleep(0.4)
        assert len(hosts(d)) <= 1 and q(d, '[data-testid=panel]') is None, f'{step}: {hosts(d)}'
    open_panel(d, 'pl')
    assert hosts(d) == ['last in html'], hosts(d)


def nested_in(d):
    """The id of the element that our host is a child of."""
    return js(d, "return document.querySelector('burbuja-ui').parentNode.id")


def bubble_at(d, text):
    triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, text))[:2]])
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
    return wait_result(d)


def layer_nest(d):
    """Where our host goes: the text of the selection; if that has elements in it, the nearest text that is displayed and in no
    control. A label around the whole dialog is no reason against a text."""
    link = f'{TEXT[:30]}<a href="#x">{TEXT[30:]}</a>'
    for what, html, want in (('plain text', f'<p id="top">1</p><p id="box-t">{TEXT}</p><p id="next">Next</p>', 'box-t'),
                             ('a link in the text', f'<p id="top">1</p><p id="box-t">{link}</p><p id="next">Next</p>', 'next'),
                             ('hidden text beside it', f'<p id="box-t">{link}</p><p id="off" style="display:none">Off</p><p id="next">Next</p>', 'next'),
                             ('only buttons after it', f'<p id="top">1</p><div><p id="near">Near</p><p id="box-t">{link}</p></div><button>OK</button>', 'near')):
        for around in ('', 'label'):
            layers_with(d, f'<{around or "div"}><dialog id="box">{html}</dialog></{around or "div"}>', '#box { height: 200px }')
            js(d, "$('box').showModal()")
            triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'box-t'))[:2]])
            wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear')
            assert nested_in(d) == want, f'{what}, in a {around or "div"}: our host is in {nested_in(d)!r}, not in {want!r}'


def layer_counter(d):
    """A counter at the top of the dialog is written again and again: neither the icon nor the bubble goes away."""
    layers_with(d, f'<dialog id="box"><p id="top">0</p><p id="box-t">{TEXT[:30]}<a href="#x">{TEXT[30:]}</a></p><button>OK</button></dialog>')
    js(d, "$('box').showModal(); let n = 0; setInterval(() => { $('top').textContent = ++n; }, 200)")
    triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'box-t'))[:2]])
    icon = wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear')
    time.sleep(0.7)
    assert q(d, '[data-testid=icon]'), 'the icon went away with the counter'
    icon.click()
    wait_result(d)
    time.sleep(1.5)
    assert q(d, '[data-testid=out]'), 'the bubble went away with the counter'
    close_bubble(d)
    at_home(d)


def layer_host_removed(d):
    """The page writes the element again that our host is in, twice, and once in the middle of a drag: the answer, the place, the
    scrolled text and the focus stay, nothing pops up again, and the page hears of no error."""
    layers_with(d, f'<dialog id="box"><p id="box-t">{TEXT[:30]}<a href="#x">{TEXT[30:]}</a></p><p id="next">Next</p><p id="more">More</p></dialog>', '#box { height: 200px }')
    js(d, "$('box').showModal(); window.errors = []; addEventListener('error', (e) => errors.push(e.message))")
    out = bubble_at(d, 'box-t')
    d.execute_script("arguments[0].append(' word'.repeat(2000)); arguments[0].parentNode.scrollTop = 300", out)
    time.sleep(0.3)
    drag_by(d, bar_point(d), 80, 60)
    d.execute_script("window.popped = []; arguments[0].getRootNode().addEventListener('animationstart', (e) => popped.push(e.animationName))", out)
    q(d, '[data-testid=listen]').click()
    wait(d, lambda: d.execute_script('return document.documentElement.dataset.burbujaTts'), msg='no answer to listen')
    state = lambda: (box(d), len(out.text), round(d.execute_script('return arguments[0].scrollTop', q(d, '.body'))), d.execute_script('return arguments[0].getRootNode().activeElement?.dataset.testid', out))
    before = state()
    assert before[2:] == (300, 'listen'), before
    for want in ('more', 'box'):
        was = nested_in(d)
        js(d, "$(arguments[0]).textContent = 'Again'", was)
        time.sleep(0.2)
        assert q(d, '[data-testid=panel]'), f'closed with what the page wrote in {was!r}'
        if want == 'more' and d.name != 'firefox':  # headless Zen plays nothing
            assert 'on' in q(d, '[data-testid=listen]').get_attribute('class').split(), 'the voice stopped'
        assert state() == before, f'{state()}, before {before}'
        assert nested_in(d) == want, f'our host is in {nested_in(d)!r} after {was!r}, not in {want!r}'
        time.sleep(1)
    p = bar_point(d)
    press_drag(d, p, (p[0] + 40, p[1] + 40), release=False)
    at = box(d)
    js(d, "document.querySelector('burbuja-ui').remove()")
    time.sleep(0.2)
    assert q(d, '[data-testid=panel]'), 'closed in the middle of a drag'
    a = ActionBuilder(d)
    a.pointer_action.pointer_up()
    a.pointer_action.move_to_location(int(p[0]) + 60, int(p[1]) + 40)
    a.pointer_action.move_to_location(int(p[0]) + 120, int(p[1]) + 45)
    a.perform()
    assert near(box(d), at), f'the bubble follows the pointer without a button: {at} -> {box(d)}'
    assert js(d, 'return popped') == [] and js(d, 'return errors') == [], (js(d, 'return popped'), js(d, 'return errors'))
    click_middle(d, '[data-testid=copy]')
    wait(d, lambda: q(d, '.toast'), 3, 'a click on Copy does nothing')
    close_bubble(d)
    at_home(d)


def layer_host_always_removed(d):
    """A page that takes out whatever it did not put into its dialog, at once or a moment later: the bubble goes, there is no fight."""
    for what, sweep in (('at once', "new MutationObserver((l) => { for (const m of l) for (const n of m.addedNodes) take(n); }).observe($('box'), { childList: true, subtree: true })"),
                        ('a moment later', "setInterval(() => take(document.querySelector('dialog burbuja-ui')), 60)")):
        layers_with(d, f'<dialog id="box"><p id="box-t">{TEXT}</p></dialog>')
        js(d, "$('box').showModal(); window.taken = 0")
        bubble_at(d, 'box-t')
        js(d, f"const take = (n) => {{ if (n?.localName === 'burbuja-ui') {{ window.taken++; n.remove(); }} }}; {sweep}; document.querySelector('burbuja-ui').remove()")
        wait(d, lambda: q(d, '[data-testid=panel]') is None, 3, f'{what}: the bubble stays')
        time.sleep(1)
        assert 1 <= js(d, 'return window.taken') <= 3, f'{what}: put back {js(d, "return window.taken")} times'
        at_home(d)


def layer_command(d):
    """The shortcut again with other text selected, from the page into a dialog and back: one bubble, at the new text."""
    with command_page(d, 'layers.html') as send:
        select_by_script(d, 'pl')
        send()
        wait_result(d)
        js(d, "$('modal').showModal(); $('modal-t').textContent = 'house'")
        select_by_script(d, 'modal-t')
        send()
        wait_text(d, 'casa')
        assert next_to(d, 'modal-t'), box(d)
        assert hosts(d) == ['in modal popover'], hosts(d)
        r = rect(d, q(d, '[data-testid=close]'))
        a = ActionBuilder(d)
        a.pointer_action.move_to_location(int(r[0]) + 10, int(r[1]) + 10).click()
        a.perform()
        wait(d, lambda: q(d, '[data-testid=panel]') is None, 3, 'the close button is dead')
        at_home(d)


def later_sibling(d):
    """An element with the highest z-index comes into <html> after our host."""
    d.get(f'{PAGES}/layers.html')
    open_panel(d, 'pl')
    close_bubble(d)
    d.execute_script("const e = document.createElement('div'); e.className = 'max'; document.documentElement.append(e)")
    for _ in range(2):
        select_paragraph(d, 'pl')
        icon = wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear')
        assert not covered(d, icon), covered(d, icon)
        icon.click()
        wait_result(d)
        assert not covered(d, q(d, '[data-testid=panel]')), covered(d, q(d, '[data-testid=panel]'))
        close_bubble(d)
    assert hosts(d) == ['last in html'], hosts(d)


def host_stays_put(d):
    """A move restarts the animation and takes the focus away. On a page without layers the host is never moved, over a dialog
    it goes in once and out once."""
    d.get(f'{PAGES}/layers.html')
    open_panel(d, 'pl')
    close_bubble(d)
    d.execute_script("""
        window.moves = [];
        new MutationObserver((l) => { for (const m of l) { for (const n of m.addedNodes) if (n.localName === 'burbuja-ui') moves.push('+' + (m.target.id || m.target.localName)); for (const n of m.removedNodes) if (n.localName === 'burbuja-ui') moves.push('-' + (m.target.id || m.target.localName)); } }).observe(document, { childList: true, subtree: true });""")
    def use(el_id):
        r = rect(d, d.find_element(By.ID, el_id))  # one press: a triple click may show the icon, close it and show it again
        d.execute_script('getSelection().removeAllRanges()')  # a press on selected text would drag it
        press_drag(d, (r[0] + 1, r[1] + 12), (r[0] + 100, r[1] + 12), (r[0] + 262, r[1] + 12))
        wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
        wait(d, lambda: q(d, '[data-testid=panel]'))
        time.sleep(0.3)
        drag_by(d, bar_point(d), 100, 100)
        wait_result(d)
        q(d, '[data-testid=engine]').click()
        wait(d, lambda: q(d, '.menu [data-engine=bing]')).click()
        wait(d, lambda: q(d, '[data-testid=engine]') and q(d, '[data-testid=engine]').text.startswith('Bing'), msg='no switch to Bing')
        close_bubble(d)
        return d.execute_script('return [getSelection().toString().trim(), moves.splice(0)]')
    text, got = use('pl')
    assert text == 'Dzień dobry, jak się masz dzisiaj?', text  # the recorded one
    assert got == [], f'moved on a plain page: {got}'
    js(d, "$('modal').showModal()")
    text, got = use('modal-t')
    assert got == ['-html', '+modal-t', '-modal-t', '+html'], got


# Audit of the layers: what our host inside a layer does to the page around it, and to the clipboard.

TEXT = 'Dzień dobry, jak się masz dzisiaj?'


def click_xy(d, x, y, button=0):
    a = ActionBuilder(d)
    a.pointer_action.move_to_location(int(x), int(y)).pointer_down(button).pointer_up(button)
    a.perform()


def click_middle(d, sel, button=0):
    r = rect(d, q(d, sel))
    click_xy(d, (r[0] + r[2]) / 2, (r[1] + r[3]) / 2, button)


def ctrl(d, *keys):
    a = ActionChains(d).key_down(Keys.CONTROL)
    for k in keys:
        a.send_keys(k)
    a.key_up(Keys.CONTROL).perform()


def layers_with(d, html, css='', path='layers.html'):
    d.get(f'{PAGES}/{path}')
    js(d, "const s = document.createElement('style'); s.textContent = arguments[1]; document.head.append(s); document.body.insertAdjacentHTML('beforeend', arguments[0])", html, css)


def pasted(d):
    """The clipboard, by a real Ctrl+V on another page: [text, HTML]."""
    d.get(f'{PAGES}/basic.html')
    f = d.find_element(By.ID, 'field')
    js(d, "window.got = []; $('field').addEventListener('paste', (e) => { got.push(e.clipboardData.getData('text/plain'), e.clipboardData.getData('text/html')); })")
    f.click()
    ctrl(d, 'v')
    return wait(d, lambda: js(d, 'return got.length ? got : null'), 3, 'nothing pasted')


def our_ui_not_copied(d):
    """A real Ctrl+A and Ctrl+C with the icon or the bubble there: the clipboard has what it has without us, text and HTML."""
    bubble = lambda text: lambda: (triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, text))[:2]]), wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click(), wait_result(d))
    modal = "$('modal-b').remove(); $('modal').showModal()"
    for what, path, show, use in (('icon on a page', 'basic.html', '', None), ('icon in a modal', 'layers.html', modal, None), ('bubble on a page', 'basic.html', '', bubble('pl')),
                                  ('bubble in a modal', 'layers.html', modal, bubble('modal-t')), ('icon in a modal, a button at the end', 'layers.html', "$('modal').showModal()", None), ('bubble in a modal, a button at the end', 'layers.html', "$('modal').showModal()", bubble('modal-t')),
                                  ('bubble in a popover', 'layers.html', "$('auto').showPopover()", bubble('auto-t'))):
        got = []
        for ours in (False, True):
            d.get(f'{PAGES}/{path}')
            js(d, show)
            if ours and use:
                use()
            if ours and not use:
                ctrl(d, 'a')
                wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear')
                time.sleep(0.2)
                ctrl(d, 'c')
            else:
                ctrl(d, 'a', 'c')
            assert bool(root(d)) == ours, f'{what}: nothing compared'
            got.append(pasted(d))
        assert TEXT in got[0][0] and 'dobry' in got[0][1], got[0]
        for kind, want, has in zip(('text', 'HTML'), *got):
            i = next((i for i, (a, b) in enumerate(zip(has, want)) if a != b), min(len(has), len(want)))
            assert has == want, f'{what}: {kind} in the clipboard has {has[max(0, i - 80):i + 300]!r}, without us {want[max(0, i - 80):i + 300]!r}'


def lines_copied(d):
    """Three paragraphs of a dialog, selected with the mouse in both directions: our host is in one of them."""
    for back in (False, True):
        got = []
        for ours in (False, True):
            d.get(f'{PAGES}/layers.html')
            js(d, "$('modal').innerHTML = '<h2>Title</h2><p id=\"one\">Dzień dobry,</p><p id=\"two\">jak się masz</p><p id=\"three\">dzisiaj?</p><p>More</p>'; $('modal').style.height = '180px'; $('modal').showModal()")
            a, b = (rect(d, d.find_element(By.ID, x)) for x in ('one', 'three'))
            points = [(a[0] + 1, a[1] + 12), (b[0] + 61, b[1] + 12)]
            press_drag(d, *(reversed(points) if back else points))
            if ours:
                wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear')
                assert hosts(d) == ['in modal popover'], hosts(d)
            ctrl(d, 'c')
            got.append(pasted(d))
        assert 'się' in got[0][1], got
        assert got[0] == got[1] and 'burbuja' not in got[1][1], got


def copy_keeps_bubble(d):
    """The user copies the original text with the bubble open: nothing about the bubble changes, and it does not pop up again."""
    d.get(f'{PAGES}/layers.html')
    js(d, "$('modal').showModal()")
    triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'modal-t'))[:2]])
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
    d.execute_script("arguments[0].textContent = 'word '.repeat(2000); arguments[0].parentNode.scrollTop = 300", wait_result(d))
    time.sleep(0.3)
    drag_by(d, bar_point(d), 60, 60)
    time.sleep(0.3)
    d.execute_script("""window.popped = []; const root = arguments[0].getRootNode(); root.addEventListener('animationstart', (e) => popped.push(e.animationName));""", q(d, '.body'))
    state = lambda: (box(d), round(d.execute_script('return arguments[0].scrollTop', q(d, '.body'))), hosts(d))
    before = state()
    assert before[1] == 300, before
    for _ in range(2):
        ctrl(d, 'c')
        time.sleep(0.3)
        assert state() == before, f'{state()}, before the copy {before}'
    assert js(d, 'return popped') == [], js(d, 'return popped')
    assert pasted(d)[0].strip() == TEXT


def our_text_copied(d):
    """Part of the translation, selected with the mouse, is copied alone; Ctrl+A after that takes nothing else of the bubble."""
    for what, path, show, text in (('page', 'basic.html', '', 'pl'), ('modal', 'layers.html', "$('modal').showModal()", 'modal-t'), ('popover', 'layers.html', "$('auto').showPopover()", 'auto-t')):
        for keys in (('c',), ('a', 'c')):
            d.get(f'{PAGES}/{path}')
            js(d, show)
            triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, text))[:2]])
            wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
            out = wait_result(d).text
            time.sleep(0.3)
            r = rect(d, q(d, '[data-testid=out]'))
            press_drag(d, (r[0] + 1, r[1] + 10), (r[0] + 40, r[1] + 10), (r[0] + 90, r[1] + 10))
            assert d.execute_script("return getComputedStyle(arguments[0]).userSelect", q(d, '[data-testid=out]')) == 'text'
            ctrl(d, *keys)
            got = pasted(d)
            print(f'   {what}, {"+".join(keys)}: {got[0][:80]!r}')
            if keys == ('c',):
                assert 3 < len(got[0]) < len(out) and out.startswith(got[0].strip()), f'{what}: copied {got[0]!r} of {out!r}'
            else:
                assert got[0].strip() == out or TEXT in got[0], f'{what}: neither the bubble nor the page: {got}'
                bad = [] if got[0].strip() == out else [x for x in ('Buenos', 'Google', 'detected', 'Aa', 'data-testid', 'burbuja') if x in got[0] or x in got[1]]
                assert not bad, f'{what}: {bad} in {got}'


def copy_button(d):
    """Our Copy button fills the clipboard on a page and in a dialog, also on plain http, where there is no navigator.clipboard."""
    for base in (PAGES, PAGES.replace('127.0.0.1', 'plain.test')):
        for path, show, text in (('basic.html', '', 'pl'), ('layers.html', "$('modal').showModal()", 'modal-t')):
            d.get(f'{base}/{path}')
            assert d.execute_script('return isSecureContext') == ('plain' not in base)
            js(d, show)
            triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, text))[:2]])
            wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
            out = wait_result(d).text
            q(d, '[data-testid=copy]').click()
            wait(d, lambda: q(d, '.toast'), 3, f'{base}, {path}: copy did not confirm')
            got = pasted(d)[0]
            assert got == out, f'{base}, {path}: clipboard has {got!r}, the bubble {out!r}'


def own_ends(d):
    """After a selection in the bubble the user selects text in a shadow root of the page, which Chromium's document reports as no
    selection at all: the words of the next bubble are not selectable either."""
    d.get(f'{PAGES}/basic.html')
    js(d, """const a = document.createElement('div'); document.body.prepend(a);
        a.attachShadow({ mode: 'open' }).innerHTML = '<p id="in" style="margin:0">' + arguments[0] + '</p>'; window.inShadow = a.shadowRoot.getElementById('in')""", TEXT)
    style = lambda: js(d, 'return getComputedStyle(arguments[0]).userSelect', q(d, '[data-testid=out]'))
    select_paragraph(d, 'pl')
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
    wait_result(d)
    time.sleep(0.3)
    r = rect(d, q(d, '[data-testid=out]'))
    a = ActionBuilder(d)
    a.pointer_action.move_to_location(int(r[0]) + 20, int(r[1]) + 10).double_click()
    a.perform()
    assert style() == 'text', 'nothing selected in the bubble: nothing tested'
    triple(d, *[int(x) + 10 for x in rect(d, js(d, 'return inShadow'))[:2]])
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'no icon at the text in the shadow root').click()
    wait_result(d)
    assert style() == 'none', 'the words of the new bubble are selectable'


def layer_page_around(d):
    """The dialog is inside a label, a summary or a link of the page: using the bubble does not press these."""
    dlg = f'<dialog id="around"><p id="around-t">{TEXT}</p></dialog>'
    for what, html, state in (('label', f'<label><input type="checkbox" id="chk">{dlg}</label>', "$('chk').checked"), ('summary', f'<details id="det"><summary>{dlg}</summary>x</details>', "$('det').open"),
                              ('link', f'<a href="#went">{dlg}</a>', 'location.hash')):
        layers_with(d, html)
        js(d, "$('around').showModal()")
        js(d, "getSelection().selectAllChildren($('around-t'))")  # the mouse would press what is around, or drag the link
        ActionChains(d).send_keys(Keys.SHIFT).perform()
        icon = wait(d, lambda: q(d, '[data-testid=icon]'), 3, f'{what}: icon did not appear')
        before, tabs = js(d, f'return {state}'), len(d.window_handles)
        same = lambda: js(d, f'return {state}') == before and len(d.window_handles) == tabs
        icon.click()
        wait_result(d)
        assert same(), f'{what}: pressed by the click on our icon'
        time.sleep(0.3)
        drag_by(d, bar_point(d), 60, 60)
        for sel, button in (('.grip', 0), ('.body', 0), ('.grip', 1), ('.body', 1), ('[data-testid=copy]', 0), ('[data-testid=engine]', 0), ('.menu [data-engine=bing]', 0)):
            click_middle(d, sel, button)
            time.sleep(0.1)
            assert same(), f'{what}: pressed by a click (button {button}) on {sel}'
            if sel == '[data-testid=copy]':
                wait(d, lambda: q(d, '.toast'), 3, f'{what}: Copy does nothing')
        wait(d, lambda: q(d, '[data-testid=engine]') and q(d, '[data-testid=engine]').text.startswith('Bing'), msg=f'{what}: no switch to Bing')
        for name, value in (('from', 'cs'), ('from', 'auto'), ('to', 'fr')):
            Select(q(d, f'[data-testid={name}]')).select_by_value(value)
            wait_result(d)
            assert Select(q(d, f'[data-testid={name}]')).first_selected_option.get_attribute('value') == value
        for _ in range(12):  # with Tab: a key counts only on a control that the user has gone to
            ActionChains(d).send_keys(Keys.TAB).perform()
            if d.execute_script("return document.querySelector('burbuja-ui').shadowRoot.activeElement?.dataset.testid") == 'copy':
                break
        else:
            raise AssertionError(f'{what}: Tab does not reach Copy')
        wait(d, lambda: q(d, '.toast') is None, 3, 'toast stays')
        for key in (Keys.ENTER, ' '):
            ActionChains(d).send_keys(key).perform()
            wait(d, lambda: q(d, '.toast'), 3, f'{what}: Copy does nothing by keyboard')
            wait(d, lambda: q(d, '.toast') is None, 3, 'toast stays')
        assert same(), f'{what}: pressed by a select or a key of ours'
        click_middle(d, '[data-testid=close]')
        wait(d, lambda: q(d, '[data-testid=panel]') is None, 3, f'{what}: the close button is dead')
        assert same(), f'{what}: pressed by our close button'


def layer_close_button(d):
    """Our close button outside the box of the dialog: that click is not one on the page's backdrop."""
    d.get(f'{PAGES}/layers.html')
    js(d, "$('modal').showModal(); window.heard = []; $('modal').addEventListener('click', (e) => heard.push(e.target.localName))")
    triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'modal-t'))[:2]])
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
    wait_result(d)
    time.sleep(0.3)
    drag_by(d, bar_point(d), 250, 150)
    js(d, 'heard.length = 0')
    click_middle(d, '[data-testid=close]')
    wait(d, lambda: q(d, '[data-testid=panel]') is None, 3, 'the close button is dead')
    time.sleep(0.2)
    assert js(d, "return $('modal').open") and js(d, 'return heard') == [], f'the page heard {js(d, "return heard")}, dialog open: {js(d, "return $(\'modal\').open")}'


def layer_esc_keyup(d):
    """The page closes its popover when Esc comes up, not when it goes down: the Esc of the bubble is no such key, the next one is."""
    d.get(f'{PAGES}/layers.html')
    js(d, """window.keys = []; const p = $('auto'); p.popover = 'manual'; p.showPopover();
        for (const t of ['keydown', 'keyup']) document.addEventListener(t, (e) => { if (e.key === 'Escape') { keys.push(t); if (t === 'keyup') p.hidePopover(); } }, true);""")
    is_open = "return $('auto').matches(':popover-open')"

    def bubble():
        triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'auto-t'))[:2]])
        wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
        wait_result(d)
    bubble()
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: q(d, '[data-testid=panel]') is None, 3, 'Esc did not close the bubble')
    time.sleep(0.1)
    assert js(d, is_open) and js(d, 'return keys') == [], f'the page got {js(d, "return keys")} of our Esc'
    bubble()  # a key held down repeats: still the same key press
    ActionChains(d).key_down(Keys.ESCAPE).perform()
    ActionChains(d).key_down(Keys.ESCAPE).perform()
    ActionChains(d).key_down(Keys.ESCAPE).perform()
    ActionChains(d).key_up(Keys.ESCAPE).perform()
    time.sleep(0.1)
    assert q(d, '[data-testid=panel]') is None and js(d, is_open) and js(d, 'return keys') == [], f'the page got {js(d, "return keys")} of our Esc held down'
    # its keyup goes to another tab: a later one, of a press that began elsewhere, is the page's
    bubble()
    ActionChains(d).key_down(Keys.ESCAPE).perform()
    page = d.current_window_handle
    d.switch_to.new_window('tab')
    ActionChains(d).key_up(Keys.ESCAPE).key_down(Keys.ESCAPE).perform()
    other = d.current_window_handle
    d.switch_to.window(page)
    wait(d, lambda: d.execute_script('return document.hasFocus()'), 3, 'no focus')
    ActionChains(d).key_up(Keys.ESCAPE).perform()
    time.sleep(0.1)
    got, still = js(d, 'return keys'), js(d, is_open)
    d.switch_to.window(other)
    d.close()
    d.switch_to.window(page)
    assert got == ['keyup'] and not still, f'the page lost its own keyup after a tab switch: {got}'
    js(d, "keys.length = 0; $('auto').showPopover()")
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    assert js(d, 'return keys') == ['keydown', 'keyup'] and not js(d, is_open), 'the next Esc is not the page\'s'


# Box and margins of every element of the page in the dialog, and how far it is scrolled.
BOXES = """return [$('box').scrollTop, ...[$('box'), ...$('box').querySelectorAll('*')].filter((e) => e.localName !== 'burbuja-ui').map((e) => {
  const r = e.getBoundingClientRect(), c = getComputedStyle(e); return [e.id || e.localName, r.left, r.top, r.width, r.height, c.margin, c.backgroundColor].join(' '); })]"""


def layer_page_rules(d):
    """Rules of the page about first, last, next, only and n-th children of its dialog, a gap in flex and grid: nothing in it
    changes when icon and bubble come and go."""
    rules = """#box { margin: auto; height: auto; padding: 16px } #box > * { margin: 0 0 16px } #box > :last-child { margin-bottom: 0 } #box > :first-child { margin-top: 5px } #box > :only-child { margin-top: 9px }
        #box > * + * { padding-top: 3px } #box > :nth-child(even) { background: #eef } #box > :nth-last-child(2) { background: #fee } #box :empty { padding: 4px } #box > :not(:last-child) { margin-inline-end: 7px }"""
    p = f'<p id="box-t">{TEXT}</p>'
    for what, inside, css in (('text last', f'<h2>Title</h2><p>One</p>{p}', ''), ('buttons last', f'<h2>Title</h2>{p}<div><button>OK</button><button>Cancel</button></div>', ''), ('one element', p, ''),
                              ('flex', f'{p}<button>OK</button>', '#box { display: flex; flex-direction: column; gap: 20px }'), ('grid', f'{p}<button>OK</button>', '#box { display: grid; gap: 20px }'),
                              ('text with elements in it', f'<p id="box-t">{TEXT[:12]}<b>{TEXT[12:]}</b></p><button>OK</button>', '')):
        for show in ('showModal()', "popover = 'auto', $('box').showPopover()"):
            layers_with(d, f'<dialog id="box">{inside}</dialog>', rules + css)
            js(d, f"$('box').{show}")
            before = js(d, BOXES)
            triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'box-t'))[:2]])
            icon = wait(d, lambda: q(d, '[data-testid=icon]'), 3, f'{what}, {show}: icon did not appear')
            assert not js(d, "return document.documentElement.lastElementChild.localName === 'burbuja-ui'"), f'{what}, {show}: not in the layer: nothing tested'
            for when, act in (('icon', lambda: None), ('bubble', lambda: (icon.click(), wait_result(d))), ('after', lambda: close_bubble(d))):
                act()
                now = js(d, BOXES)
                assert now == before, f'{what}, {show}, {when}: {[(a, b) for a, b in zip(before, now) if a != b]}'
            at_home(d)


def layer_scrolled(d):
    """A dialog scrolled to its end, with room after its last child. The second has no place for our host that changes nothing: the room
    goes, the browser scrolls back, and that must not take the icon away. A scroll by the user does."""
    css = '#box { margin: auto; height: 120px; width: 340px; padding: 16px; overflow: auto } #box > * { display: block; margin: 0 0 8px } #box > :last-child { margin-bottom: 40px }'
    for what, inside in (('text', f'<div style="height:300px"></div><p id="box-t">{TEXT}</p>'), ('no text but in buttons', f'<div style="height:300px"></div><button id="box-t" style="user-select:text">{TEXT}</button><button>OK</button>')):
        layers_with(d, f'<dialog id="box">{inside}</dialog>', css)
        js(d, "$('box').showModal(); $('box').scrollTop = 1e6")
        time.sleep(0.2)
        r = rect(d, d.find_element(By.ID, 'box-t'))
        if what == 'text':
            triple(d, r[0] + 10, r[1] + 10)
        else:  # a press on a button selects nothing
            js(d, "getSelection().selectAllChildren($('box-t'))")
            ActionChains(d).send_keys(Keys.SHIFT).perform()
        wait(d, lambda: q(d, '[data-testid=icon]'), 3, f'{what}: icon did not appear')
        time.sleep(0.6)
        assert q(d, '[data-testid=icon]'), f'{what}: the icon went away by itself'
        js(d, "$('box').scrollTop = 0")
        wait(d, lambda: q(d, '[data-testid=icon]') is None, 1, f'{what}: the icon stays while the dialog scrolls')


def layer_reopened_at_once(d):
    """close() and showModal() in one task: the dialog is above our host then. The bubble goes, as when it is closed, and the
    next one is on top."""
    for what, show, hide, text in (('dialog', "$('modal').showModal()", "$('modal').close()", 'modal-t'), ('popover', "$('auto').showPopover()", "$('auto').hidePopover()", 'auto-t')):
        for step in ('icon', 'panel'):
            d.get(f'{PAGES}/layers.html')
            js(d, show)
            for again in (False, True):
                triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, text))[:2]])
                icon = wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear')
                if step == 'panel' or again:
                    icon.click()
                    wait_result(d)
                    time.sleep(0.3)
                    assert not covered(d, q(d, '[data-testid=panel]')), f'{what}, again {again}: under the dialog'
                if not again:
                    js(d, f'{hide}; {show}')
                    time.sleep(0.3)
                    assert q(d, '[data-testid=panel]') is None and q(d, '[data-testid=icon]') is None, f'{what}: the {step} stays, under it'
                    at_home(d)
            close_bubble(d)
            assert js(d, "return $('modal').open || $('auto').matches(':popover-open')")


def layer_own_close_event(d):
    """A component of the page inside the dialog sends an event of its own named "close" or "toggle": the bubble stays."""
    d.get(f'{PAGES}/layers.html')
    js(d, "$('modal').showModal()")
    triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'modal-t'))[:2]])
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
    wait_result(d)
    js(d, "for (const t of ['close', 'toggle']) { $('modal-b').dispatchEvent(new Event(t, { bubbles: true })); $('modal').dispatchEvent(new Event(t)); }")
    time.sleep(0.2)
    assert q(d, '[data-testid=panel]'), 'closed by an event of the page'


def layer_closed_with_menu(d):
    """The dialog closes with our engine menu open and the window changes its size before the bubble knows (Brave: no error)."""
    d.get(f'{PAGES}/layers.html')
    js(d, "$('modal').showModal()")
    triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'modal-t'))[:2]])
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
    wait_result(d)
    open_menu(d)
    js(d, "$('modal').close(); dispatchEvent(new Event('resize'))")
    wait(d, lambda: q(d, '[data-testid=panel]') is None, 3, 'the bubble stays')
    open_panel(d, 'pl')


def layer_form_events(d):
    """A form around the dialog sees nothing of our selects, and a page that stops the wheel outside of its dialog does not stop
    it over the bubble."""
    layers_with(d, f'<form id="form"><dialog id="box"><p id="box-t">{TEXT}</p></dialog></form>')
    js(d, """window.heard = []; $('box').showModal();
        for (const t of ['input', 'change']) $('form').addEventListener(t, () => heard.push(t));
        document.addEventListener('wheel', (e) => { heard.push('wheel'); e.preventDefault(); }, { passive: false });""")
    triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'box-t'))[:2]])
    wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear').click()
    wait_result(d)
    Select(q(d, '[data-testid=from]')).select_by_value('cs')
    wait_result(d)
    assert Select(q(d, '[data-testid=from]')).first_selected_option.get_attribute('value') == 'cs', 'our select does nothing'
    d.execute_script("arguments[0].textContent = 'word '.repeat(2000)", q(d, '[data-testid=out]'))
    r = rect(d, q(d, '.body'))
    a = ActionBuilder(d)
    a.wheel_action.scroll(int((r[0] + r[2]) / 2), int((r[1] + r[3]) / 2), 0, 120)
    a.perform()
    try:
        wait(d, lambda: d.execute_script('return arguments[0].scrollTop', q(d, '.body')) > 50, 2, 'the wheel does not scroll the bubble')
    finally:
        heard = js(d, 'return heard')
        assert heard == [], f'the page heard {heard}'


def layer_in_editor(d):
    """The dialog itself cannot be edited but is in the middle of a text that is: our host stays out of that text."""
    layers_with(d, f'<div id="editor" contenteditable>Some text<div id="box" popover="manual" contenteditable="false"><p id="box-t">{TEXT}</p></div> and more</div>')
    js(d, "window.edits = []; $('box').showPopover(); new MutationObserver((l) => edits.push(...l)).observe($('editor'), { childList: true, subtree: true })")
    triple(d, *[x + 10 for x in rect(d, d.find_element(By.ID, 'box-t'))[:2]])
    time.sleep(0.6)
    assert js(d, 'return edits.length') == 0, f'our host is in the text of the user: {hosts(d)}'
    assert hosts(d) in ([], ['last in html']), hosts(d)
    print(f'   icon: {bool(q(d, "[data-testid=icon]"))}')


def layer_text_around(d):
    """Our host is in the first of three paragraphs when the selection grows over all of them: the place is that of the whole text."""
    d.get(f'{PAGES}/layers.html')
    js(d, """$('modal').innerHTML = '<p id="one">Dzień dobry,</p><p id="two">jak się masz</p><p id="three">dzisiaj?</p>'; $('modal').style.height = '150px'; $('modal').showModal();
        getSelection().selectAllChildren($('one'))""")
    for last in ('one', 'three'):
        ActionChains(d).send_keys(Keys.SHIFT).perform()
        time.sleep(0.6)
        i = rect(d, wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear'))
        t = js(d, "const r = document.createRange(); r.selectNodeContents($(arguments[0]).firstChild); const b = r.getBoundingClientRect(); return [b.right, b.bottom]", last)
        assert near(i[:2], (t[0] + 6, t[1] + 10), 2), f'{last}: icon at {i[:2]}, the text ends at {t}'
        js(d, "getSelection().setBaseAndExtent($('one').firstChild, 0, $('three').firstChild, 8)")
        got = js(d, "return getSelection().toString().replace(/\\s+/g, ' ')")
        assert got == TEXT, f'our host is in the text: {got!r}'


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
    # burbujaAudio ends as 'ended' also after a failed download (speechSynthesis fallback), so the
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
    note = opt(d, '#deepl-privacy')
    assert note.is_displayed() and 'free key' in note.text and 'train' in note.text, note.text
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
            # Two tabs changed before the event of the first is there can overwrite each other (src/settings.ts), on a loaded machine also after 0.2 s.
            wait(d, lambda: value(d, '#excl') == 'mine.example', 3, 'what was typed is not saved')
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


def file_page(d):
    """On demand, Firefox 153 and newer: a page from the disk only once the user has allowed "Access local files on your computer"."""
    def allow(on):
        with d.context(d.CONTEXT_CHROME):
            d.execute_async_script("""
                const done = arguments[arguments.length - 1];
                const { ExtensionPermissions } = ChromeUtils.importESModule('resource://gre/modules/ExtensionPermissions.sys.mjs');
                const id = 'burbuja@akunito.com', p = { permissions: ['internal:fileSchemeAllowed'], origins: [] };
                const e = WebExtensionPolicy.getByID(id).extension;
                ExtensionPermissions[arguments[0] ? 'add' : 'remove'](id, p, e).then(async () => {
                  const { AddonManager } = ChromeUtils.importESModule('resource://gre/modules/AddonManager.sys.mjs');
                  await (await AddonManager.getAddonByID(id)).reload(); done(); }, done);""", on)
        time.sleep(1)

    def icon():
        d.get('file:///app/tests/e2e/pages/basic.html')
        select_paragraph(d, 'pl')
        time.sleep(1)
        return q(d, '[data-testid=icon]') is not None
    assert not icon(), 'runs in file:// without the permission'
    allow(True)
    try:
        assert icon(), 'does not run in file:// with the permission'
    finally:
        allow(False)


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


def option_pictures(d):
    goto_options(d)
    time.sleep(0.3)
    secs = d.find_elements(By.CSS_SELECTOR, 'section')
    hdr = rect(d, d.find_element(By.CSS_SELECTOR, 'header'))
    shot(d, 'options-engines', [hdr, rect(d, secs[1])], pad=20, full=True)
    shot(d, 'options-behaviour', [rect(d, secs[2]), rect(d, secs[3])], pad=20, full=True)
    shot(d, 'options', [hdr, rect(d, d.find_element(By.CSS_SELECTOR, '.privacy'))], pad=24, full=True)


def screenshots_options(d):
    """The three of the options page alone. They show no translation, so recorded replies do."""
    goto_options(d)
    set_select(d, '#target', 'en')
    set_select(d, '#second', 'es')
    hidpi(d, True)
    try:
        option_pictures(d)
    finally:
        hidpi(d, False)
        goto_options(d)
        set_select(d, '#target', '')
        set_select(d, '#second', 'en')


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
        option_pictures(d)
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
