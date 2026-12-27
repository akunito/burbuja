"""More cases for both browsers, on the helpers of cases.py. What a browser does its own way is a function at the top, and
tests/e2e_chrome/cases.py setup() replaces it."""
import contextlib
import json
import os
import re
import struct
import time
import zlib
import tests.e2e.cases as base
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select
from tests.e2e.cases import PAGES, box, free_area, near, open_panel, opt, q, rect, select_paragraph, value, wait, wait_result

MOCK = None  # the engines' stand-in; the runner sets it, None with live engines

# Selected or translated by some case. None of it may ever be in a console or on disk.
TEXTS = ('Dzień dobry', 'jak się masz', 'Buenos días', 'Dobranoc', 'Dziękuję', 'Pociąg', 'Mañana vamos', 'Good morning everyone', 'Do widzenia', 'Este es el final', 'Dobranoc', 'Czytaj')

FIREFOX_ONLY = ['shortcut_key_zen', 'copied_text', 'listen_wait_ended', 'files_switch', 'files_markdown']
ALL = ['nothing_on_disk', 'excluded_everywhere', 'frames', 'not_html', 'settings_obeyed', 'target_in_bubble', 'second_language', 'already_in_target', 'late_answer', 'retry_then_second_google',
       'google_hangs_icon_goes', 'switched_off_not_asked', 'icon_follows', 'made_up_events', 'gear', 'theme_system', 'bubble_at_the_edges',
       'number_held', 'number_left_at_once', 'clicks_left_at_once', 'save_refused', 'key_saved_while_refused', 'save_too_long',
       'one_frame', 'excluded_formats', 'excluded_list_of_before', 'div_modal', 'listen_ends', 'close_cancels', 'two_tests', 'deepl_quota', 'deepl_other_errors', 'by_keyboard', 'shortcut_then_tab', 'engine_menu_keys', 'tab_from_a_frame', 'engine_menu_above', 'listen_all', 'press_around_a_frame', 'low_frame', 'frame_written_again', 'scrolled_with_transform',
       'frame_of_no_script', 'focus_taken_back', 'late_page', 'page_of_no_script', 'frame_used_again', 'typing_elsewhere', 'two_frames_in_a_frame', 'frame_in_root_only', 'listen_then_change', 'listen_connection_lost', 'listen_no_voice', 'host_taken_out', 'focus_kept_without_scroll', 'color_schemes', *FIREFOX_ONLY]


# --- done otherwise in Chrome

def ext_eval(d, js):
    """js is the body of an async function with `browser`, run in the options page that is open in this tab."""
    r = d.execute_async_script("""
        const done = arguments[arguments.length - 1], browser = (window.wrappedJSObject ?? window).browser;
        (async () => { %s })().then((v) => done(JSON.stringify(v ?? null)), (e) => done(JSON.stringify({ error: String(e) })));""" % js)
    return json.loads(r)


def refuse_saves(d, on):
    """storage.sync.set of the open options page fails as Chrome's does after 120 writes in a minute."""
    d.execute_script("""
        const w = window.wrappedJSObject ?? window, area = w.browser.storage.sync;
        if (arguments[0]) { w.realSet = area.set; w.tried = 0; area.set = () => { w.tried++; return w.Promise.reject(new w.Error('This request exceeds the MAX_WRITE_OPERATIONS_PER_MINUTE quota.')); }; }
        else area.set = w.realSet;""", on)


def slow_saves(d):
    """storage.sync.set of the open options page stores at once and says so 3 s later."""
    d.execute_script("""
        const w = window.wrappedJSObject ?? window, area = w.browser.storage.sync, set = area.set;
        area.set = (x) => { set(x); return new w.Promise((r) => w.setTimeout(r, 3000)); };""")


def color_scheme(d, scheme):
    """What the system prefers: 'light', 'dark' or None for the real one."""
    with d.context(d.CONTEXT_CHROME):
        d.execute_script("""const p = 'layout.css.prefers-color-scheme.content-override';
            arguments[0] === null ? Services.prefs.clearUserPref(p) : Services.prefs.setIntPref(p, arguments[0]);""", {'dark': 0, 'light': 1}.get(scheme))


def own_errors(d):
    """What the add-on's code threw in the pages since this was called last."""
    global log_at
    with open(f'{base.OUT}/geckodriver.log', encoding='utf-8', errors='replace') as f:
        f.seek(log_at)
        new = f.read()
        log_at = f.tell()
    return [line for line in new.splitlines() if 'moz-extension://' in line and 'rror' in line]


log_at = 0


def shortcut(d, bar=False):
    """The real keys. WebDriver has to press them in the browser's window (shortcut_key_zen), which leaves the focus of the page as it is.
    bar: the focus is out of the page, as in the address bar."""
    with d.context(d.CONTEXT_CHROME):
        if bar:
            d.execute_script('Services.focus.clearFocus(window)')
        ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('t').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()


ADDRESS_BAR = (False, True)  # what `bar` can be


# --- helpers

@contextlib.contextmanager
def settings(d, **values):
    """The page of the case is opened after this, so it reads them; afterwards everything is as installed."""
    base.goto_options(d)
    ext_eval(d, f'await browser.storage.sync.set({{ settings: {json.dumps(values)} }})')
    try:
        yield
    finally:
        base.goto_options(d)
        ext_eval(d, 'await browser.storage.sync.set({ settings: {} })')


def click_at(d, x, y, times=1):
    a = ActionBuilder(d, duration=0)
    a.pointer_action.move_to_location(int(x), int(y))
    for _ in range(times):
        a.pointer_action.click()
    a.perform()


def icon_at(d):
    return rect(d, wait(d, lambda: q(d, '[data-testid=icon]'), 3, 'icon did not appear'))


