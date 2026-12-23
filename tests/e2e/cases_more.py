"""More cases for both browsers, on the helpers of cases.py. What a browser does its own way is a function at the top, and
tests/e2e_chrome/cases.py setup() replaces it."""
import contextlib
import json
import struct
import time
import zlib
import tests.e2e.cases as base
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select
from tests.e2e.cases import PAGES, box, free_area, near, open_panel, opt, q, rect, select_paragraph, value, wait, wait_result

MOCK = None  # the engines' stand-in; the runner sets it, None with live engines

# Selected or translated by some case. None of it may ever be in a console or on disk.
TEXTS = ('Dzień dobry', 'jak się masz', 'Buenos días', 'Dobranoc', 'Dziękuję', 'Pociąg', 'Mañana vamos', 'Good morning everyone')

FIREFOX_ONLY = ['shortcut_key_zen', 'copied_text']
ALL = ['nothing_on_disk', 'excluded_everywhere', 'frames', 'not_html', 'settings_obeyed', 'target_in_bubble', 'second_language', 'already_in_target', 'late_answer', 'retry_then_second_google',
       'google_hangs_icon_goes', 'switched_off_not_asked', 'icon_follows', 'made_up_events', 'gear', 'theme_system', 'bubble_at_the_edges',
       'number_held', 'number_left_at_once', 'clicks_left_at_once', 'save_refused', 'key_saved_while_refused', 'save_too_long',
       'one_frame', 'excluded_formats', 'excluded_list_of_before', 'div_modal', 'listen_ends', 'close_cancels', 'two_tests', 'by_keyboard', 'focus_kept_without_scroll', 'color_schemes', *FIREFOX_ONLY]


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
        return [...(has(document) ? ['page'] : []), ...['plain', 'blank', 'srcdoc'].filter((i) => has(document.getElementById(i).contentDocument)), ...(has(window.inRoot?.contentDocument) ? ['root'] : [])];""")


def one_frame(d):
    """The shortcut with something selected in several frames: only the frame the user is in translates. An old selection in
    another one, of a mail for example, is never sent."""
    def tool(d, selects=False):
        """A button of the page: a press on it leaves the focus in the frame. selects: and it selects a text of the page."""
        d.execute_script("""const b = document.createElement('button'); b.textContent = 'Bold'; b.style.cssText = 'position:absolute;left:600px;top:600px;width:80px;height:30px';
            b.onmousedown = (e) => e.preventDefault(); if (arguments[0]) b.onclick = () => getSelection().selectAllChildren(document.getElementById('pl')); document.body.append(b);""", selects)
        click_at(d, 640, 615)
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

    def get(self, k, default=None):
        if k in self:
            return self[k]
        if 'translate-pa' in k:
            return {'status': 200, 'type': 'application/json', 'text': json.dumps({'translation': 'Uno, dos y tres. ' * 60, 'sourceLanguage': 'pl'})}
        if 'translate_tts' in k:
            return next(v for r, v in self.items() if 'translate_tts' in r)
        return default


@contextlib.contextmanager
def canned():
    db = MOCK.db
    MOCK.db = Canned(db)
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


def two_tests(d):
    """Two engines tested at the same time: each says how it went."""
    with canned():
        base.goto_options(d)
        MOCK.late[:] = [0.8]
        rows = d.find_elements(By.CSS_SELECTOR, '.engine')
        test = lambda r: r.find_element(By.XPATH, './/button[last()]').click()
        test(rows[0])
        wait(d, lambda: not MOCK.late, 2, 'no request')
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
        base.set_excluded(d, Keys.ENTER.join(('127.0.0.1:8765', 'two words', 'me@example.com')))
        time.sleep(0.3)
        assert value(d, '#excl') == '127.0.0.1\ntwo words\nme@example.com', value(d, '#excl')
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


def focus_kept_without_scroll(d):
    """Our host moves while the focus is in the bubble: the focus comes back, and the page stays where the user has scrolled it. In a
    page with a transform on <html> the bubble scrolls away with the text, and a focus of the ordinary kind scrolls back to it."""
    with canned(), base.command_page(d, 'basic.html') as send:
        d.execute_script("document.documentElement.style.transform = 'translate(0, 0)'")
        open_panel(d, 'pl')
        time.sleep(0.2)
        base.click_middle(d, '[data-testid=copy]')
        assert focus_at(d) == 'copy', f'focus on {focus_at(d)}'
        d.execute_script("document.documentElement.append(document.createElement('div')); scrollTo(0, 900); getSelection().selectAllChildren(document.getElementById('bottom'))")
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


