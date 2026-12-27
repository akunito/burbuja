/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { render } from 'preact';
import { browser } from 'wxt/browser';
import { createShadowRootUi, type ShadowRootContentScriptUi } from 'wxt/utils/content-script-ui/shadow-root';
import { playChunks, primeAudio, speakFallback, stopAudio, wasHeard } from '../../src/audio';
import { MAX_TTS_CHARS, fromBase64 } from '../../src/tts';
import { charCost, chunk } from '../../src/engines/chunk';
import type { EngineId } from '../../src/engines/types';
import { uiLocale } from '../../src/i18n';
import { LANGS, defaultTarget, langName } from '../../src/langs';
import type { CommandMsg, CommandReply, ToBackground, ToContent, TranslateReply, TtsReply } from '../../src/messages';
import { OPEN, focusInFrame, focused, focusedModal, frame, hostExcluded, inBoxes, layerOf, nest, pageHost, pickSelection, type Picked } from '../../src/selection';
import { type Settings, enabledEngines, liveSettings } from '../../src/settings';
import { type Actions, App, type PanelState, type ViewState } from './App';
import css from './bubble.css?inline';
import askCss from './ask.css?inline';

const ICON_SIZE = 28;
const ICON_TTL_MS = 4000;
// Selenium cannot see into a closed root; e2e builds (WXT_E2E=1) open it.
const SHADOW_MODE = import.meta.env.WXT_E2E === '1' ? 'open' : 'closed';
// Another name in each page: one that defines our element before it exists gets our closed root from attachInternals(), and with it
// the translation and our buttons. Once the element exists the name is of no use (measured in Zen and Brave).
const hostName = () => (import.meta.env.WXT_E2E === '1' ? 'burbuja-ui' : `burbuja-ui-${crypto.getRandomValues(new Uint32Array(2)).join('-')}`);

// What the page may take for a click or a focus outside of its dialog: many close it, or take the focus back, then. `wheel`: others stop
// it everywhere but in the dialog. `input` of our selects: a form around the dialog. (`change` never leaves a shadow root.)
// Always, not only while we are in a dialog of the browser: many dialogs are a <div> that closes with a press outside of it.
const ISOLATED = ['pointerdown', 'pointerup', 'mousedown', 'mouseup', 'touchstart', 'touchend', 'click', 'dblclick', 'auxclick', 'contextmenu', 'focusin', 'focusout', 'input', 'wheel'];

// Firefox tells the page which node of ours the pointer is over, closed root or not: event.originalTarget, explicitOriginalTarget and
// rangeParent (measured in Zen; Brave has none of them). Pages get these events of our host only if they listened on the window before us.
const HOVER = ['pointermove', 'pointerover', 'pointerout', 'mousemove', 'mouseover', 'mouseout'] as const;
/** Shows that the user is where this key goes. Not a key of a shortcut: that one goes to wherever the page has put the focus. */
const isUse = (e: KeyboardEvent) => (e.ctrlKey || e.metaKey ? !e.altKey && e.key.toLowerCase() === 'a' : !e.altKey && !/^(?:Shift|Control|Alt|AltGraph|Meta|F\d+)$/.test(e.key));
/** <html> scaled more than this by the page: an icon as large as the window would take any click. */
const MAX_SCALE = 3;

const mark = (k: string, v: string) => { if (import.meta.env.WXT_E2E === '1') document.documentElement.dataset[k] = v; };
// async: without a background (updated add-on) sendMessage throws instead of rejecting
const send = async <R,>(m: ToBackground): Promise<R> => (await browser.runtime.sendMessage(m)) as R;