def no_icon(d, why, seconds=0.6):
    """The slowest way to an icon is the one after a key: 250 ms."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        assert q(d, '[data-testid=icon]') is None, why
        time.sleep(0.05)


def ask(d, el_id):
    select_paragraph(d, el_id)
    wait(d, lambda: q(d, '[data-testid=icon]'), msg='icon did not appear').click()


def in_frame(d, frame, sel):
    """{text, x, y} of an element of ours in a same-origin frame, its middle in px of the window; None without one."""
    return d.execute_script("""
        const f = document.getElementById(arguments[0]), e = f.contentDocument.querySelector('burbuja-ui')?.shadowRoot.querySelector(arguments[1]);
        if (!e) return null;
        const o = f.getBoundingClientRect(), r = e.getBoundingClientRect();
        return { text: e.innerText, x: o.left + f.clientLeft + r.left + r.width / 2, y: o.top + f.clientTop + r.top + r.height / 2 };""", frame, sel)


def select_in_frame(d, frame):
    """A triple click on the paragraph that each frame of frames.html starts with."""
    r = rect(d, d.find_element(By.ID, frame))
    click_at(d, r[0] + 100, r[1] + (55 if frame == 'plain' else 33), 3)


def frames_page(d):
    d.get(f'{PAGES}/frames.html')
    # the content script of a frame may come after the load event of the page
    wait(d, lambda: d.execute_script("return ['plain', 'blank', 'srcdoc'].every((i) => document.getElementById(i).contentDocument.documentElement.dataset.burbuja === 'loaded')"), 5, 'no content script in a frame')


# --- what leaves the page

def nothing_on_disk(d):
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    q(d, '[data-testid=listen]').click()
    wait(d, lambda: d.execute_script('return document.documentElement.dataset.burbujaTts'), msg='no answer to listen')
    base.close_bubble(d)
    base.goto_options(d)
    got = ext_eval(d, """return { local: await browser.storage.local.get(null), sync: await browser.storage.sync.get(null), page: Object.keys(localStorage),
        caches: await caches.keys().catch(() => []), databases: (await indexedDB.databases()).map((x) => x.name) };""")
    text = json.dumps(got, ensure_ascii=False)
    assert not [t for t in TEXTS if t in text], f'text of the user on disk: {text}'
    assert set(got['local']) <= {'consent', 'deeplKey'} and set(got['sync']) <= {'settings'}, f'unknown data on disk: {text}'
    assert not got['page'] and not got['caches'] and not got['databases'], f'unknown data on disk: {text}'


def switched_off_not_asked(d):
    with settings(d, engines=[{'id': 'google', 'enabled': False}, {'id': 'google-gtx', 'enabled': False}]):
        MOCK.seen.clear()
        d.get(f'{PAGES}/basic.html')
        open_panel(d, 'pl')
        assert q(d, '[data-testid=engine]').text.startswith('Bing'), q(d, '[data-testid=engine]').text
        q(d, '[data-testid=listen]').click()
        time.sleep(0.4)
        assert not any('google' in s for s in MOCK.seen), f'asked an engine that is off: {MOCK.seen}'


# --- where it works and where not

def frames(d):
    """A translation inside a frame with an address, and inside about:blank."""
    frames_page(d)
    for f in ('plain', 'blank'):
        select_in_frame(d, f)
        i = wait(d, lambda: in_frame(d, f, '[data-testid=icon]'), 3, f'no icon in the {f} frame')
        click_at(d, i['x'], i['y'])
        out = wait(d, lambda: in_frame(d, f, '[data-testid=out]'), msg=f'no translation in the {f} frame')
        assert 'cómo' in out['text'].lower(), out


def not_html(d):
    """A drawing or a data file of its own: no element there takes our shadow root, so nothing comes, and nothing throws either."""
    own_errors(d)
    for page in ('drawing.svg', 'data.xml'):
        d.get(f'{PAGES}/{page}')
        time.sleep(0.3)
        select_paragraph(d, 'pl')
        time.sleep(0.5)
        assert d.execute_script("return document.documentElement.lastElementChild?.localName") != 'burbuja-ui', f'{page}: an element of ours'
        assert not (e := own_errors(d)), f'{page}: {e}'
    d.get(f'{PAGES}/basic.html')  # goto_options() of the next case marks the page before it, and an XML element has no dataset


def excluded_everywhere(d):
    """An excluded site: neither the shortcut nor its frames without an address. `frames` shows that the icon comes there
    otherwise. Not here: a sandbox without allow-same-origin, where neither browser runs content scripts (measured)."""
    with settings(d, excludedHosts=['127.0.0.1']), base.command_page(d, 'frames.html') as send:
        frames_page(d)
        for f in ('blank', 'srcdoc'):
            select_in_frame(d, f)
            time.sleep(0.3)
            send()  # to the frame: the user has just been there
        time.sleep(0.4)
        ours = [f for f in ('blank', 'srcdoc') if d.execute_script("return !!document.getElementById(arguments[0]).contentDocument.querySelector('burbuja-ui')", f)]
        assert not ours, f'the add-on is active on an excluded site, in {ours}'
        select_paragraph(d, 'pl')
        time.sleep(0.4)
        send()
        time.sleep(0.6)
        assert base.root(d) is None, 'the shortcut opens the bubble on an excluded site'


def settings_obeyed(d):
    """Length, text fields and dictionary, each with what shows that the icon or the translation comes otherwise."""
    def word_in(el_id):
        ActionChains(d).move_to_element_with_offset(d.find_element(By.ID, el_id), *word_at[el_id]).double_click().perform()
        time.sleep(0.05)
        return d.execute_script("const a = document.activeElement; return (a.value?.slice(a.selectionStart, a.selectionEnd) ?? getSelection().toString()).trim()")
    word_at = {'field': (-140, 0), 'word': (0, 0)}
    with settings(d, maxChars=5, ignoreEditable=False, showDict=False):
        d.get(f'{PAGES}/basic.html')
        select_paragraph(d, 'pl')
        no_icon(d, 'icon for a text longer than the maximum')
        assert (got := word_in('field')) and len(got) <= 5, got
        icon_at(d)
        assert word_in('word') == 'house'  # exactly the maximum
        icon_at(d)
        q(d, '[data-testid=icon]').click()
        assert wait_result(d).text.strip().lower() == 'casa'
        assert q(d, '[data-testid=dict]') is None, 'dictionary shown though it is off'
    with settings(d, ignoreEditable=False):
        d.get(f'{PAGES}/more.html')
        select_paragraph(d, 'editable')
        icon_at(d)
    d.get(f'{PAGES}/more.html')
    select_paragraph(d, 'editable')
    no_icon(d, 'icon in editable text')


# --- languages, engines, answers

def target_in_bubble(d):
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    Select(q(d, '[data-testid=to]')).select_by_value('fr')
    wait(d, lambda: (o := q(d, '[data-testid=out]')) and 'bonjour' in o.text.lower(), msg='no translation into the new language')
    assert base.target_of(d) == 'fr'


def second_language(d):
    """The target is Spanish and so is the text: into the second language, English."""
    d.get(f'{PAGES}/more.html')
    out = open_panel(d, 'es')
    assert 'beach' in out.text.lower(), out.text
    assert base.target_of(d) == 'en' and 'Spanish' in base.from_label(d), (base.target_of(d), base.from_label(d))


def already_in_target(d):
    """The text is in the target language and there is no other second one, as for an English text in an English browser: the bubble
    says why the text comes back as it was, until another language is chosen."""
    ask_en = next(k for k in MOCK.db if 'source_language=es' in k and 'target_language=en' in k)
    MOCK.db[ask_en.replace('source_language=es', 'source_language=auto')] = MOCK.db[ask_en]
    for second in ('', 'es'):
        with settings(d, secondLang=second):
            d.get(f'{PAGES}/more.html')
            out = open_panel(d, 'es')
            assert out.text == 'Mañana vamos a la playa con los niños.' and base.target_of(d) == 'es', (out.text, base.target_of(d))
            note = q(d, '[data-testid=same]')
            assert note and 'in the target language already' in note.text and 'Choose another language above' in note.text, note and note.text
            time.sleep(0.2)  # entry animation is 120 ms
            d.save_screenshot(f'{base.OUT}/already-in-target.png')
            Select(q(d, '[data-testid=to]')).select_by_value('en')
            wait(d, lambda: (o := q(d, '[data-testid=out]')) and 'beach' in o.text, msg='no translation into the language chosen')
            assert q(d, '[data-testid=same]') is None, 'the note stays under a translation'
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    assert q(d, '[data-testid=same]') is None, 'the note is under every translation'


def late_answer(d):
    """Another language is chosen while the first answer is under way: only the one for the new language is ever shown."""
    d.get(f'{PAGES}/more.html')
    MOCK.late[:] = [0.8, 0.5]
    try:
        ask(d, 'late')
        wait(d, lambda: q(d, '.loading'), 2, 'nothing under way')
        wait(d, lambda: len(MOCK.late) == 1, 2, 'no request')
        d.execute_script("""
            const root = document.querySelector('burbuja-ui').shadowRoot, shown = window.shown = [];
            new MutationObserver(() => { const e = root.querySelector('[data-testid=out],[data-testid=error]'); if (e) shown.push(e.innerText); })
              .observe(root, { childList: true, subtree: true, characterData: true });""")
        Select(q(d, '[data-testid=to]')).select_by_value('fr')
        assert 'minutes' in wait_result(d).text.lower()
        time.sleep(0.5)  # the first one would be here by now
        shown = set(d.execute_script('return shown'))
        assert len(shown) == 1 and 'train' in shown.pop(), f'shown on the way: {d.execute_script("return shown")}'
    finally:
        MOCK.well()


def retry_then_second_google(d):
    """No engine answers; then all but Google's first address do, and "Try again" gets the answer of the second. 500, not
    503: that would switch the engine off for a minute."""
    d.get(f'{PAGES}/more.html')
    hosts = ('translate-pa.googleapis.com', 'translate.googleapis.com', 'edge.microsoft.com')
    MOCK.fail.update({h: 500 for h in hosts})
    try:
        ask(d, 'broken')
        err = wait(d, lambda: q(d, '[data-testid=error]'), msg='no error shown')
        assert err.text.count('server error') == 3 and 'Google (alt)' in err.text and 'Bing' in err.text, err.text
        for h in hosts[1:]:
            del MOCK.fail[h]
        err.find_element(By.CSS_SELECTOR, 'button').click()
        assert 'gracias' in wait_result(d).text.lower()
        assert q(d, '[data-testid=engine]').text.startswith('Google (alt)'), q(d, '[data-testid=engine]').text
    finally:
        MOCK.well()


def google_hangs_icon_goes(d):
    """Google never answers: the next engine does after 6 s. Meanwhile, in another tab, an icon that nobody clicks: it stays
    for 4 s and goes."""
    first = d.current_window_handle
    d.get(f'{PAGES}/more.html')
    MOCK.hang.add('translate-pa.googleapis.com')
    try:
        ask(d, 'hang')
        t0 = time.monotonic()
        d.switch_to.new_window('tab')
        try:
            d.get(f'{PAGES}/basic.html')
            select_paragraph(d, 'pl')
            icon_at(d)
            t = time.monotonic()
            time.sleep(3)
            assert q(d, '[data-testid=icon]'), 'the icon left before its time'
            wait(d, lambda: q(d, '[data-testid=icon]') is None, 2, 'the icon stays')
            print(f'   icon gone after {time.monotonic() - t:.1f} s')
        finally:
            d.close()
            d.switch_to.window(first)
        out = wait_result(d, 8)
        assert 'mañana' in out.text.lower(), out.text
        assert q(d, '[data-testid=engine]').text.startswith('Google (alt)'), q(d, '[data-testid=engine]').text
        assert time.monotonic() - t0 > 5, 'Google was not given its time: nothing tested'
    finally:
        MOCK.well()


# --- icon and bubble

def icon_follows(d):
    """At the pointer, away with a scroll, and back at the end of the text after a selection made with the keyboard."""
    d.get(f'{PAGES}/basic.html')
    w = rect(d, d.find_element(By.ID, 'word'))
    p = ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
    click_at(d, *p, 2)
    icon_at(d)
    time.sleep(0.2)  # entry animation is 120 ms
    i = icon_at(d)
    assert near(i[:2], (p[0] + 6, p[1] + 10), 2), f'icon at {i[:2]}, pointer at {p}'
    d.execute_script('scrollBy(0, 5)')
    wait(d, lambda: q(d, '[data-testid=icon]') is None, 1, 'the icon stays where the text was')
    ActionChains(d).key_down(Keys.SHIFT).send_keys(Keys.ARROW_RIGHT).send_keys(Keys.ARROW_RIGHT).send_keys(Keys.ARROW_RIGHT).key_up(Keys.SHIFT).perform()
    icon_at(d)
    time.sleep(0.2)
    end = d.execute_script("const r = getSelection().getRangeAt(0); const b = r.getBoundingClientRect(); return [r.toString(), b.right, b.bottom]")
    assert end[0].startswith('house') and len(end[0]) > 5, f'the keys did not change the selection: {end[0]!r}'
    i = icon_at(d)
    assert near(i[:2], (end[1] + 6, end[2] + 10), 2), f'icon at {i[:2]}, text ends at {end[1:]}'


def made_up_events(d):
    """Events from the page's own script neither bring the icon for a text the page has selected, nor close the bubble."""
    make = """for (const [t, o] of arguments[0]) document.getElementById('pl').dispatchEvent(new (t.startsWith('key') ? KeyboardEvent : PointerEvent)(t, { bubbles: true, composed: true, button: 0, clientX: 300, clientY: 400, ...o }))"""
    d.get(f'{PAGES}/basic.html')
    base.select_by_script(d, 'pl')
    d.execute_script(make, [['pointerdown', {}], ['pointerup', {}], ['keyup', {'key': 'Shift'}]])
    no_icon(d, 'icon by a made-up event')
    open_panel(d, 'pl')
    d.execute_script(make, [['pointerdown', {}], ['keydown', {'key': 'Escape'}]])
    time.sleep(0.2)
    assert q(d, '[data-testid=out]'), 'closed by a made-up event'


def gear(d):
    first = d.current_window_handle
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    before = set(d.window_handles)
    q(d, '.foot .btn[title=Settings]').click()
    new = wait(d, lambda: set(d.window_handles) - before, 5, 'the gear opens nothing').pop()
    try:
        d.switch_to.window(new)
        wait(d, lambda: d.current_url.endswith('/options.html') and d.find_elements(By.CSS_SELECTOR, '.engine'), 5, f'not the settings: {d.current_url}')
    finally:
        d.close()
        d.switch_to.window(first)


def theme_system(d):
    with settings(d, theme='system'):
        try:
            for scheme, bg, page in (('light', 'rgb(255, 255, 255)', 'rgb(244, 246, 250)'), ('dark', 'rgb(27, 31, 42)', 'rgb(18, 21, 29)')):
                color_scheme(d, scheme)
                base.goto_options(d)
                # the page takes its theme in an effect after the first paint
                wait(d, lambda: d.execute_script('return getComputedStyle(document.body).backgroundColor') == page, 1, f'options page not {scheme} with a {scheme} system')
                d.get(f'{PAGES}/basic.html')
                open_panel(d, 'pl')
                got = d.execute_script('return getComputedStyle(arguments[0]).backgroundColor', q(d, '[data-testid=panel]'))
                assert got == bg, f'bubble with a {scheme} system: {got}'
        finally:
            color_scheme(d, None)


def bubble_at_the_edges(d):
    """8 px from the text and from the edge of the window: under a text at the right edge, over one in the bottom corner."""
    d.get(f'{PAGES}/more.html')
    vw, vh = free_area(d)
    for el_id in ('right', 'corner'):
        base.open_settled(d, el_id)
        t, b = rect(d, d.find_element(By.ID, el_id)), box(d)
        assert abs(b[2] - (vw - 8)) <= 1.5, f'{el_id}: panel {b} in {vw}x{vh}'
        assert abs(b[1] - (t[3] + 8)) <= 4 if el_id == 'right' else abs(b[3] - (t[1] - 8)) <= 4, f'{el_id}: panel {b}, text {t}'
        base.close_bubble(d)


# --- the options page

def alert(d):
    a = d.find_elements(By.CSS_SELECTOR, '[role=alert]')
    return a[0].text if a and a[0].is_displayed() else ''


def stored(d):
    """{} in a profile where nothing was ever saved."""
    return ext_eval(d, 'return (await browser.storage.sync.get("settings")).settings') or {}


def number_held(d):
    """An arrow key held in the number field: one write, not one per step. Chrome refuses the 121st in a minute."""
    base.goto_options(d)
    try:
        ext_eval(d, "document.documentElement.dataset.writes = 0; browser.storage.onChanged.addListener(() => { document.documentElement.dataset.writes++; });")
        opt(d, '#max').click()
        opt(d, '#max').send_keys(Keys.ARROW_UP * 40)
        shown = value(d, '#max')
        assert int(shown) >= 8800, f'the keys do not step the number: {shown}'
        wait(d, lambda: stored(d).get('maxChars') == int(shown), 3, f'{shown} is not stored')
        writes = int(d.execute_script('return document.documentElement.dataset.writes'))
        assert writes <= 2 and value(d, '#max') == shown, f'{writes} writes for 40 steps'
        # typed: when the field is left
        opt(d, '#max').send_keys(Keys.CONTROL, 'a')
        opt(d, '#max').send_keys('70')
        opt(d, 'h1').click()
        wait(d, lambda: stored(d).get('maxChars') == 70, 0.3, 'not stored when the field is left')
    finally:
        ext_eval(d, 'await browser.storage.sync.set({ settings: {} })')


def number_left_at_once(d):
    """The page goes away before the short wait of the number field is over."""
    base.goto_options(d)
    try:
        opt(d, '#max').click()
        opt(d, '#max').send_keys(Keys.ARROW_UP)
        shown = value(d, '#max')
        d.execute_script('document.documentElement.dataset.old = 1; location.reload()')
        wait(d, lambda: d.execute_script('return !document.documentElement.dataset.old') and d.find_elements(By.ID, 'max'), msg='no reload')
        assert shown != '5000' and value(d, '#max') == shown, f'{shown} is lost: {value(d, "#max")}'
    finally:
        ext_eval(d, 'await browser.storage.sync.set({ settings: {} })')


def clicks_left_at_once(d):
    """Two changes and the page is gone while the first is still being stored: both count."""
    base.goto_options(d)
    try:
        slow_saves(d)
        d.execute_script("""document.documentElement.dataset.old = 1;
            document.getElementById('dict').click(); document.getElementById('en-bing').click(); location.reload()""")
        wait(d, lambda: d.execute_script('return !document.documentElement.dataset.old') and d.find_elements(By.ID, 'dict'), msg='no reload')
        assert not opt(d, '#dict').is_selected() and not opt(d, '#en-bing').is_selected(), 'a change is lost'
    finally:
        base.set_storage(d, 'sync', {'settings': {}})
        time.sleep(0.2)


def save_refused(d):
    """The browser refuses to write: said at once, nothing typed or clicked goes back, and the last state is stored when it
    takes writes again (every 5 s, also after the message)."""
    base.goto_options(d)
    try:
        refuse_saves(d, True)
        opt(d, '#excl').send_keys('mine.example')
        opt(d, 'h1').click()
        said = wait(d, lambda: alert(d), 1, 'a change that was not stored, and no message')
        assert 'Not saved yet' in said and not d.find_elements(By.CSS_SELECTOR, '.toast'), said
        opt(d, '#en-bing').click()
        opt(d, '#en-google').click()
        opt(d, '#en-google').click()
        opt(d, '#target').find_element(By.CSS_SELECTOR, 'option[value=fr]').click()
        time.sleep(0.3)
        on_screen = lambda: (value(d, '#excl'), opt(d, '#en-bing').is_selected(), opt(d, '#en-google').is_selected(), value(d, '#target'))
        want = ('mine.example', False, True, 'fr')
        assert on_screen() == want and alert(d), f'on screen {on_screen()}'
        assert not stored(d).get('excludedHosts'), 'stored: nothing tested'
        refuse_saves(d, False)
        wait(d, lambda: not alert(d), 6, 'the message stays')
        s = stored(d)
        got = (s['excludedHosts'], {e['id']: e['enabled'] for e in s['engines']}['bing'], {e['id']: e['enabled'] for e in s['engines']}['google'], s['targetLang'])
        assert got == (['mine.example'], False, True, 'fr') and on_screen() == want, f'stored {got}, on screen {on_screen()}'
    finally:
        ext_eval(d, 'await browser.storage.sync.set({ settings: {} })')


def key_saved_while_refused(d):
    """The DeepL key is stored elsewhere than the settings: saving it says nothing about those, their warning stays until they are stored."""
    base.goto_options(d)
    try:
        refuse_saves(d, True)
        opt(d, '#dict').click()
        wait(d, lambda: 'Not saved yet' in alert(d), 1, 'a change that was not stored, and no message')
        ext_eval(d, "await browser.storage.local.set({ deeplKey: 'old-key:fx' })")
        wait(d, lambda: value(d, '#deepl') == 'old-key:fx', 2, 'the key does not arrive')
        opt(d, '#deepl').send_keys(Keys.CONTROL, 'a')
        opt(d, '#deepl').send_keys(Keys.DELETE)  # an empty key needs no permission in Zen
        opt(d, '#deepl-save').click()
        wait(d, lambda: not opt(d, '#deepl-save').is_enabled(), 2, 'the key is not saved')
        time.sleep(0.2)
        assert 'Not saved yet' in alert(d), f'the warning is gone: {alert(d)!r}'
        assert stored(d).get('showDict') is not False, 'stored: nothing tested'
        refuse_saves(d, False)
        wait(d, lambda: not alert(d), 6, 'the message stays')
        assert stored(d)['showDict'] is False
    finally:
        refuse_saves(d, False)
        ext_eval(d, "await browser.storage.local.set({ deeplKey: '' }); await browser.storage.sync.set({ settings: {} })")


def save_too_long(d):
    """More sites than the browser has room for: said, the typed list stays, other settings are still saved, and a shorter list is."""
    base.goto_options(d)
    try:
        hosts = [f'host{i:04}.example.com' for i in range(450)]
        d.execute_script("""const e = document.getElementById('excl'); e.focus(); e.value = arguments[0]; e.dispatchEvent(new Event('input', { bubbles: true }));
            e.dispatchEvent(new Event('change', { bubbles: true })); e.blur()""", '\n'.join(hosts))
        said = wait(d, lambda: alert(d), 1, 'a list that was not stored, and no message')
        assert 'too long' in said, said
        opt(d, '#dict').click()
        wait(d, lambda: d.find_elements(By.CSS_SELECTOR, '.toast'), msg='not saved')
        s = stored(d)
        assert s['showDict'] is False and s['excludedHosts'] == [], s
        assert value(d, '#excl') == '\n'.join(hosts) and 'too long' in alert(d), 'the typed list or the message is gone'
        d.execute_script("""const e = document.getElementById('excl'); e.focus(); e.value = arguments[0]; e.dispatchEvent(new Event('input', { bubbles: true }));
            e.dispatchEvent(new Event('change', { bubbles: true })); e.blur()""", '\n'.join(hosts[:300]))
        wait(d, lambda: len(stored(d)['excludedHosts']) == 300, 3, 'a shorter list is not stored')
        assert not alert(d), alert(d)
    finally:
        ext_eval(d, 'await browser.storage.sync.set({ settings: {} })')


# --- one frame, the one the user is in

FRAME_IN_ROOT = """
    const h = document.createElement('div'), f = window.inRoot = document.createElement('iframe');
    h.style.cssText = 'position:absolute;left:510px;top:250px'; f.src = 'basic.html'; f.style.cssText = 'left:0;top:0;width:500px;height:240px;box-sizing:border-box;border:1px solid #888';
    document.body.append(h); h.attachShadow({ mode: arguments[0] }).append(f);"""


def panels(d):
    """Where a bubble is open."""
    return d.execute_script("""
        const has = (doc) => !!doc?.querySelector('burbuja-ui')?.shadowRoot.querySelector('[data-testid=panel]');
        return [...(has(document) ? ['page'] : []), ...['plain', 'blank', 'srcdoc'].filter((i) => has(document.getElementById(i)?.contentDocument)), ...(has(window.inRoot?.contentDocument) ? ['root'] : [])];""")


def one_frame(d):
    """The shortcut with something selected in several frames: only the frame the user is in translates. An old selection in
    another one, of a mail for example, is never sent."""
    root = lambda d: click_at(d, 610, 305, 3)
    page, plain, blank = (lambda d: select_paragraph(d, 'pl')), (lambda d: select_in_frame(d, 'plain')), (lambda d: select_in_frame(d, 'blank'))
    with base.options_and_page(d, 'frames.html'):
        for what, steps, want in (
                ('old in two frames, new in the page', (plain, blank, page), 'page'), ('old in the page, new in a frame', (page, plain), 'plain'),
                ('old in one frame, new in another', (plain, blank), 'blank'), ('in a frame, then a tool of the page', (plain, tool), 'plain'),
                ('in a frame, then a tool of the page selects there', (plain, lambda d: tool(d, True)), 'page'),
                ('old in the page, new in a frame in an open root', (page, 'open', root), 'root'), ('the same in a closed root', (page, 'closed', root), 'root'),
                ('old in a frame in a closed root, new in the page', ('closed', root, page), 'page')):
            for bar in ADDRESS_BAR:
                frames_page(d)
                for step in steps:
                    if isinstance(step, str):
                        d.execute_script(FRAME_IN_ROOT, step)
                        wait(d, lambda: d.execute_script("return window.inRoot.contentDocument?.documentElement?.dataset.burbuja === 'loaded'"), 5, 'no content script in the frame in the root')
                    else:
                        step(d)
                        time.sleep(0.15)
                shortcut(d, bar)
                time.sleep(0.6)
                assert panels(d) == [want], f'{what}{", focus in the address bar" if bar else ""}: bubbles in {panels(d)}, expected {want}'


BOXED = """
    const f = document.createElement('iframe'); f.id = 'boxed'; f.sandbox = ''; f.srcdoc = '<p style="margin:20px">Do widzenia, moja droga.</p>'; f.style.cssText = 'left:510px;top:250px';
    document.body.append(f);"""


def by_shortcut(d, *steps, bar=False, keys=False):
    """Where the bubbles are after these steps on frames.html and the shortcut. keys: the page gets its keys too, as from a real keyboard
    (what WebDriver presses in the browser's window never reaches it)."""
    frames_page(d)
    d.execute_script(BOXED)
    time.sleep(0.3)
    for step in steps:
        step(d)
        time.sleep(0.2)
    if keys:
        ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
        time.sleep(0.05)
    shortcut(d, bar)
    time.sleep(0.6)
    return panels(d)


def in_page(d):
    select_paragraph(d, 'pl')


def drag_in_page(d):
    """One press only: at that moment the focus is still where it was."""
    r = rect(d, d.find_element(By.ID, 'pl'))
    y = (r[1] + r[3]) / 2
    base.press_drag(d, (r[0] + 1, y), (r[0] + 90, y), (r[0] + 180, y))
    assert d.execute_script('return getSelection().toString()'), 'nothing selected in the page'


def in_plain(d):
    select_in_frame(d, 'plain')


def in_boxed(d):
    r = rect(d, d.find_element(By.ID, 'boxed'))
    click_at(d, r[0] + 100, r[1] + 33, 3)


def in_field(d):
    r = d.execute_script("const o = document.getElementById('plain').getBoundingClientRect(), r = document.getElementById('plain').contentDocument.getElementById('field').getBoundingClientRect(); return [o.left + r.left, o.top + r.top]")
    click_at(d, r[0] + 20, r[1] + 12, 2)
    assert d.execute_script("const f = document.getElementById('plain').contentDocument.getElementById('field'); return f.selectionEnd > f.selectionStart"), 'nothing selected in the field'


def in_top_field(d):
    d.execute_script("const i = document.createElement('input'); i.id = 'top'; i.value = 'Dobranoc'; i.style.cssText = 'position:absolute;left:600px;top:600px;width:200px;height:30px'; document.body.append(i)")
    click_at(d, 620, 616, 2)
    assert d.execute_script("const f = document.getElementById('top'); return f.selectionEnd > f.selectionStart"), 'nothing selected in the field'


def grab(d):
    """The page takes the focus."""
    d.execute_script("const b = document.createElement('button'); b.style.cssText = 'position:absolute;left:600px;top:600px'; document.body.append(b); b.focus()")
    assert d.execute_script('return document.activeElement.localName') == 'button', 'the page did not get the focus: nothing tested'


def back_to_plain(d):
    """The page puts the focus back into the frame, as an editor may."""
    d.execute_script("const f = document.getElementById('plain'); f.focus(); f.contentWindow.focus()")
    time.sleep(0.2)
    assert d.execute_script('return document.activeElement.id') == 'plain', 'the frame did not get the focus: nothing tested'


def tool(d, selects=False):
    """A button of the page: a press on it leaves the focus in the frame. selects: and it selects a text of the page."""
    d.execute_script("""const b = document.createElement('button'); b.textContent = 'Bold'; b.style.cssText = 'position:absolute;left:600px;top:600px;width:80px;height:30px';
        b.onmousedown = (e) => e.preventDefault(); if (arguments[0]) b.onclick = () => getSelection().selectAllChildren(document.getElementById('pl')); document.body.append(b);""", selects)
    click_at(d, 640, 615)


def tool_selects(d):
    tool(d, True)


def address_bar(d):
    """Zen only: the focus out of the page. Then a click by window_click, as WebDriver's own does not bring it back first."""
    with d.context(d.CONTEXT_CHROME):
        d.execute_script('window.focus(); gURLBar.focus()')