export default defineContentScript({
  matches: ['<all_urls>'],
  allFrames: true,
  matchAboutBlank: true,
  runAt: 'document_idle',
  cssInjectionMode: 'manual',
  main(ctx) {
    // An SVG or XML document of its own: attachShadow() throws on every element that we could make there.
    if (!(document.documentElement instanceof HTMLElement)) return;
    if (import.meta.env.WXT_E2E === '1') document.documentElement.dataset.burbuja = 'loaded';
    // document.open() takes every listener off the window, the document and all nodes in it, ours too, and <html> with our host. That is
    // how some pages write their frames, after our script has run there.
    const wired: (() => void)[] = [];
    const on = ((...a: Parameters<typeof ctx.addEventListener>) => {
      const add = () => ctx.addEventListener(...a);
      wired.push(add);
      add();
    }) as typeof ctx.addEventListener;
    // An open bubble follows theme, dictionary and engine menu; its text and languages stay as they are, nothing is sent again.
    // The menu must follow: it asks for an engine by name, which the background answers also with one that is switched off.
    const iconAllowed = (s: Settings) => s.trigger === 'icon' && !hostExcluded(pageHost(), s.excludedHosts);
    const changed = (s: Settings) => {
      if (view.panel) view.panel.enginesEnabled = enabledEngines(s);
      if (view.icon && !iconAllowed(s)) hideIcon();
      else if (ui) paint();
    };
    const settings = liveSettings(changed);
    // A page in the back/forward cache gets no storage events (measured in Zen).
    on(window, 'pageshow', (e: PageTransitionEvent) => {
      if (!e.persisted) return;
      settings.forget();
      if (view.panel || view.icon) settings.load().then(changed, () => {});
    });

    let ui: ShadowRootContentScriptUi<HTMLElement> | undefined;
    let uiP: Promise<void> | undefined;
    let pending: Picked | undefined;
    let iconTimer = 0;
    let reqId = 0;
    // The page's open dialog, popover or fullscreen element that our host is inside of, while icon or bubble are there.
    let layer: Element | undefined;
    /** The text of the page that icon or bubble are for, while they are in a layer. */
    let spot: Node | undefined;
    /** Elements that the page wrote again with our host in them; when that was last, and how often without a second in between. */
    const lost = new WeakSet<Node>();
    let lostAt = 0, losses = 0;
    let parent: Node | undefined;
    /** Our element with the focus, and how far the text of the bubble is scrolled: both are gone as soon as our host is out of the page. */
    let held: HTMLElement | undefined;
    let scrolled = 0;
    // The next two frames may bring a scroll event of our own making.
    let settling = false;
    /** Firefox: the Tab key is down or our part is pressed, so a focus that comes now comes from the user. */
    let way = false;
    /** The focus has just come into this document: from another frame or from the browser's own window, where nobody told us of the Tab key. */
    let came = false;
    /** The control that the user has put the focus on. A page that holds our nodes can focus one and wait for an Enter meant for itself. */
    let chosen: EventTarget | undefined;
    /** The bubble was opened with the shortcut and nothing else was typed or pressed since: Tab goes into it. */
    let tabGoesIn = false;
    /** What had the focus before that, to give it back. */
    let before: Element | null | undefined;
    let listenId = 0;
    let copying = false;
    let langsCache: { loc: string; list: ViewState['langs'] } | undefined;

    const view: ViewState = {
      at: [], theme: 'dark', speaking: false, showDict: true, langs: [],
      langName: (c) => langName(c, uiLocale()),
    };

    const resolveTheme = (s: Settings): 'dark' | 'light' =>
      s.theme === 'system' ? (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark') : s.theme;

    const langs = () => {
      const loc = uiLocale();
      if (langsCache?.loc !== loc) {
        const list = LANGS.map((code) => ({ code, name: langName(code, loc) }));
        list.sort((x, y) => x.name.localeCompare(y.name, loc));
        langsCache = { loc, list };
      }
      return langsCache.list;
    };

    const ensureUi = () => (uiP ??= (async () => {
      ui = await createShadowRootUi(ctx, {
        name: hostName(),
        position: 'inline',
        anchor: document.documentElement,
        append: 'last',
        mode: SHADOW_MODE,
        css: import.meta.env.BROWSER === 'firefox' ? css : css + askCss,
        isolateEvents: true,
        onMount(container, shadow, host) {
          // The user begins to select in the bubble itself. The page's selection goes first, as with any press on text: where it runs over
          // our host, Chromium takes a press on our words for one on selected text and starts no new selection.
          shadow.addEventListener('pointerdown', (e) => {
            const at = e.target as Element;
            if (container.classList.contains('own') || !at.closest('.body') || at.closest('button')) return;
            document.getSelection()?.removeAllRanges();
            container.classList.add('own');
          });
          for (const t of ISOLATED) {
            // Our close button takes the host out of the layer in the middle of its own click, which still goes on to the dialog: only
            // what began in here is stopped. One for each type: our Copy button makes a focusin in the middle of its click.
            let began: Event | undefined;
            shadow.addEventListener(t, (e) => { began = e; }, { capture: true, passive: true });
            shadow.addEventListener(t, (e) => { if (e === began) e.stopPropagation(); began = undefined; }, { passive: true });
          }
          // A label, a summary or a link around the page's dialog acts on our clicks also when it does not hear of them.
          for (const t of ['click', 'auxclick']) shadow.addEventListener(t, (e) => { if (layer) e.preventDefault(); }, { capture: true });
          // Not displayed any more: the layer (or one around it) was closed or removed, or only our host was. One observer for all of
          // these, as there is no event for the last two. It comes before the paint: a host put back here was never gone on screen.
          new ResizeObserver(() => { if (layer && !copying && !host.getClientRects().length && !putBack()) actions.close(); }).observe(host);
          shadow.addEventListener('focusin', (e) => {
            held = e.target as HTMLElement;
            if (way) chosen = held;
            else if (chosen !== held) chosen = undefined;
          });
          // A letter or an arrow key chooses in a select, and no click follows that meant() could refuse.
          if (import.meta.env.BROWSER === 'firefox') shadow.addEventListener('keydown', (e) => {
            const k = e as KeyboardEvent;
            if ((k.target as Element).localName === 'select' && k.target !== chosen && k.key !== 'Tab' && !k.ctrlKey && !k.altKey && !k.metaKey) k.preventDefault();
          }, { capture: true });
          // Chromium still tells of the focus that a removed element takes with it, before the removal: seen from the next microtask.
          shadow.addEventListener('focusout', () => queueMicrotask(() => {
            if (!host.isConnected) return;
            held = shadow.activeElement as HTMLElement | null ?? undefined;
            if (chosen !== held && document.hasFocus()) chosen = undefined;  // not when the window loses it and gives it back later
          }));
          shadow.addEventListener('scroll', (e) => { if ((e.target as Element).className === 'body') scrolled = (e.target as Element).scrollTop; }, { capture: true, passive: true });
          container.addEventListener('keydown', (e) => { if (e.isTrusted && e.key === 'Escape') { e.stopPropagation(); esc(e); } });
          return container;
        },
        onRemove(container) {
          if (container) render(null, container);
        },
      });
      ui.mount();
    })());

    // The page closed the layer and opened it again at once: it is above our host then, and nothing was ever hidden for the observer.
    // Not the events of the same names that components of the page send.
    const reopened = (e: Event) => { if (e.isTrusted && e.target === layer && (e.type === 'close' || (e as ToggleEvent).oldState === 'open')) actions.close(); };
    const setLayer = (to?: Element) => {
      if (layer === to) return;
      for (const t of ['close', 'toggle']) { layer?.removeEventListener(t, reopened); to?.addEventListener(t, reopened); }
      layer = to;
    };

    /**
     * Puts the host where a click reaches it, for a selection at `n`. While the page has a modal dialog, a popover or a fullscreen
     * element open, that is only inside of it and as a popover (measured in Zen and Brave; as a popover from outside we stay inert
     * under a dialog). Otherwise last in <html>: of two elements with the highest z-index the later one is on top.
     * Only when icon or bubble appear: a move restarts their animation and ends a drag.
     */
    const seat = (n?: Node, to = n && (layerOf(n) ?? focusedModal())) => {
      const { shadowHost: host, shadow, uiContainer } = ui!;
      const page = document.documentElement;
      // own: Chromium's document reports a selection in a shadow root of the page as none, see selectionchange below
      uiContainer.classList.remove('own', 'still');
      spot = to && n;
      if (layer === to && (to ? host.matches(':popover-open') : host === page.lastElementChild)) return;
      // held: only when we were taken out, and not if the page has put the focus somewhere itself
      const had = shadow.activeElement as HTMLElement | null ?? (document.activeElement === document.body ? held : undefined);
      const users = had === chosen;
      setLayer(to);
      host.removeAttribute('popover');
      // to.shadowRoot: a child of an element with a shadow root is displayed only where that has a slot for it
      if (!to || ![nest(to, layerOf(n) === to ? n! : to, lost), to.shadowRoot ?? to].some((place) => {
        if (!place) return false;
        (parent = place).append(host);
        host.setAttribute('popover', 'manual');
        try { host.showPopover(); } catch { /* removed or closed by the page's own beforetoggle listener */ }
        return host.matches(':popover-open') && host.getClientRects().length;
      })) {
        setLayer();
        parent = spot = undefined;
        host.removeAttribute('popover');
        page.append(host);
      }
      if (layer) {
        settling = true;
        requestAnimationFrame(() => requestAnimationFrame(() => { settling = false; }));
      }
      if (had) actions.focus(had, users);
    };
    /**
     * The page wrote an element again that our host was in, but neither closed its layer nor took away the text that we are for: back
     * into the layer, elsewhere, with all that is shown. After three times in a row that page takes out whatever is not its own.
     */
    const putBack = (): boolean => {
      const now = performance.now();
      if (ui!.shadowHost.isConnected || !spot?.isConnected || !layer!.isConnected || !layer!.matches(OPEN) || !layer!.getClientRects().length) return false;
      losses = now - lostAt < 1000 ? losses + 1 : 1;
      lostAt = now;
      if (losses > 3) return false;
      if (parent) lost.add(parent);
      const top = scrolled;
      seat(spot, layer);
      ui!.uiContainer.classList.add('still');
      const body = ui!.shadow.querySelector('.body');
      if (body) body.scrollTop = top;
      // A page that takes our host out again at once: the observer sees no change then, as nothing was shown in between.
      requestAnimationFrame(() => { if (layer && !copying && !ui!.shadowHost.getClientRects().length) actions.close(); });
      return !!layer;
    };
    /** Out of the page's layer as soon as nothing of us is shown there. */
    const leave = () => { if (layer && !view.panel && !view.icon) seat(); };

    // ctx.isInvalid: the add-on was updated under an open page. Chrome leaves this script running without a background, where
    // i18n and messages throw; reading isInvalid then removes the bubble and every listener of ctx.
    const paint = () => {
      if (ctx.isInvalid || !ui?.mounted) return;
      const s = settings.now;
      if (s) { view.theme = resolveTheme(s); view.showDict = s.showDict; }
      view.langs = langs();
      render(<App s={view} a={actions} />, ui.mounted);
    };

    const hideIcon = () => {
      clearTimeout(iconTimer);
      if (view.icon) { view.icon = undefined; paint(); }
      if (!view.panel) pending = undefined;  // it holds a node of the page
      leave();
    };

    /** Also ends the download: a long text is one request for every 200 characters. */
    const hush = () => {
      stopAudio();
      listenId++;
      if (view.speaking && !ctx.isInvalid) void send({ type: 'cancel', only: 'tts' }).catch(() => {});
      view.speaking = false;
      view.noVoice = false;
    };

    const translate = (engine?: EngineId, retry = false) => {
      const p = view.panel;
      if (!p) return;
      hush();  // the voice is reading the translation that goes, and its Stop button is off meanwhile
      const id = ++reqId;
      p.loading = true;
      paint();
      send<TranslateReply>({ type: 'translate', id, text: p.text, from: p.from, to: p.to, engine, retry })
        .then((r) => {
          // stale replies (swap, engine switch, new selection) are dropped here; the background aborts them too
          if (id !== reqId || view.panel !== p) return;
          p.loading = false;
          if (import.meta.env.BROWSER !== 'firefox' && r.needsConsent) p.refused = () => translate(engine);
          else {
            p.refused = undefined;
            p.result = r;
          }
          paint();
        }, () => {
          if (id !== reqId || view.panel !== p) return;
          p.loading = false;
          p.refused = undefined;
          p.result = { ok: false, aborted: false, attempts: [] };
          paint();
        });
    };

    const open = async (picked: Picked, byKey = false) => {
      const s = await settings.load().catch(() => undefined);
      if (!s) return;
      await ensureUi();
      clearTimeout(iconTimer);
      view.icon = undefined;
      seat(picked.node);
      view.anchor = picked.rect;
      view.panel = {
        text: picked.text, from: 'auto', to: s.targetLang || defaultTarget(navigator.languages),
        loading: true, enginesEnabled: enabledEngines(s),
      };
      tabGoesIn = byKey;
      void send({ type: 'opened', by: me }).catch(() => {});
      translate();
    };

    /** Where we have put icon, bubble or menu. */
    const within = (e: PointerEvent, k = 1) => inBoxes(view.at, e.clientX * k, e.clientY * k, e.pointerType);
    /** A key pressed on `el` counts. The focus too: no focusout comes when the page moves the control. */
    const went = (el: EventTarget | null) => import.meta.env.BROWSER !== 'firefox' || (!!el && el === chosen && ui!.shadow.activeElement === chosen);

    const actions: Actions = {
      /**
       * Our closed root is no boundary in Firefox (HOVER): the page can hold our nodes, move them, stretch them over the window or put
       * a label of its own on them. So not a press made by script, not a click outside of where we have put icon, bubble or menu
       * ourselves, and a key only on a control that the user has gone to. No such focus rule in Chrome: the page has no way to our
       * nodes there, and a screen reader presses without one.
       */
      meant(e) {
        if (!e.isTrusted) return false;
        if (!e.detail) return went(e.currentTarget);
        if (within(e as PointerEvent)) return true;
        // Chromium: the press of a screen reader or of voice control has detail 1 and a point, divided by the CSS zoom of <html> (measured in Chrome 140).
        if (import.meta.env.BROWSER !== 'firefox' && within(e as PointerEvent, frame(ui!.shadowHost).k)) return true;
        paint();  // <html> got another transform or zoom since: the bubble goes to its place again
        return false;
      },
      went,
      focus(el, users = true) {
        const was = way;
        way = users;
        el.focus({ preventScroll: true });
        way = was;
      },
      openFromIcon() { if (pending && view.icon) void open(pending); },
      setFrom(code) { if (view.panel) { view.panel.from = code; translate(); } },
      setTo(code) { if (view.panel) { view.panel.to = code; translate(); } },
      swap() {
        const p = view.panel;
        const r = p?.result;
        if (!p || !r?.ok) return;
        const from = p.from === 'auto' ? r.detectedFrom : p.from;
        if (!from) return;
        p.text = r.text;
        p.from = r.to;
        p.to = from;
        translate();
      },
      useEngine(id) { translate(id, !id); },
      async listen() {
        const p = view.panel;
        const r = p?.result;
        if (view.speaking) { hush(); paint(); return; }
        if (!p || !r?.ok) return;
        primeAudio();
        const id = ++listenId;
        view.speaking = true;
        view.noVoice = false;
        paint();
        // A long text goes in parts, the next one asked for while this one plays: all of it is read, at the pace of the voice.
        const parts = chunk(r.text, MAX_TTS_CHARS, charCost);
        const load = (i: number) => send<TtsReply>({ type: 'tts', text: parts[i]!, lang: r.to }).catch(() => ({ ok: false }) as TtsReply);
        let next: Promise<TtsReply> | undefined = load(0);
        for (let i = 0; i < parts.length; i++) {
          const reply: TtsReply | undefined = await next;  // undefined: from here on the browser's own voice
          if (id !== listenId) return;
          // not speakFallback(): the browser's voice may be an online one
          if (import.meta.env.BROWSER !== 'firefox' && reply && !reply.ok && reply.needsConsent) {
            view.speaking = false;
            p.refused = () => { p.loading = false; void actions.listen(); };
            paint();
            return;
          }
          // burbujaTts = the download's outcome, set once per reply (burbujaAudio ends as 'ended' after the speechSynthesis
          // fallback too): chunks:<MP3 chunks>/<chunks>, so a 200 that is not audio (consent page, empty body) shows.
          if (import.meta.env.WXT_E2E === '1' && reply) {
            const mp3 = (c: ArrayBuffer | string) => {
              const b = new Uint8Array(typeof c === 'string' ? fromBase64(c) : c);
              return b.length > 3 && ((b[0] === 0x49 && b[1] === 0x44 && b[2] === 0x33) || (b[0] === 0xff && ((b[1] ?? 0) & 0xe0) === 0xe0));
            };
            mark('burbujaTts', reply.ok ? `chunks:${reply.chunks.filter(mp3).length}/${reply.chunks.length}` : 'tts-failed');
            mark('burbujaAudio', reply.ok ? `chunks:${reply.chunks.length}` : 'tts-failed');
          }
          next = undefined;
          let failed: unknown;
          if (reply?.ok) {
            if (i + 1 < parts.length) next = load(i + 1);
            await playChunks(reply.chunks).catch((e) => { failed = e ?? true; });
          }
          if (id !== listenId) return;
          if (failed) {
            mark('burbujaAudio', `error:${(failed as Error).name}`);
            if (next) void send({ type: 'cancel', only: 'tts' }).catch(() => {});
            next = undefined;
          }
          const spoken = (!failed && reply?.ok) || (await speakFallback(parts[i]!, r.to));
          if (id !== listenId) return;
          if (!spoken) {
            view.noVoice = !wasHeard();  // else it broke off, which the user has heard
            if (!failed) mark('burbujaAudio', view.noVoice ? 'no-voice' : 'cut');
            break;
          }
          if (!failed && i === parts.length - 1) mark('burbujaAudio', 'ended');
        }
        view.speaking = false;
        paint();
      },
      async copy() {
        const r = view.panel?.result;
        if (!r?.ok) return false;
        try {
          await navigator.clipboard.writeText(r.text);
          return true;
        } catch {
          const ta = document.createElement('textarea');
          ta.value = r.text;
          ta.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0';
          ui?.mounted?.append(ta);
          ta.select();
          const ok = document.execCommand('copy');
          ta.remove();
          return ok;
        }
      },
      close() {
        hush();
        if (ctx.isInvalid) return;
        if (view.panel) { reqId++; void send({ type: 'cancel' }).catch(() => {}); }
        const at = focused();
        // <body>: our control that had it is gone or disabled. Anywhere else the page or the user has put it.
        // Not with the focus in another frame or window: focus() would take it from there, with what the user is typing.
        const back = before && document.hasFocus() && (ui?.shadow.activeElement || !at || at === document.body) ? before as HTMLElement : undefined;
        tabGoesIn = false;
        view.panel = view.icon = view.closeMenu = undefined;
        pending = before = undefined;
        paint();
        leave();
        back?.focus?.({ preventScroll: true });
      },
      ask() {
        const p = view.panel;
        if (import.meta.env.BROWSER === 'firefox' || !p?.refused || ctx.isInvalid) return;
        p.asked = true;
        send<boolean>({ type: 'askConsent' }).then((yes) => { if (yes && view.panel === p) agreed(); }, () => {});
      },
      settings() { if (!ctx.isInvalid) void send({ type: 'openOptions' }); },
    };

    /** The user has agreed on our page: the bubble that asked goes on, any other one waits for its button. */
    const agreed = () => {
      const p = view.panel, run = p?.refused;
      if (!p?.asked || !run) return;
      p.asked = p.refused = undefined;  // once
      p.loading = true;
      run();
    };

    const inOurUi = (e: Event) => !!ui && e.composedPath().includes(ui.shadowHost);

    /** byUser: by a press or a key that can select, not by the Shift of a shortcut. */
    const check = async (byUser: boolean, px?: number, py?: number) => {
      // each selection, not only the first press: a tool of the page around may have been pressed meanwhile without taking the focus
      // hasFocus: this comes up to 250 ms after the key or press, and the user may be in another frame by now, which tells nothing (measured).
      if (byUser && window !== top && document.hasFocus() && !document.getSelection()?.isCollapsed) here(true);
      // settings unreadable: no icon, the site may be an excluded one. The next selection reads them again.
      const s = await settings.load().catch(() => undefined);
      if (!s || ctx.isInvalid || !iconAllowed(s)) return;
      const picked = pickSelection(document, { ignoreEditable: s.ignoreEditable, maxChars: s.maxChars, host: ui?.shadowHost });
      if (!picked) return;
      if (view.panel && view.panel.text === picked.text) return;
      pending = picked;
      await ensureUi();
      if (!view.panel) seat(picked.node);
      const f = frame(ui!.shadowHost), size = ICON_SIZE * f.k + 4;
      const x = Math.max(4, Math.min((px ?? picked.rect.right) + 6, f.vw - size));
      const y = Math.max(4, Math.min((py ?? picked.rect.bottom) + 10, f.vh - size));
      view.icon = { x: (x - f.x) / f.k, y: (y - f.y) / f.k };
      if (!view.panel) view.at = [{ left: x, top: y, right: x + ICON_SIZE * Math.min(f.k, MAX_SCALE), bottom: y + ICON_SIZE * Math.min(f.k, MAX_SCALE) }];
      paint();
      clearTimeout(iconTimer);
      iconTimer = window.setTimeout(hideIcon, ICON_TTL_MS);
    };

    // Ctrl+A with the selection in the bubble selects the page in Zen, and the bubble's words are not part of that.
    on(document, 'selectionchange', (e) => {
      if (e.isTrusted) selectedAt = performance.now();
      const own = ui?.uiContainer.classList;
      if (!own?.contains('own')) return;
      const s = document.getSelection();
      if (s && !s.isCollapsed && !ui!.shadow.contains(s.anchorNode)) own.remove('own');
    });

    // Chromium writes our elements, with the names of all languages in the selects, into the HTML of a copy that runs over our host in
    // the page's dialog, `user-select: none` or not (measured in Brave): only what is not displayed stays out. The copy is made when the
    // event is over, before the next task. `still`: displayed again is no new bubble that pops up.
    if (import.meta.env.BROWSER !== 'firefox') {
      let gone: CSSStyleSheet | undefined;
      on(window, 'copy', (e: ClipboardEvent) => {
        if (!layer || copying || inOurUi(e) || ui!.uiContainer.classList.contains('own')) return;
        if (!gone) (gone = new CSSStyleSheet()).replaceSync(':host { display: none !important; }');
        copying = true;
        ui!.uiContainer.classList.add('still');
        ui!.shadow.adoptedStyleSheets = [gone];
        setTimeout(() => { ui!.shadow.adoptedStyleSheets = []; copying = false; });
      }, { capture: true });
    }

    // Not with a button down: a drag of ours needs them, and one of the page that crosses our icon does too.
    for (const t of HOVER) on(window, t, (e: MouseEvent) => {
      if ((view.icon || view.panel) && !e.buttons && inOurUi(e)) e.stopImmediatePropagation();
    }, { capture: true, passive: true });

    /** Which frame the user is in, as the top one knows it: the time of its own last press or key, and the last frame that told of one. */
    let used = 0;
    /**
     * `el`: the frame element that had the focus when the focus left the whole page from there.
     * `gone`: the focus has been elsewhere since, for all we know in a frame that tells nothing. Only that frame itself can say that it has it.
     */
    let last: { frame: number; at: number; el?: Element; gone?: boolean } | undefined;
    /** The frame inside of this one that had the focus at the last press or key in here. With the focus in another one, the user has gone on. */
    let usedIn: Element | undefined;
    /** told: since the focus came into this frame. ever: at all. */
    let told = false, ever = false;
    /** When the selection of this document was last another one, whoever changed it, and when the focus last went from here into a frame.
     *  What was selected before that is old: the user may have selected in the frame, and we may never hear of it. */
    let selectedAt = 0, awayAt = focusInFrame() ? 0 : -1;
    const here = (again = false) => {
      usedIn = focusInFrame();
      if (window === top) used = performance.now();
      else if (!told || again) { told = ever = true; void send({ type: 'here' }).catch(() => {}); }
    };
    // isTrusted: with a blur made by its script a page could say that the focus was still in it, and have its old text taken for the one meant.
    on(window, 'blur', (e: FocusEvent) => {
      if (!e.isTrusted) return;
      way = came = ourEsc = false;  // the keyup goes to another window, tab or frame
      if (ever) void send({ type: 'left' }).catch(() => {});
      told = false;
      const at = performance.now(), away = () => { if (focusInFrame()) awayAt = at; };
      away();
      setTimeout(away, 0);  // Zen: <body> has the focus still
    });
    on(window, 'focus', (e: FocusEvent) => {
      if (!e.isTrusted) return;
      if (last) last.gone = true;  // from there: its `left` comes after this
      came = true;
      usedIn = undefined;  // from a frame into this document, after the press that did it
    });
    const me = Math.random();
    /** A bubble was opened in another frame. A press or Esc in here is outside of it. */
    let elsewhere = false;
    const outside = () => {
      if (!elsewhere) return;
      elsewhere = false;
      void send({ type: 'outside', by: me }).catch(() => {});
    };
    // On the window, and mousedown too: a page may keep a pointerdown to itself, and an old text of a frame would be taken for the newer one.
    for (const t of ['pointerdown', 'mousedown'] as const) on(window, t, (e: MouseEvent) => {
      if (!e.isTrusted) return;
      came = tabGoesIn = false;
      here();
      outside();
    }, { capture: true, passive: true });

    // a press that began in the bubble (a drag) may end over the page, e.g. when Esc removed the bubble meanwhile
    let ourPress = false;
    // Not isTrusted: made by the page's own script. It must not open, move or close anything of ours.
    on(document, 'pointerdown', (e: PointerEvent) => {
      if (!e.isTrusted) return;
      ourPress = inOurUi(e);
      way = ourPress && within(e);
      if (ourPress) return;
      pending = before = undefined;  // the press itself says where the focus goes
      if (view.icon || view.panel) actions.close();
    }, { capture: true });

    on(document, 'pointerup', (e: PointerEvent) => {
      if (!e.isTrusted) return;
      const ours = ourPress;
      way = ourPress = false;  // consumed here: a page may hide its own next pointerdown from us
      if (e.button !== 0 || ours || inOurUi(e)) return;
      const x = e.clientX, y = e.clientY;
      // the selection is final only after the mouseup default action
      setTimeout(() => void check(true, x, y), 0);
    }, { capture: true });

    // no pointerup follows, e.g. a native drag of the bubble's own text
    on(document, 'pointercancel', (e) => { if (e.isTrusted) way = ourPress = false; }, { capture: true });

    let keyTimer = 0;
    /** A key that can select went down since the last look at the selection. */
    let typed = false;
    on(document, 'keyup', (e: KeyboardEvent) => {
      if (!e.isTrusted || inOurUi(e) || !(e.shiftKey || e.key === 'Shift' || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a'))) return;
      clearTimeout(keyTimer);
      keyTimer = window.setTimeout(() => { void check(typed); typed = false; }, 250);
    }, { capture: true });

    // The browser, or the page, would close the dialog with the same key press that closes the bubble in it: all of it is ours, with
    // its repeats and its keyup. Not for the icon alone, which nobody opened.
    let ourEsc = false;
    /** Closes the engine menu first, and the bubble only with the next press, not with a repeat of this one. */
    let menuEsc = false, seen: Event | undefined;
    const esc = (e: KeyboardEvent) => {
      if (e === seen) return;
      seen = e;
      if (!e.repeat) menuEsc = !!view.closeMenu;
      if (view.closeMenu) view.closeMenu();
      else if (!menuEsc && (view.panel || view.icon)) actions.close();
    };
    // window, not document: before the listeners that the page added to its document when it was loaded
    on(window, 'keydown', (e: KeyboardEvent) => {
      if (!e.isTrusted) return;
      came = false;
      const use = isUse(e);
      if (use) { typed ||= e.shiftKey || e.ctrlKey || e.metaKey; here(); }
      way = e.key === 'Tab';
      // Our host is the last thing in the page, behind everything that Tab stops at, and the focus stays where it is when the bubble
      // opens: the user may be writing there. So the first Tab goes in. (Only the question before the consent takes it by itself: Ask.)
      if (tabGoesIn && use) {
        tabGoesIn = false;
        if (way && !e.shiftKey && view.first && ui?.shadow.activeElement === null) {
          const from = focused();
          actions.focus(view.first);
          if (ui.shadow.activeElement) {  // not if the page has taken our host out or hidden it: then the Tab is its own
            before = from;
            e.preventDefault();
            e.stopImmediatePropagation();
            return;
          }
        }
      }
      if (e.key !== 'Escape') return;
      if (!e.repeat) ourEsc = !!(view.panel && layer);
      if (ourEsc) { e.preventDefault(); e.stopImmediatePropagation(); }
      esc(e);
      outside();
    }, { capture: true });
    on(window, 'keyup', (e: KeyboardEvent) => {
      if (!e.isTrusted) return;
      // The Tab key went down elsewhere and comes up on our control, first of all keys: the user has come in with it. Not from another
      // tab or window of the system, whose keys are held together with Tab.
      if (came && e.key === 'Tab' && !e.ctrlKey && !e.altKey && !e.metaKey && ui?.shadow.activeElement) chosen = held = ui.shadow.activeElement as HTMLElement;
      if (e.key !== 'Shift') came = false;
      way = false;
      if (e.key !== 'Escape' || !ourEsc) return;
      ourEsc = false;
      e.stopImmediatePropagation();
    }, { capture: true });
    on(window, 'scroll', () => { if (view.icon && !view.panel && !settling) hideIcon(); }, { capture: true, passive: true });

    let html = document.documentElement;
    new MutationObserver(() => {
      if (html === document.documentElement) return;
      html = document.documentElement;
      if (ui) {
        setLayer();  // else close() goes back into <html>, which may not be there yet
        actions.close();
        ui.remove();
        ui = uiP = chosen = held = spot = parent = undefined;
      }
      for (const add of wired) add();  // the same functions: those that are still there are not added again
      if (import.meta.env.WXT_E2E === '1' && html) html.dataset.burbuja = 'loaded';
    }).observe(document, { childList: true });

    /**
     * The shortcut. The background asks the top frame first: it translates its own selection, or answers who gets the message instead,
     * alone. So never two texts for one key press, and not an old selection in the frame of a mail.
     * By the last press or key of the user: trusted events, told by messages that a page can neither send nor see. And by the focus,
     * for the frames that our script cannot run in, which tell nothing. A text counts only if it was selected after the focus was last in
     * another frame, or if its frame has kept the focus or lost it to the page or the browser itself. In doubt nothing is translated.
     */
    const command = async (only: CommandMsg['if']): Promise<CommandReply | undefined> => {
      const s = await settings.load();
      const at = focusInFrame(), active = document.hasFocus();
      if (only && !(active && (only === 'focus' || (told && !at)))) return;
      const picked = selectedAt > awayAt && (!at || at === usedIn) && !hostExcluded(pageHost(), s.excludedHosts)
        ? pickSelection(document, { ignoreEditable: false, maxChars: s.maxChars, host: ui?.shadowHost }) : null;
      if (window === top && !only) {
        // The last press was in a frame, or in here with the focus left there (a tool). Not if a newer text is selected here: the
        // browser's own search does that, and tells nobody.
        if (last && (last.at > used ? at || !picked || selectedAt < last.at : !picked && at)) {
          if (at && active) return { frame: last.frame, if: 'focus' };  // it knows itself
          // `at`: out of the page from there. Else the page has taken the focus back.
          if (at ? last.el === at : !last.el && !last.gone) return { frame: last.frame };
          return;
        }
        if (!picked && at && active) return { if: 'alone' };  // told nobody: we were not there yet
      }
      if (picked) void open(picked, true);
    };
    browser.runtime.onMessage.addListener((raw: unknown, _sender, sendResponse: (r: unknown) => void) => {
      const m = raw as ToContent;
      if (import.meta.env.BROWSER !== 'firefox' && m?.type === 'agreed') return void agreed();
      if (m?.type === 'here') last = { frame: m.frame, at: performance.now() };
      if (m?.type === 'left' && last?.frame === m.frame) {
        // So it has had the focus until now. Out of the page, to the address bar or to another window; on to another frame, whose text we
        // may never hear of; or the page has it.
        const at = focusInFrame(), out = !document.hasFocus();
        if (at && !out) last = undefined;
        else { last.el = at; last.gone = false; }
      }
      if (m?.type === 'opened' && m.by !== me) elsewhere = true;
      if (m?.type === 'outside' && m.by !== me && view.panel) {
        before = undefined;  // as for a press in here
        actions.close();
      }
      if (m?.type !== 'command' || m.name !== 'translate-selection') return;
      command(m.if).then(sendResponse, () => sendResponse(undefined));
      return true;
    });
  },
});