def window_click(d, x, y, times=1):
    """In the browser's window, at this point of the page: Zen's window takes it to the page as it does with a real one."""
    with d.context(d.CONTEXT_CHROME):
        r = d.execute_script('const r = gBrowser.selectedBrowser.getBoundingClientRect(); return [r.left, r.top]')
        click_at(d, r[0] + x, r[1] + y, times)


def boxed_from_bar(d):
    r = rect(d, d.find_element(By.ID, 'boxed'))
    address_bar(d)
    time.sleep(0.2)
    window_click(d, r[0] + 100, r[1] + 33, 3)
    time.sleep(0.2)
    at = d.execute_script('return [document.hasFocus(), document.activeElement.id]')
    assert at == [True, 'boxed'], f'the click did not reach the frame: {at}'


def fake_blur(d):
    d.execute_script("const w = document.getElementById('plain').contentWindow; w.dispatchEvent(new w.FocusEvent('blur'))")


def fake_focus(d):
    d.execute_script("dispatchEvent(new FocusEvent('focus')); dispatchEvent(new FocusEvent('blur'))")


def bare_shift(d):
    ActionChains(d).key_down(Keys.SHIFT).key_up(Keys.SHIFT).perform()
    time.sleep(0.4)


def shift_and_boxed(d):
    ActionChains(d).key_down(Keys.SHIFT).send_keys(Keys.ARROW_LEFT).key_up(Keys.SHIFT).perform()
    in_boxed(d)
    time.sleep(0.4)


def frame_of_no_script(d):
    """The user selects in a frame that no add-on may run in, a sandbox without an origin. We cannot translate that, and an older text of
    another frame, or of the page, is not what the shortcut means."""
    bad = []
    with canned(), base.options_and_page(d, 'frames.html'):
        for bar in ADDRESS_BAR:
            for what, steps, want in (('old in a frame', (in_plain, in_boxed), []), ('old in the page', (in_page, in_boxed), []), ('old in both', (in_plain, in_page, in_boxed), []), ('there, the page and there again', (in_boxed, drag_in_page, in_boxed), []),
                                      ('old in the page, then a tool of the page', (in_page, in_boxed, tool), []), ('old in both, then a tool of the page', (in_page, in_plain, in_boxed, tool), []),
                                      ('the page takes the focus', (in_plain, in_boxed, grab), []), ('the page takes the focus, old in the page', (in_page, in_boxed, grab), []),
                                      ('the page takes the focus twice', (in_plain, grab, in_boxed, grab), []), ('the page takes the focus and is left again', (in_plain, grab, in_boxed), []),
                                      ('the page puts the focus back', (in_plain, in_boxed, back_to_plain), []), ('the page puts the focus back, then takes it', (in_plain, in_boxed, back_to_plain, grab), []),
                                      ('left at once after a selection with the keys', (in_plain, shift_and_boxed, grab), []),
                                      ('the frame says that it had the focus', (in_plain, in_boxed, grab, fake_blur), []),
                                      *([] if len(ADDRESS_BAR) < 2 else [('through the address bar', (in_plain, boxed_from_bar, grab), []), ('through the address bar, old in the page', (in_page, boxed_from_bar, grab), [])]),
                                      ('and back to the frame', (in_plain, in_boxed, in_plain), ['plain']), ('and back to the page', (in_plain, in_boxed, in_page), ['page'])):
                got = by_shortcut(d, *steps, bar=bar)
                if got != want:
                    bad.append(f'{what}{", focus in the address bar" if bar else ""}: bubbles in {got}, expected {want}')
    assert not bad, bad


def focus_taken_back(d):
    """The page takes the focus out of the frame that the user has just selected in: the shortcut still means that text. Not if a text of
    the page was selected after it by something that presses nothing there, as the browser's own search does."""
    with canned(), base.options_and_page(d, 'frames.html'):
        for what, steps, want in (('nothing else selected', (in_plain, grab), 'plain'), ('old in the page', (in_page, in_plain, grab), 'plain'), ('made up events of the page after it', (in_plain, grab, fake_focus), 'plain'),
                                  ('new in the page', (in_plain, grab, lambda d: base.select_by_script(d, 'pl')), 'page')):
            for bar, keys in [(b, False) for b in ADDRESS_BAR] + [(False, True)]:
                got = by_shortcut(d, *steps, bar=bar, keys=keys)
                assert got == [want], f'{what}{", focus in the address bar" if bar else ""}{", with the keys" if keys else ""}: bubbles in {got}, expected {want}'


def late_page(d):
    """The text is selected in a frame while the page around it is still loading, without our script."""
    with base.options_and_page(d, 'basic.html'):
        d.execute_script("location.href = 'late.html'")
        ours = lambda sel: d.execute_script(f"return ({sel})?.documentElement?.dataset.burbuja === 'loaded'")
        wait(d, lambda: ours("document.getElementById('plain')?.contentDocument"), 5, 'no content script in the frame')
        time.sleep(0.2)
        select_in_frame(d, 'plain')
        time.sleep(0.2)
        assert not ours('document'), 'the page had our script before: nothing tested'
        wait(d, lambda: ours('document'), 6, 'no content script in the page')
        shortcut(d)
        time.sleep(0.6)
        assert panels(d) == ['plain'], f'bubbles in {panels(d)}'


def click_in(d, frame, x, y, times):
    """In a frame of another origin than the page: WebDriver's events reach Zen's process of that one only from inside."""
    d.switch_to.frame(frame)
    click_at(d, x, y, times)
    d.switch_to.default_content()


def worker_stops(d):
    """Only Chrome's does."""


def allow_key(d):
    """Firefox asks before the DeepL key may be sent."""
    base.answer_prompt(d, True)


def forbid_key(d):
    base.withdraw_consent(d)


@contextlib.contextmanager
def deepl_first(d, key, status):
    """DeepL, first in the order and with a key that no other case has used, answers with this status. Into French: what it answered in
    other cases may be in the cache."""
    base.goto_options(d)
    base.set_select(d, '#target', 'fr')
    base.set_deepl_key(d, key)
    allow_key(d)
    wait(d, lambda: not opt(d, '#deepl-save').is_enabled(), msg='key not saved')
    base.move_deepl(d, 1, 3)
    MOCK.fail['api-free.deepl.com'] = status
    MOCK.seen.clear()
    try:
        yield lambda: sum('deepl' in s for s in MOCK.seen)
    finally:
        MOCK.well()
        base.goto_options(d)
        d.refresh()
        wait(d, lambda: d.find_elements(By.ID, 'deepl'))
        base.set_select(d, '#target', '')
        base.move_deepl(d, 2, 3)
        base.set_deepl_key(d, '')
        wait(d, lambda: not opt(d, '#deepl-save').is_enabled(), msg='key not removed')
        forbid_key(d)


def deepl_quota(d):
    """The key has no characters left (456): the bubble says so, with the engine that answered instead, and DeepL does not get the next
    text. Chosen by hand it is asked."""
    with deepl_first(d, 'spent-key:fx', 456) as asked:
        assert 'bad' in base.deepl_test_class(d), 'DeepL answered without quota'
        res = [r.text for r in d.find_elements(By.CSS_SELECTOR, '.engine .result')]
        assert any('character limit' in r for r in res), f'Test does not say that the quota is used up: {res}'
        for _ in range(2):
            worker_stops(d)
            d.get(f'{PAGES}/basic.html')
            open_panel(d, 'pl')
            note = q(d, '[data-testid=quota]')
            assert note and 'character limit' in note.text and note.text.endswith('Google answered this time.'), note and note.text
            assert asked() == 1, f'DeepL got {asked()} texts'
        d.save_screenshot(f'{base.OUT}/deepl-quota.png')
        q(d, '[data-testid=engine]').click()
        wait(d, lambda: q(d, '.menu [data-engine=deepl]')).click()
        err = wait(d, lambda: q(d, '[data-testid=error]'), msg='no error for DeepL without quota')
        assert 'character limit' in err.text and 'rejected' not in err.text, err.text
        assert asked() == 2, asked()
        err.find_element(By.CSS_SELECTOR, 'button').click()
        wait_result(d)
        assert q(d, '[data-testid=engine]').text.startswith('Google') and asked() == 2, asked()
        # DeepL alone: a new selection is not sent, Retry is. Into Italian: the answer stays in the cache, and the next cases want none in French.
        with canned():
            base.goto_options(d)
            only = [{'id': i, 'enabled': i == 'deepl'} for i in ('deepl', 'google', 'google-gtx', 'bing')]
            ext_eval(d, f"await browser.storage.sync.set({{ settings: {{ targetLang: 'it', engines: {json.dumps(only)} }} }})")
            try:
                worker_stops(d)
                d.get(f'{PAGES}/basic.html')
                select_paragraph(d, 'pl')
                wait(d, lambda: q(d, '[data-testid=icon]'), msg='no icon').click()
                retry = lambda: wait(d, lambda: q(d, '[data-testid=error] button'), msg='no Retry')
                retry()
                assert asked() == 2, f'a new selection went to DeepL: {asked()}'
                retry().click()
                wait(d, lambda: asked() == 3, msg='Retry did not ask DeepL')
                retry()
                MOCK.well()
                retry().click()
                wait_result(d)
                assert asked() == 4 and q(d, '[data-testid=engine]').text.startswith('DeepL'), asked()
            finally:
                base.goto_options(d)
                ext_eval(d, "await browser.storage.sync.set({ settings: { targetLang: 'fr' } })")  # deepl_first puts that one back


def deepl_other_errors(d):
    """A rejected key, too many requests and a broken server are no used up quota."""
    for status, says in ((403, 'key rejected'), (429, 'rate limited'), (500, 'server error')):
        with deepl_first(d, f'key-{status}:fx', status):
            d.get(f'{PAGES}/basic.html')
            open_panel(d, 'pl')
            assert q(d, '[data-testid=engine]').text.startswith('Google'), q(d, '[data-testid=engine]').text
            assert q(d, '[data-testid=quota]') is None, status
            q(d, '[data-testid=engine]').click()
            wait(d, lambda: q(d, '.menu [data-engine=deepl]')).click()
            err = wait(d, lambda: q(d, '[data-testid=error]'), msg=f'no error for {status}')
            assert says in err.text and 'limit is raised' not in err.text, err.text


def page_of_no_script(d):
    """A frame in a page that no content script runs in, one of an add-on, here our own settings. In Chrome also after the worker was
    stopped, which had heard of the frame. And from there on to a frame that our script does not run in either."""
    def add(d, box, left, name):
        d.execute_script("""const f = document.createElement('iframe'); f.id = arguments[2]; f.style.cssText = `position:fixed;z-index:9;top:0;left:${arguments[1]}px;width:400px;height:420px;background:#fff`;
            f.style.border = 0; if (arguments[0]) { f.sandbox = ''; f.srcdoc = arguments[0]; } else f.src = `http://127.0.0.1:8765/bye.html?${Date.now() % 1e4}`; document.body.append(f)""", box, left, name)
    with canned(), base.options_and_page(d, 'basic.html'):
        base.goto_options(d)
        add(d, '', 0, 'bye')
        add(d, '<p style="margin:20px">Do widzenia, moja droga.</p>', 420, 'boxed')
        time.sleep(1)
        click_in(d, 'bye', 100, 33, 3)
        time.sleep(0.3)
        worker_stops(d)
        MOCK.full.clear()
        shortcut(d)
        time.sleep(0.8)
        assert any('Do widzenia' in x for x in MOCK.full), f'nothing translated: {MOCK.full}'
        # Other texts, above the bubble, and others in each run: for one that is in the cache nothing would be sent. That this one is sent
        # shows that the press gets there.
        click_in(d, 'bye', 100, 9, 3)
        time.sleep(0.3)
        shortcut(d)
        time.sleep(0.8)
        assert any('po raz drugi' in x for x in MOCK.full), f'the second text not sent: {[x[:200] for x in MOCK.full]}'
        click_in(d, 'bye', 300, 9, 3)
        click_in(d, 'boxed', 100, 33, 3)
        time.sleep(0.3)
        MOCK.full.clear()
        shortcut(d)
        time.sleep(0.8)
        assert not MOCK.full, f'the text of the frame before was sent: {MOCK.full}'
        # and the page puts the focus back into the first one, where the user has not been since (told = false)
        d.execute_script("document.getElementById('bye').focus()")
        time.sleep(0.3)
        assert d.execute_script('return document.activeElement.id') == 'bye', 'the focus is not in the frame: nothing tested'
        shortcut(d)
        time.sleep(0.8)
        assert not MOCK.full, f'the text of a frame that the page went back to was sent: {MOCK.full}'


def frame_used_again(d):
    """What makes a frame tell again that the user is in it: the first press after it had lost the focus, also where nothing gets selected
    outside of a field (here(), told = false); and each new selection, as a tool of the page may have been pressed meanwhile without
    taking the focus (here(true))."""
    def more_keys(d):
        ActionChains(d).key_down(Keys.SHIFT).send_keys(Keys.ARROW_LEFT).send_keys(Keys.ARROW_LEFT).key_up(Keys.SHIFT).perform()
        time.sleep(0.4)
    with canned(), base.options_and_page(d, 'frames.html'):
        # grab: with the focus still in the frame, that alone would tell
        for bar in ADDRESS_BAR:
            for what, steps, want in (('a field in the frame, the page, the field again', (in_field, in_page, in_field), 'plain'),
                                      ('in a frame, a tool of the page, on with the keys in the frame', (in_page, in_plain, tool, more_keys, grab), 'plain'),
                                      ('in a frame, a tool of the page selects there', (in_plain, tool_selects), 'page'),
                                      ('and then a key that selects nothing', (in_plain, tool_selects, bare_shift), 'page'),
                                      ('in a frame, then in a field of the page', (in_plain, in_top_field), 'page'), ('in the page, then in a field of the frame', (in_page, in_field), 'plain')):
                got = by_shortcut(d, *steps, bar=bar)
                assert got == [want], f'{what}{", focus in the address bar" if bar else ""}: bubbles in {got}, expected {want}'


def typing_elsewhere(d):
    """The bubble of a frame was entered with Tab, then a press or Esc in the page closes it: the focus stays in the page, with what is typed."""
    with canned(), base.options_and_page(d, 'frames.html'):
        for how in ('a click', 'Esc'):
            frames_page(d)
            in_field(d)
            before = d.execute_script("return document.getElementById('plain').contentDocument.getElementById('field').value")
            d.execute_script("const i = document.createElement('input'); i.id = 'top'; i.style.cssText = 'position:absolute;left:600px;top:600px;width:200px;height:30px'; document.body.append(i)")
            shortcut(d)
            wait(d, lambda: in_frame(d, 'plain', '[data-testid=out]'), msg='no translation')
            ActionChains(d).send_keys(Keys.TAB).perform()
            assert d.execute_script("return !!document.getElementById('plain').contentDocument.querySelector('burbuja-ui').shadowRoot.activeElement"), 'Tab does not go into the bubble: nothing tested'
            if how == 'Esc':
                d.execute_script("document.getElementById('top').focus()")
                time.sleep(0.2)
                ActionChains(d).send_keys(Keys.ESCAPE).perform()
            else:
                click_at(d, 650, 615)
            wait(d, lambda: panels(d) == [], 2, f'{how} in the page does not close the bubble')
            time.sleep(0.2)
            ActionChains(d).send_keys('xyz').perform()
            got = d.execute_script("return [document.getElementById('top').value, document.getElementById('plain').contentDocument.getElementById('field').value]")
            assert got == ['xyz', before], f'{how}: what is typed goes to {got}'


def two_frames_in_a_frame(d):
    """The frame with the old text and the one of no script are both in a third one: for the page the focus is in the same place."""
    bad = []
    with canned(), base.options_and_page(d, 'basic.html'):
        n = 0
        for steps in ('A B', 'A B grab', 'B A', *([] if len(ADDRESS_BAR) < 2 else ['A bar B', 'A B bar', 'A bar B bar', 'A bar B grab', 'A bar'])):
            n += 1
            d.get(f'{PAGES}/basic.html')
            d.execute_script("""const p = document.createElement('iframe'); p.id = 'P'; p.style.cssText = 'position:fixed;left:0;top:300px;width:900px;height:260px;background:#fff';
                p.srcdoc = `<body style="margin:0"><iframe id="A" style="position:absolute;left:0;top:0;width:420px;height:240px" srcdoc="<p style='margin:20px'>Do widzenia ${arguments[0]}, moja droga.</p>"></iframe><iframe sandbox style="position:absolute;left:440px;top:0;width:420px;height:240px" srcdoc="<p style='margin:20px'>Moja droga.</p>"></iframe>`; document.body.append(p)""", n)
            wait(d, lambda: d.execute_script("return document.getElementById('P').contentDocument?.getElementById('A')?.contentDocument?.documentElement?.dataset.burbuja === 'loaded'"), 5, 'no content script in the frame')
            time.sleep(0.3)
            for s in steps.split():
                click = click_at if len(ADDRESS_BAR) < 2 else window_click
                {'A': lambda: click(d, 100, 335, 3), 'B': lambda: click(d, 540, 335, 3), 'bar': lambda: address_bar(d), 'grab': lambda: grab(d)}[s]()
                time.sleep(0.3)
            MOCK.full.clear()
            shortcut(d)
            time.sleep(0.7)
            sent = any('Do widzenia' in x for x in MOCK.full)
            if sent != (steps in ('B A', 'A bar')):
                bad.append(f'{steps}: the text of A was {"" if sent else "not "}sent')
    assert not bad, bad


def frame_in_root_only(d):
    """The only frame of the page is in a shadow root, where window.length does not count it."""
    with base.options_and_page(d, 'basic.html'):
        d.execute_script(FRAME_IN_ROOT, 'open')
        wait(d, lambda: d.execute_script("return window.inRoot.contentDocument?.documentElement?.dataset.burbuja === 'loaded'"), 5, 'no content script in the frame')
        assert d.execute_script('return window.length') == 0, 'counted: nothing tested'
        open_panel(d, 'pl')
        time.sleep(0.2)
        click_at(d, 900, 420)
        wait(d, lambda: panels(d) == [], 2, f'a press in the frame: bubbles in {panels(d)}')


def press_around_a_frame(d):
    """A press or Esc outside of the bubble closes it also when that is in another frame, and one inside of it does not."""
    def bubble(f):
        select_in_frame(d, f)
        i = wait(d, lambda: in_frame(d, f, '[data-testid=icon]'), 3, f'no icon in the {f} frame')
        click_at(d, i['x'], i['y'])
        wait(d, lambda: in_frame(d, f, '[data-testid=out]'), msg=f'no translation in the {f} frame')
        time.sleep(0.2)

    def gone(how, f='plain'):
        wait(d, lambda: panels(d) == [], 1.5, f'{how}: the bubble in {panels(d)} stays')
    # not in the harness's first tab: messages from Zen's zen-empty-tab have no sender.tab (measured)
    with base.options_and_page(d, 'frames.html'):
        frames_page(d)
        d.execute_script("const i = document.createElement('input'); i.id = 'top'; i.style.cssText = 'position:absolute;left:600px;top:600px'; document.body.append(i)")
        for f in ('plain', 'blank'):
            bubble(f)
            i = in_frame(d, f, '[data-testid=copy]')
            click_at(d, i['x'], i['y'])
            time.sleep(0.3)
            assert panels(d) == [f], f'a press in the bubble: bubbles in {panels(d)}'
            click_at(d, 900, 700)
            gone('a press on the page')
        bubble('plain')
        d.execute_script("document.getElementById('top').focus()")
        time.sleep(0.2)
        assert panels(d) == ['plain'], 'closed by the focus alone'
        ActionChains(d).send_keys(Keys.ESCAPE).perform()
        gone('Esc in the page')
        bubble('plain')
        r = rect(d, d.find_element(By.ID, 'srcdoc'))
        click_at(d, r[0] + 300, r[1] + 200)
        gone('a press in another frame')
        open_panel(d, 'pl')
        time.sleep(0.2)
        click_at(d, r[0] + 480, 5)
        gone('a press in a frame, the bubble in the page')
        # the limit that README and the store texts name: we do not hear of a press in a frame of no script
        frames_page(d)
        d.execute_script(BOXED)
        open_panel(d, 'pl')
        time.sleep(0.3)
        in_boxed(d)
        time.sleep(0.4)
        assert panels(d) == ['page'], 'closed by a press in a frame of no script: say so in README and the store texts'


def low_frame(d):
    """A frame of 300x120: one line of the translation and all of the buttons are inside, also above a scrollbar."""
    for wide in (False, True):
        frames_page(d)
        d.execute_script("""const f = document.createElement('iframe'); f.id = 'low'; f.style.cssText = 'left:600px;top:300px;width:300px;height:120px;border:0'; f.srcdoc = arguments[0]; document.body.append(f)""",
                         '<body style="margin:0"><p id="pl" style="margin:8px">Dzień dobry, jak się masz dzisiaj?</p>' + ('<div style="width:900px;height:1px"></div>' if wide else ''))
        wait(d, lambda: d.execute_script("return document.getElementById('low').contentDocument?.documentElement?.dataset.burbuja === 'loaded'"), 5, 'no content script in the frame')
        click_at(d, 660, 318, 3)
        i = wait(d, lambda: in_frame(d, 'low', '[data-testid=icon]'), 3, 'no icon')
        click_at(d, i['x'], i['y'])
        wait(d, lambda: in_frame(d, 'low', '[data-testid=out]'), msg='no translation')
        time.sleep(0.3)
        d.save_screenshot(f'{base.OUT}/low-frame{"-wide" if wide else ""}.png')
        bad = d.execute_script("""
            const doc = document.getElementById('low').contentDocument, root = doc.querySelector('burbuja-ui').shadowRoot, v = doc.scrollingElement, out = [];
            for (const e of root.querySelectorAll('.foot, .foot button, .bar select')) {
              const r = e.getBoundingClientRect();
              if (r.left < 0 || r.top < 0 || r.right > v.clientWidth || r.bottom > v.clientHeight) out.push(`${e.dataset.testid ?? e.className} ends at ${r.right}x${r.bottom} of ${v.clientWidth}x${v.clientHeight}`);
            }
            const b = root.querySelector('.body').getBoundingClientRect();
            if (b.height < 20) out.push(`only ${b.height} px of text`);
            return out;""")
        assert not bad, bad
        i = in_frame(d, 'low', '[data-testid=close]')
        click_at(d, i['x'], i['y'])
        wait(d, lambda: not in_frame(d, 'low', '[data-testid=panel]'), 2, 'the close button takes no click')


def frame_written_again(d):
    """document.open() after our script ran in the frame, before and after there was something of ours in it."""
    frames_page(d)
    for n in range(3):
        d.execute_script("""const doc = document.getElementById('blank').contentDocument; doc.open(); doc.write('<p id="pl" style="margin:20px">Dzień dobry, jak się masz dzisiaj?</p>'); doc.close();""")
        time.sleep(0.2)
        select_in_frame(d, 'blank')
        i = wait(d, lambda: in_frame(d, 'blank', '[data-testid=icon]'), 3, f'no icon after it was written {n + 1} times')
        click_at(d, i['x'], i['y'])
        wait(d, lambda: in_frame(d, 'blank', '[data-testid=out]'), msg='no translation')
        time.sleep(0.2)
        i = in_frame(d, 'blank', '[data-testid=copy]')
        click_at(d, i['x'], i['y'])
        wait(d, lambda: in_frame(d, 'blank', '.toast'), 2, 'a click on Copy does nothing')
        n = d.execute_script("return document.getElementById('blank').contentDocument.querySelectorAll('burbuja-ui').length")
        assert n == 1, f'{n} elements of ours'
    ActionChains(d).send_keys(Keys.ESCAPE).perform()
    wait(d, lambda: not in_frame(d, 'blank', '[data-testid=panel]'), 2, 'Esc does not close')


# --- the page around

def div_modal(d):
    """A dialog of the page that is no dialog for the browser, closed by the page with a press outside of it. Not by a press on our
    icon or in our bubble. And the page hears nothing of a pointer that only moves over them."""
    d.get(f'{PAGES}/basic.html')
    d.execute_script("""
        const m = document.createElement('div'); m.id = 'm'; m.style.cssText = 'position:fixed;left:100px;top:300px;width:400px;height:120px;background:#eee;z-index:50';
        m.innerHTML = '<p id="mt">Dzień dobry, jak się masz dzisiaj?</p>'; document.body.append(m);
        window.closed_ = []; window.moves = [];
        for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click', 'focusin', 'touchstart'])
          document.addEventListener(t, (e) => { if (!m.contains(e.target)) window.closed_.push(t); });
        for (const t of ['pointermove', 'pointerover', 'pointerout', 'mousemove', 'mouseover', 'mouseout'])
          document.addEventListener(t, (e) => { if (e.target.localName === 'burbuja-ui') window.moves.push(t); }, true);""")
    heard = lambda: d.execute_script('return [window.closed_.splice(0), window.moves.splice(0)]')
    open_panel(d, 'mt')
    assert (h := heard()) == [[], []], f'the page hears of the icon: {h}'
    for sel in ('[data-testid=copy]', '[data-testid=out]', '[data-testid=engine]', '.menu [data-engine=google]'):
        base.click_middle(d, sel)
        time.sleep(0.15)
        assert (h := heard()) == [[], []], f'the page hears of the press on {sel}: {h}'
    p = base.bar_point(d)
    base.press_drag(d, p, (p[0] + 60, p[1] + 40))
    assert not (h := heard())[0], f'the page hears of a drag of the bubble: {h}'
    click_at(d, 900, 700)
    wait(d, lambda: q(d, '[data-testid=panel]') is None, 2, 'a click on the page does not close the bubble')
    assert 'click' in heard()[0], 'the page does not hear of a click of its own'


# --- requests that nobody waits for any more

class Canned(dict):
    """The recorded replies, a long translation of any other text, and the same sound for any words."""
    text = 'Uno, dos y tres. ' * 60

    def get(self, k, default=None):
        if k in self:
            return self[k]
        if 'translate-pa' in k:
            return {'status': 200, 'type': 'application/json', 'text': json.dumps({'translation': self.text, 'sourceLanguage': 'pl'})}
        if 'edge.microsoft.com' in k:
            return {'status': 200, 'type': 'application/json', 'text': json.dumps([{'detectedLanguage': {'language': 'pl', 'score': 1}, 'translations': [{'text': self.text, 'to': 'es'}]}])}
        if 'deepl' in k:
            return {'status': 200, 'type': 'application/json', 'text': json.dumps({'translations': [{'detected_source_language': 'PL', 'text': self.text}]})}
        if 'translate_tts' in k:
            return next(v for r, v in self.items() if 'translate_tts' in r)
        return default


@contextlib.contextmanager
def canned():
    db = MOCK.db
    MOCK.db, MOCK.made_up = Canned(db), 'Uno, dos y tres.'
    try:
        yield
    finally:
        MOCK.db = db
        MOCK.well()


def own_text(d, el_id, text):
    d.execute_script('document.getElementById(arguments[0]).textContent = arguments[1]', el_id, text)


def listen_ends(d):
    """Listen loads a long text in pieces: none is asked for after the bubble is closed, or after Stop. Listening again starts anew."""
    voice = lambda: sum('translate_tts' in x for x in MOCK.seen)
    with canned():
        for how in ('close', 'listen'):
            d.get(f'{PAGES}/more.html')
            own_text(d, 'late', f'Jeden, dwa, trzy: {how}.')
            ask(d, 'late')
            wait_result(d)
            MOCK.seen.clear()
            MOCK.late[:] = [0.3] * 20
            q(d, '[data-testid=listen]').click()
            wait(d, lambda: voice() == 2, 3, 'listen asks for nothing')
            q(d, f'[data-testid={how}]').click()
            n = voice()
            time.sleep(1.2)
            assert voice() <= n + 1, f'{how}: {n} pieces asked for by then, {voice()} a second later'
            MOCK.well()
            if how == 'listen':
                q(d, '[data-testid=listen]').click()
                wait(d, lambda: voice() > n + 3, 5, 'no second listen')


def listen_all(d):
    """All of a long translation is read, not only what fits in one answer of the background."""
    with canned():
        MOCK.db.text = 'Uno, dos y tres. ' * 400 + 'Este es el final.'
        d.get(f'{PAGES}/more.html')
        own_text(d, 'late', 'Czytaj wszystko do końca.')
        ask(d, 'late')
        wait_result(d)
        MOCK.full.clear()
        q(d, '[data-testid=listen]').click()
        voice = lambda: ''.join(x.split('&q=')[1].split('&')[0].strip() for x in list(MOCK.full) if 'translate_tts' in x)
        # the second part of three while the first one is still read
        wait(d, lambda: len(voice()) > 3500, 5, f'asked for {len(voice())} characters only')
        said = voice().replace(' ', '')
        assert MOCK.db.text.replace(' ', '').startswith(said), 'other text or another order'
        q(d, '[data-testid=listen]').click()
        time.sleep(0.3)
        assert len(voice()) < 6700, 'the last part asked for before its time'


def listen_then_change(d):
    """Another language or engine while the translation is read aloud: the voice ends, with its requests, and the new one can be read."""
    voice = lambda: sum('translate_tts' in x for x in list(MOCK.seen))
    with canned():
        MOCK.db.text = 'Uno, dos y tres. ' * 700
        for how in ('language', 'engine'):
            d.get(f'{PAGES}/more.html')
            own_text(d, 'late', f'Czytaj i zmień: {how}.')
            ask(d, 'late')
            wait_result(d)
            MOCK.seen.clear()
            MOCK.late[:] = [0.2] * 6
            q(d, '[data-testid=listen]').click()
            try:
                wait(d, lambda: voice() >= 3, 5, '')
            except TimeoutException:
                b = q(d, '[data-testid=listen]')
                raise AssertionError(f'{how}: listen asked for {voice()} pieces; button {b.get_attribute("class")!r} {b.get_attribute("title")!r}, asked: {MOCK.seen}') from None
            MOCK.late.clear()
            if how == 'language':
                Select(q(d, '[data-testid=to]')).select_by_value('pt')
            else:
                base.open_menu(d)
                q(d, '.menu [data-engine=bing]').click()
            time.sleep(0.2)
            n = voice()
            time.sleep(1.5)
            assert voice() == n, f'{how}: {voice() - n} pieces of the old translation asked for after the change'
            b = q(d, '[data-testid=listen]')
            assert b.is_enabled() and 'on' not in b.get_attribute('class').split(), f'{how}: the button still says {b.get_attribute("title")!r}'


TRIES = 10  # how often Zen itself sends a request whose connection is closed without an answer (measured 2026-12-26, 1.27.1b); Chrome once


def listen_connection_lost(d):
    """The connection of the voice is closed without an answer until the browser gives up: it is asked for once more, and Google's voice is read after all."""
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    MOCK.seen.clear()
    MOCK.drop['translate.google.com'] = TRIES
    try:
        q(d, '[data-testid=listen]').click()
        tts = wait(d, lambda: d.execute_script('return document.documentElement.dataset.burbujaTts'), msg='no answer to listen')
        assert not MOCK.drop['translate.google.com'], f'{MOCK.drop} left to close: nothing tested'
        assert re.fullmatch(r'chunks:([0-9]+)/\1', tts), f'the voice: {tts}, asked: {MOCK.seen}'
    finally:
        MOCK.well()


def listen_no_voice(d):
    """Neither Google's voice nor one of the browser, which has none in here: Listen ends and says so, every time."""
    d.get(f'{PAGES}/basic.html')
    open_panel(d, 'pl')
    MOCK.fail['translate.google.com'] = 503
    try:
        assert d.execute_script('return speechSynthesis.getVoices().length') == 0, 'this browser has a voice: nothing tested'
        for i in range(3):  # Zen gives an error the first time and nothing at all after that
            q(d, '[data-testid=listen]').click()
            wait(d, lambda: 'on' in (q(d, '[data-testid=listen]').get_attribute('class') or '').split() or q(d, '[data-testid=no-voice]'), msg=f'{i}: listen did not start')
            note = wait(d, lambda: q(d, '[data-testid=no-voice]'), 8, f'{i}: listen does not say that there is no voice')
            assert 'no voice' in note.text, note.text
            assert 'on' not in (q(d, '[data-testid=listen]').get_attribute('class') or '').split(), f'{i}: the button still says Stop'
    finally:
        MOCK.well()


def listen_wait_ended(d):
    """Whatever ends the wait for a voice of the browser leaves no message behind; pressed again, Listen waits anew. Not in Chrome:
    without a voice it gives an error at once."""
    on = lambda: 'on' in (q(d, '[data-testid=listen]').get_attribute('class') or '').split()
    try:
        with canned():
            MOCK.fail['translate.google.com'] = 503
            d.get(f'{PAGES}/basic.html')
            open_panel(d, 'pl')
            q(d, '[data-testid=listen]').click()
            wait(d, lambda: q(d, '[data-testid=no-voice]'), 8, 'no note at first')
            for how in ('press', 'language', 'engine', 'close', 'twice'):
                q(d, '[data-testid=listen]').click()
                time.sleep(0.7)
                assert on(), f'{how}: Listen does not wait'
                if how in ('press', 'twice'):
                    q(d, '[data-testid=listen]').click()
                if how == 'twice':
                    q(d, '[data-testid=listen]').click()
                if how == 'language':
                    Select(q(d, '[data-testid=to]')).select_by_value('pt')
                if how == 'engine':
                    base.open_menu(d)
                    q(d, '.menu [data-engine=bing]').click()
                if how == 'close':
                    base.close_bubble(d)
                    open_panel(d, 'pl')
                end, note = time.time() + 5.8, False
                while time.time() < end:
                    note = note or q(d, '[data-testid=no-voice]') is not None
                    time.sleep(0.05)
                assert note == (how == 'twice') and not on(), f'{how}: note {note}, still waiting {on()}'
    finally:
        MOCK.well()


def close_cancels(d):
    """Closing the bubble gives the request up that is under way."""
    with canned():
        for end in ('Esc', 'close'):
            d.get(f'{PAGES}/more.html')
            own_text(d, 'late', f'Zamknij: {end}.')
            MOCK.late[:] = [0.8]
            ask(d, 'late')
            wait(d, lambda: not MOCK.late, 2, 'no request')
            base.close_bubble(d) if end == 'Esc' else q(d, '[data-testid=close]').click()
            time.sleep(1)
            assert MOCK.gone, f'{end}: the add-on still waits for the answer'
            MOCK.well()


UNUSED = iter(('ca', 'da', 'fi', 'hu', 'ro', 'sk'))


def two_tests(d):
    """Two engines tested at the same time: each says how it went."""
    # a language of each run: the background has the answers of the cases before
    lang = next(UNUSED)
    with canned(), settings(d, targetLang=lang):
        base.goto_options(d)
        wait(d, lambda: value(d, '#target') == lang, 10, 'the language is not shown')
        MOCK.late[:] = [0.8]
        rows = d.find_elements(By.CSS_SELECTOR, '.engine')
        test = lambda r: r.find_element(By.XPATH, './/button[last()]').click()
        test(rows[0])
        wait(d, lambda: not MOCK.late, 10, 'no request')
        test(rows[2])
        got = wait(d, lambda: (x := [r.get_attribute('class') + ': ' + r.text for r in d.find_elements(By.CSS_SELECTOR, '.engine .result')]) and len(x) == 2 and x, 5, 'no two results')
        assert all(x.startswith('result ok') for x in got), got


# --- the list of excluded sites

def bad_sites(d):
    e = d.find_elements(By.ID, 'excl-bad')
    return e[0].text if e else ''


def excluded_formats(d):
    """However a site is written, it is excluded, the field shows what was understood, and a line that is no site is named."""
    base.goto_options(d)
    try:
        for typed, shown in ((f'{PAGES}/basic.html?a=1#b', '127.0.0.1'), ('127.0.0.1:8765', '127.0.0.1'), ('127.0.0.1/', '127.0.0.1'), ('*.example.com:80/*', 'example.com'),
                             ('https://München.example/a\nmünchen.example', 'xn--mnchen-3ya.example')):
            base.set_excluded(d, typed.replace('\n', Keys.ENTER))
            wait(d, lambda: value(d, '#excl') == shown, 2, f'{typed!r} is not shown as {shown!r}')
            assert not bad_sites(d), f'{typed!r}: {bad_sites(d)}'
        base.set_excluded(d, Keys.ENTER.join(('127.0.0.1:8765', 'two words', 'https//example.com', 'me@example.com')))
        time.sleep(0.3)
        assert value(d, '#excl') == '127.0.0.1\ntwo words\nhttps//example.com\nme@example.com', value(d, '#excl')
        assert 'https//example.com' in bad_sites(d), f'a slip is taken for a site: {bad_sites(d)}'
        assert 'two words' in bad_sites(d) and 'me@example.com' in bad_sites(d) and '127.0.0.1' not in bad_sites(d), bad_sites(d)
        d.save_screenshot(f'{base.OUT}/excluded-bad.png')
        d.get(f'{PAGES}/basic.html')
        select_paragraph(d, 'pl')
        no_icon(d, 'the icon on a site excluded with its port')
    finally:
        base.goto_options(d)
        base.set_storage(d, 'sync', {'settings': {}})
        time.sleep(0.2)


def excluded_list_of_before(d):
    """A list stored by an older version, which took only a bare host for a site and said nothing."""
    with settings(d, excludedHosts=[f'{PAGES}/basic.html', 'two words']):
        d.get(f'{PAGES}/basic.html')
        select_paragraph(d, 'pl')
        no_icon(d, 'the icon on a site that an older version has stored as an address')
        base.goto_options(d)
        assert value(d, '#excl') == '127.0.0.1\ntwo words' and 'two words' in bad_sites(d), (value(d, '#excl'), bad_sites(d))


# --- keyboard, focus, colours

def focus_at(d):
    return d.execute_script("""
        const inner = document.querySelector('burbuja-ui')?.shadowRoot?.activeElement;
        return inner ? inner.dataset.testid ?? inner.dataset.engine ?? inner.localName : document.activeElement?.id || document.activeElement?.localName;""")


def tab_to(d, where, most=15):
    way = []
    for _ in range(most):
        ActionChains(d).send_keys(Keys.TAB).perform()
        way.append(focus_at(d))
        if way[-1] == where:
            return
    raise AssertionError(f'Tab does not reach {where}: {way}')


def by_keyboard(d):
    """Icon and bubble with Tab, Enter and Space only. After an engine is chosen, the focus is on the engine button again, not nowhere."""
    d.get(f'{PAGES}/basic.html')
    select_paragraph(d, 'pl')
    icon_at(d)
    tab_to(d, 'icon', 4)
    ActionChains(d).send_keys(Keys.ENTER).perform()
    wait_result(d)
    tab_to(d, 'engine')
    ActionChains(d).send_keys(' ').perform()
    wait(d, lambda: q(d, '.menu'), 2, 'Space does not open the menu')
    tab_to(d, 'bing', 5)
    ActionChains(d).send_keys(Keys.ENTER).perform()
    wait(d, lambda: (e := q(d, '[data-testid=engine]')) and e.text.startswith('Bing'), msg='Enter in the menu chooses nothing')
    assert focus_at(d) == 'engine', f'focus on {focus_at(d)} after the choice'
    ActionChains(d).send_keys(Keys.ENTER).perform()
    wait(d, lambda: q(d, '.menu'), 2, 'the button with the focus takes no key')


def host_taken_out(d):
    """The page takes our host out, or hides it, after the shortcut: the next Tab is the page's own, none is lost."""
    with base.options_and_page(d, 'basic.html'):
        for how in ('ours.remove()', "const x = document.createElement('div'); x.hidden = true; document.body.append(x); x.append(ours)"):
            d.get(f'{PAGES}/basic.html')
            d.execute_script("const b = document.createElement('button'); b.id = 'next'; document.getElementById('field').after(b); document.getElementById('field').value = 'Dzień dobry, jak się masz dzisiaj?'; document.getElementById('field').focus(); document.getElementById('field').select()")
            shortcut(d)
            wait_result(d)
            d.execute_script(f"const ours = document.querySelector('burbuja-ui'); {how}")
            time.sleep(0.2)
            ActionChains(d).send_keys(Keys.TAB).perform()
            assert (at := d.execute_script('return document.activeElement.id')) == 'next', f'{how}: Tab goes to {at!r}'


def shortcut_then_tab(d):
    """The shortcut leaves the caret and the text selected in a field alone (not the question before the consent: consent_in_dialog). The next Tab goes into the bubble, past every link of the page,
    a key counts there, and Esc gives the focus back. After any other key, or a press, Tab is the page's own, as with a bubble opened with the mouse."""
    def start():
        d.execute_script("const f = document.getElementById('field'); f.value = 'Dzień dobry, jak się masz dzisiaj?'; f.focus(); f.select()")
        shortcut(d)
        wait_result(d)
        assert caret() == ['field', 0, 34], f'the bubble took the caret: {caret()}'
    caret = lambda: d.execute_script('const a = document.activeElement; return [a.id, a.selectionStart, a.selectionEnd]')
    keys = lambda *ks: ActionChains(d).send_keys(*ks).perform()
    def counted():
        # our listener first: the script comes at document_idle, and a page that listens before that hears of the Tab too
        wait(d, lambda: d.execute_script("return document.documentElement.dataset.burbuja === 'loaded'"), 3, 'no content script')
        d.execute_script("window.tabs = 0; addEventListener('keydown', (e) => { if (e.key === 'Tab') window.tabs++; }, true)")
    with base.options_and_page(d, 'basic.html'):
        counted()
        d.execute_script("""for (let i = 0; i < 30; i++) { const a = document.createElement('a'); a.href = '#'; a.textContent = `link ${i} `; document.body.append(a); }""")
        start()
        keys(Keys.TAB)
        assert focus_at(d) == 'from', f'Tab after the shortcut goes to {focus_at(d)}'
        assert (n := d.execute_script('return window.tabs')) == 0, f'the page acts on that Tab too: {n}'
        keys(Keys.TAB, Keys.ENTER)
        wait(d, lambda: base.target_of(d) == 'pl', 3, 'Enter on the swap button does nothing')
        base.close_bubble(d)
        assert caret() == ['field', 0, 34], f'the focus is not back: {caret()}'
        start()
        keys(Keys.ARROW_RIGHT, Keys.TAB)
        assert focus_at(d) not in ('from', 'swap'), 'Tab goes into the bubble though the user went on typing'
        base.close_bubble(d)
        start()
        d.execute_script("const f = document.getElementById('field'); for (const t of ['keydown', 'keyup']) f.dispatchEvent(new KeyboardEvent(t, { key: 'Tab', bubbles: true, composed: true }))")
        assert focus_at(d) == 'field', f'a Tab made by the page goes to {focus_at(d)}'
        d.execute_script('window.tabs = 0')
        click_at(d, *base.bar_point(d))
        assert q(d, '[data-testid=panel]') and focus_at(d) == 'field', 'the press on the bar moved something: nothing tested'
        keys(Keys.TAB)
        assert (n := d.execute_script('return window.tabs')) == 1, f'Tab goes into the bubble though the user pressed the mouse meanwhile: {n}, focus on {focus_at(d)}'
        base.close_bubble(d)
        d.get(f'{PAGES}/basic.html')
        counted()
        open_panel(d, 'pl')
        keys(Keys.TAB)
        assert (n := d.execute_script('return window.tabs')) == 1, f'a bubble opened with the mouse takes Tab: {n}, focus on {focus_at(d)}'


def engine_menu_keys(d):
    """The engine menu with arrow keys, Home and End. Esc closes the menu, the next one the bubble, a held one only the menu."""
    def go(*steps):
        for key, want in steps:
            ActionChains(d).send_keys(key).perform()
            wait(d, lambda: focus_at(d) == want, 1, f'{key!r} goes to {focus_at(d)}, expected {want}')
    menu = lambda: q(d, '.menu')
    with base.options_and_page(d, 'basic.html'):
        select_paragraph(d, 'pl')
        shortcut(d)
        wait_result(d)
        tab_to(d, 'engine')
        go((Keys.ARROW_DOWN, 'google'), (Keys.ARROW_DOWN, 'google-gtx'), (Keys.END, 'deepl'), (Keys.ARROW_DOWN, 'google'), (Keys.ARROW_UP, 'deepl'), (Keys.HOME, 'google'), (Keys.ESCAPE, 'engine'))
        wait(d, lambda: menu() is None, 1, 'Esc does not close the menu')
        assert q(d, '[data-testid=panel]'), 'Esc closed the bubble together with its menu'
        go((Keys.ARROW_UP, 'deepl'))
        for _ in range(3):
            ActionChains(d).key_down(Keys.ESCAPE).perform()
            time.sleep(0.05)
        ActionChains(d).key_up(Keys.ESCAPE).perform()
        assert menu() is None and q(d, '[data-testid=panel]'), 'a held Esc closes the bubble too'
        go((Keys.ARROW_DOWN, 'google'), (Keys.ARROW_UP, 'deepl'), (Keys.ARROW_UP, 'bing'))
        ActionChains(d).send_keys(Keys.ENTER).perform()
        wait(d, lambda: (e := q(d, '[data-testid=engine]')) and e.text.startswith('Bing'), msg='Enter in the menu chooses nothing')
        base.open_menu(d)  # with the mouse
        ActionChains(d).send_keys(Keys.ESCAPE).perform()
        wait(d, lambda: menu() is None, 1, 'Esc does not close a menu opened with the mouse')
        assert q(d, '[data-testid=panel]'), 'Esc closed the bubble together with its menu'
        base.close_bubble(d)


def tab_from_a_frame(d):
    """Tab goes down in a frame, or in the browser's own window, and comes up on the first control of ours that it reaches: that one takes
    the next key."""
    d.get(f'{PAGES}/basic.html')
    select_paragraph(d, 'pl')
    icon_at(d)
    d.execute_script("""const f = document.createElement('iframe'); f.id = 'f'; f.style.cssText = 'position:fixed;right:0;bottom:0'; f.srcdoc = '<input id=i>'; document.body.append(f);
        f.onload = () => { f.contentWindow.focus(); f.contentDocument.getElementById('i').focus(); };""")
    wait(d, lambda: d.execute_script("return document.activeElement.id === 'f' && document.getElementById('f').contentDocument.activeElement.id === 'i'"), 3, 'no focus in the frame')
    time.sleep(0.2)
    ActionChains(d).send_keys(Keys.TAB).perform()
    assert focus_at(d) == 'icon', f'Tab goes to {focus_at(d)}'
    ActionChains(d).send_keys(Keys.ENTER).perform()
    wait_result(d)


def engine_menu_above(d):
    """An entry of the engine menu that is higher than the bubble takes a click: meant() knows where the menu is, not only the bubble."""
    d.get(f'{PAGES}/basic.html')
    d.execute_script("document.getElementById('pl').style.marginTop = '300px'")
    open_panel(d, 'pl')
    base.open_menu(d)
    q(d, '.menu [data-engine=bing]').click()
    wait(d, lambda: (e := q(d, '[data-testid=engine]')) and e.text.startswith('Bing'), msg='no switch to Bing')
    time.sleep(0.3)
    base.open_menu(d)
    e, b = rect(d, q(d, '.menu [data-engine=google]')), box(d)
    y = e[1] + 8
    assert y < b[1] - 2, f'the entry {e} is not above the bubble {b}: nothing tested'
    click_at(d, (e[0] + e[2]) / 2, y)
    wait(d, lambda: (e := q(d, '[data-testid=engine]')) and e.text.startswith('Google'), 3, 'the entry above the bubble takes no click')


def scrolled_with_transform(d):
    """<html> with a transform, `contain` or a perspective takes our host along when the page scrolls: the bubble goes back to its place by
    itself, and the first click counts."""
    for css in ('transform: translate(0, 0)', 'contain: layout', 'perspective: 800px'):
        d.get(f'{PAGES}/basic.html')
        d.execute_script('document.documentElement.style.cssText = arguments[0]', css)
        base.open_settled(d, 'pl')
        at = box(d)
        d.execute_script('scrollBy(0, 200)')
        wait(d, lambda: near(box(d), at), 1, f'{css}: scrolled from {at} to {box(d)}')
        assert d.execute_script('return scrollY') == 200, 'not scrolled'
        base.click_middle(d, '[data-testid=copy]')
        wait(d, lambda: q(d, '.toast'), 1, f'{css}: the first click after a scroll does nothing')


def focus_kept_without_scroll(d):
    """Our host moves while the focus is in the bubble: the focus comes back, and the page stays where the user has scrolled it. In a
    page with a transform on <html> the bubble scrolls away with the text, and a focus of the ordinary kind scrolls back to it."""
    with canned(), base.command_page(d, 'basic.html') as send:
        d.execute_script("document.documentElement.style.transform = 'translate(0, 0)'")
        open_panel(d, 'pl')
        time.sleep(0.2)
        base.click_middle(d, '[data-testid=copy]')
        assert focus_at(d) == 'copy', f'focus on {focus_at(d)}'
        # the page keeps its scroll events to itself, else the bubble comes along (scrolled_with_transform)
        d.execute_script("addEventListener('scroll', (e) => e.stopImmediatePropagation(), true); document.documentElement.append(document.createElement('div')); scrollTo(0, 900); getSelection().selectAllChildren(document.getElementById('bottom'))")
        time.sleep(0.2)
        at = d.execute_script('return scrollY')
        assert at > 500, f'not scrolled: {at}'
        send()
        wait(d, lambda: base.hosts(d) == ['last in html'], 3, 'our host did not move')
        time.sleep(0.2)
        assert d.execute_script('return scrollY') == at, f'the page jumped from {at} to {d.execute_script("return scrollY")}'


def pixels(d, x, y0, y1):
    """The colours of a column of the window on screen (window px at a scale of 1). No image library in the container."""
    data = d.get_screenshot_as_png()
    w, h, depth, kind = struct.unpack('>IIBB', data[16:26])
    assert depth == 8 and kind in (2, 6), (depth, kind)
    n, at, idat = 4 if kind == 6 else 3, 8, b''
    while at < len(data):
        size = struct.unpack('>I', data[at:at + 4])[0]
        if data[at + 4:at + 8] == b'IDAT':
            idat += data[at + 8:at + 8 + size]
        at += size + 12
    raw, out, prev = zlib.decompress(idat), [], bytes(w * n)
    for y in range(int(y1)):
        f, line = raw[y * (w * n + 1)], bytearray(raw[y * (w * n + 1) + 1:(y + 1) * (w * n + 1)])
        if f:
            for i in range(w * n):
                a, b, c = line[i - n] if i >= n else 0, prev[i], prev[i - n] if i >= n else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if f == 1 else b if f == 2 else (a + b) // 2 if f == 3 else a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        if y >= y0:
            out.append(tuple(line[int(x) * n:int(x) * n + 3]))
    return out


def color_schemes(d):
    """The browser's own parts of the bubble, scrollbar and lists, have the colours of the theme, on screen: Zen paints the scrollbar
    white in the dark one also when the computed color-scheme is right."""
    for theme in ('dark', 'light'):
        with settings(d, theme=theme):
            d.get(f'{PAGES}/basic.html')
            out = open_panel(d, 'pl')
            d.execute_script("arguments[0].textContent = 'Uno, dos y tres. '.repeat(100)", out)
            time.sleep(0.3)
            d.save_screenshot(f'{base.OUT}/scheme-{theme}.png')
            got = [d.execute_script('return getComputedStyle(arguments[0]).colorScheme', q(d, x)) for x in ('.body', '[data-testid=from]', '[data-testid=to]')]
            assert got == [theme] * 3, f'{theme}: {got}'
            r = rect(d, q(d, '.body'))
            bar = pixels(d, r[2] - 6, r[1] + 3, r[3] - 3)
            dark = sum(sum(c) < 300 for c in bar) / len(bar)
            assert len(set(bar)) > 1, f'{theme}: the scrollbar has one colour only, {bar[0]}'
            assert dark > .5 if theme == 'dark' else dark < .5, f'{theme}: {dark:.0%} of the scrollbar is dark'


# --- Zen only: Brave has them in tests/e2e_chrome/cases.py, shortcut_key and copy_on_http

def shortcut_key_zen(d):
    """The real key combination, handled by the browser itself. With the focus in its window, not in the page: keys that
    WebDriver sends to a page never come back from it to the shortcuts (measured in Zen 1.22)."""
    with base.options_and_page(d, 'basic.html'):
        select_paragraph(d, 'pl')
        with d.context(d.CONTEXT_CHROME):
            d.execute_script('Services.focus.clearFocus(window)')
            ActionChains(d).key_down(Keys.ALT).key_down(Keys.SHIFT).send_keys('t').key_up(Keys.SHIFT).key_up(Keys.ALT).perform()
        assert 'cómo' in wait_result(d, 3).text.lower()


MARKDOWN = '/tmp/burbuja/notes.md'


def markdown():
    """A text file of its own on the disk, and the type a desktop gives it."""
    os.makedirs(os.path.dirname(MARKDOWN), exist_ok=True)
    with open(MARKDOWN, 'w', encoding='utf-8') as f:
        f.write('Dzień dobry, jak się masz dzisiaj?\n')
    with open('/etc/mime.types', 'a', encoding='utf-8') as f:
        f.write('text/markdown md\n')
    return f'file://{MARKDOWN}'


def select_file(d):
    """The text of a file that the browser shows by itself. Is our icon there?"""
    x, y, *_ = rect(d, d.find_element(By.TAG_NAME, 'pre'))
    base.triple(d, x + 60, y + 8)
    wait(d, lambda: d.execute_script('return getSelection().toString().trim()') == 'Dzień dobry, jak się masz dzisiaj?', msg='the file is not selected')
    time.sleep(0.6)
    return q(d, '[data-testid=icon]')


@contextlib.contextmanager
def own_zen(lang='en-US'):
    """A browser of its own: the switch for files stays as the case leaves it."""
    from tests.e2e.run import driver, xpi
    b = driver({'intl.locale.requested': lang})
    try:
        b.install_addon(xpi(), temporary=True)
        yield b
    finally:
        b.quit()


def files_switch(d):
    """Files on the disk: the row in the options has the browser's own words for the switch, in each language; the switch pressed in
    about:addons shows in the row when the user is back."""
    for lang in ('en-US', 'es-ES', 'pl'):
        with own_zen(lang) as b:
            base.goto_options(b)
            row = wait(b, lambda: b.find_element(By.ID, 'files'), 3, 'no row about files')
            state, off = (lambda: b.find_element(By.CSS_SELECTOR, '#files [role=status]').text), {'en-US': 'Off', 'es-ES': 'Desactivado', 'pl': 'Wyłączone'}[lang]
            assert state() == off, f'{lang}: {state()}'
            steps = row.find_element(By.CSS_SELECTOR, '.help').text
            row.find_element(By.TAG_NAME, 'button').click()
            wait(b, lambda: row.find_element(By.TAG_NAME, 'button').text in ('Copied', 'Copiado', 'Skopiowano'), 3, f'{lang}: not copied')
            key = opt(b, '#deepl')
            key.send_keys(Keys.CONTROL, 'v')
            assert value(b, '#deepl') == 'about:addons', f'{lang}: the clipboard has {value(b, "#deepl")!r}'
            b.execute_script("document.getElementById('files').scrollIntoView({ block: 'end' })")
            b.save_screenshot(f'{base.OUT}/files-{lang[:2]}.png')
            ours = b.current_window_handle
            with b.context(b.CONTEXT_CHROME):
                b.execute_script("BrowserAddonUI.openAddonsMgr('addons://detail/' + encodeURIComponent('burbuja@akunito.com'))")
                names = wait(b, lambda: b.execute_script("""
                    const doc = gBrowser.selectedBrowser.contentDocument, tab = doc?.querySelector('button[name=permissions]');
                    if (!tab) return null;
                    tab.click();
                    const box = doc.querySelector('.addon-permissions-optional:not([hidden])'), all = [...box?.querySelectorAll('moz-toggle') ?? []];
                    return all.length ? [tab.textContent.trim(), box.querySelector('h3, h4, .permission-header, [data-l10n-id=addon-permissions-optional-label]').textContent.trim().replace(/:$/, ''), all[0].getAttribute('label'), all[0].getAttribute('permission-type')].map((x) => x.replaceAll('\\u00a0', ' ')) : null;"""), 10, 'no switch in about:addons')
                assert names.pop() == 'file_scheme_access', f'{lang}: the first switch is another one: {names}'
                b.execute_script("const x = gBrowser.selectedBrowser.contentDocument.querySelector('moz-toggle[permission-type=file_scheme_access]'); (x.buttonEl ?? x.shadowRoot.querySelector('button')).click()")
                wait(b, lambda: b.execute_script("return WebExtensionPolicy.getByID('burbuja@akunito.com').fileSchemeAllowed"), 3, 'the switch does nothing')
            assert all(n in steps for n in names), f'{lang}: {names} not all in {steps!r}'
            for h in b.window_handles:
                if h != ours:
                    b.switch_to.window(h)
            b.switch_to.window(ours)
            wait(b, lambda: state() not in ('', off), 3, f'{lang}: the row does not follow the switch')
            assert not b.find_elements(By.CSS_SELECTOR, '#files button'), 'a button with nothing left to do'
            print(f'   {lang}: {names}, then {state()!r}; {b.execute_script("return navigator.userAgent")}')


def files_markdown(d):
    """A .md on the disk: nothing without the switch, and with it a reload is enough."""
    url = markdown()
    with own_zen() as b:
        b.get(url)
        assert b.execute_script('return document.contentType') == 'text/markdown'
        assert not select_file(b), 'an icon without the switch: nothing tested'
        with b.context(b.CONTEXT_CHROME):
            b.execute_async_script("""const done = arguments[0], id = 'burbuja@akunito.com', { ExtensionPermissions } = ChromeUtils.importESModule('resource://gre/modules/ExtensionPermissions.sys.mjs');
                ExtensionPermissions.add(id, { permissions: ['internal:fileSchemeAllowed'], origins: [] }, WebExtensionPolicy.getByID(id).extension).then(done, done)""")
        assert not select_file(b), 'an icon in a page of before: the texts say that it needs a reload'
        b.refresh()
        wait(b, lambda: b.execute_script('return document.documentElement.dataset.burbuja') == 'loaded', 5, 'no content script after the reload')
        wait(b, lambda: select_file(b), 5, 'no icon after the reload').click()
        assert 'cómo' in wait_result(b).text.lower()


def copied_text(d):
    """What the clipboard holds after the button, pasted with the keyboard."""
    d.get(f'{PAGES}/basic.html')
    text = open_panel(d, 'pl').text
    q(d, '[data-testid=copy]').click()
    wait(d, lambda: q(d, '.toast'), msg='copy did not confirm')
    f = d.find_element(By.ID, 'field')
    f.clear()
    f.send_keys(Keys.CONTROL, 'v')
    assert value(d, '#field') == text, f'clipboard has {value(d, "#field")!r}, the bubble {text!r}'


