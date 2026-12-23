/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { render } from 'preact';
import { browser } from 'wxt/browser';
import { createShadowRootUi, type ShadowRootContentScriptUi } from 'wxt/utils/content-script-ui/shadow-root';
import { playChunks, primeAudio, speakFallback, stopAudio } from '../../src/audio';
import { fromBase64 } from '../../src/tts';
import type { EngineId } from '../../src/engines/types';
import { uiLocale } from '../../src/i18n';
import { LANGS, defaultTarget, langName } from '../../src/langs';
import type { ToBackground, ToContent, TranslateReply, TtsReply } from '../../src/messages';
import { OPEN, focusedModal, frame, hostExcluded, layerOf, nest, pageHost, pickSelection, type Picked } from '../../src/selection';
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
const ISOLATED = ['pointerdown', 'pointerup', 'mousedown', 'mouseup', 'touchstart', 'touchend', 'click', 'dblclick', 'auxclick', 'contextmenu', 'focusin', 'focusout', 'input', 'wheel'];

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
    ctx.addEventListener(window, 'pageshow', (e: PageTransitionEvent) => {
      if (!e.persisted) return;
      settings.forget();
      if (view.panel || view.icon) settings.load().then(changed, () => {});
    });

    let ui: ShadowRootContentScriptUi<HTMLElement> | undefined;
    let uiP: Promise<void> | undefined;
    let pending: Picked | undefined;
    let iconTimer = 0;
    let reqId = 0;
    // BUR-19: the page's open dialog, popover or fullscreen element that our host is inside of, while icon or bubble are there.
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
    let copying = false;
    let langsCache: { loc: string; list: ViewState['langs'] } | undefined;

    const view: ViewState = {
      theme: 'dark', speaking: false, showDict: true, langs: [],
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
            // Our close button takes the host out of the layer in the middle of its own click, which still goes on to the dialog. One
            // for each type: our Copy button makes a focusin in the middle of its click.
            let began: Event | undefined;
            shadow.addEventListener(t, (e) => { began = layer && e; }, { capture: true, passive: true });
            shadow.addEventListener(t, (e) => { if (e === began) e.stopPropagation(); began = undefined; }, { passive: true });
          }
          // A label, a summary or a link around the page's dialog acts on our clicks also when it does not hear of them.
          for (const t of ['click', 'auxclick']) shadow.addEventListener(t, (e) => { if (layer) e.preventDefault(); }, { capture: true });
          // Not displayed any more: the layer (or one around it) was closed or removed, or only our host was. One observer for all of
          // these, as there is no event for the last two. It comes before the paint: a host put back here was never gone on screen.
          new ResizeObserver(() => { if (layer && !copying && !host.getClientRects().length && !putBack()) actions.close(); }).observe(host);
          shadow.addEventListener('focusin', (e) => { held = e.target as HTMLElement; });
          // Chromium still tells of the focus that a removed element takes with it, before the removal: seen from the next microtask.
          shadow.addEventListener('focusout', () => queueMicrotask(() => { if (host.isConnected) held = shadow.activeElement as HTMLElement | null ?? undefined; }));
          shadow.addEventListener('scroll', (e) => { if ((e.target as Element).className === 'body') scrolled = (e.target as Element).scrollTop; }, { capture: true, passive: true });
          container.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.stopPropagation(); actions.close(); } });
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
      const focused = shadow.activeElement as HTMLElement | null ?? (document.activeElement === document.body ? held : undefined);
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
      focused?.focus({ preventScroll: true });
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

    const translate = (engine?: EngineId) => {
      const p = view.panel;
      if (!p) return;
      const id = ++reqId;
      p.loading = true;
      paint();
      send<TranslateReply>({ type: 'translate', id, text: p.text, from: p.from, to: p.to, engine })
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

    const open = async (picked: Picked) => {
      const s = await settings.load().catch(() => undefined);
      if (!s) return;
      await ensureUi();
      stopAudio();
      clearTimeout(iconTimer);
      view.icon = undefined;
      seat(picked.node);
      view.speaking = false;
      view.anchor = picked.rect;
      view.panel = {
        text: picked.text, from: 'auto', to: s.targetLang || defaultTarget(navigator.languages),
        loading: true, enginesEnabled: enabledEngines(s),
      };
      translate();
    };

    const actions: Actions = {
      openFromIcon() { if (pending) void open(pending); },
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
      useEngine(id) { translate(id); },
      async listen() {
        const p = view.panel;
        const r = p?.result;
        if (view.speaking) { stopAudio(); view.speaking = false; paint(); return; }
        if (!p || !r?.ok) return;
        primeAudio();
        view.speaking = true;
        paint();
        const reply = await send<TtsReply>({ type: 'tts', text: r.text, lang: r.to }).catch(() => ({ ok: false }) as TtsReply);
        if (!view.speaking) return;
        // not speakFallback(): the browser's voice may be an online one
        if (import.meta.env.BROWSER !== 'firefox' && !reply.ok && reply.needsConsent) {
          view.speaking = false;
          p.refused = () => { p.loading = false; void actions.listen(); };
          paint();
          return;
        }
        // burbujaTts = the download's outcome, set once per reply (burbujaAudio ends as 'ended' after the speechSynthesis
        // fallback too): chunks:<MP3 chunks>/<chunks>, so a 200 that is not audio (consent page, empty body) shows (BUR-11).
        if (import.meta.env.WXT_E2E === '1') {
          const mp3 = (c: ArrayBuffer | string) => {
            const b = new Uint8Array(typeof c === 'string' ? fromBase64(c) : c);
            return b.length > 3 && ((b[0] === 0x49 && b[1] === 0x44 && b[2] === 0x33) || (b[0] === 0xff && ((b[1] ?? 0) & 0xe0) === 0xe0));
          };
          mark('burbujaTts', reply.ok ? `chunks:${reply.chunks.filter(mp3).length}/${reply.chunks.length}` : 'tts-failed');
        }
        mark('burbujaAudio', reply.ok ? `chunks:${reply.chunks.length}` : 'tts-failed');
        try {
          if (reply.ok) await playChunks(reply.chunks);
          else await speakFallback(r.text, r.to);
          mark('burbujaAudio', 'ended');
        } catch (e) {
          mark('burbujaAudio', `error:${(e as Error)?.name}`);
          await speakFallback(r.text, r.to);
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
        stopAudio();
        if (ctx.isInvalid) return;
        view.speaking = false;
        if (view.panel) { reqId++; void send({ type: 'cancel' }).catch(() => {}); }
        view.panel = undefined;
        view.icon = undefined;
        pending = undefined;
        paint();
        leave();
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

    const check = async (px?: number, py?: number) => {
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
      paint();
      clearTimeout(iconTimer);
      iconTimer = window.setTimeout(hideIcon, ICON_TTL_MS);
    };

    // Ctrl+A with the selection in the bubble selects the page in Zen, and the bubble's words are not part of that.
    ctx.addEventListener(document, 'selectionchange', () => {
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
      ctx.addEventListener(window, 'copy', (e: ClipboardEvent) => {
        if (!layer || copying || inOurUi(e) || ui!.uiContainer.classList.contains('own')) return;
        if (!gone) (gone = new CSSStyleSheet()).replaceSync(':host { display: none !important; }');
        copying = true;
        ui!.uiContainer.classList.add('still');
        ui!.shadow.adoptedStyleSheets = [gone];
        setTimeout(() => { ui!.shadow.adoptedStyleSheets = []; copying = false; });
      }, { capture: true });
    }

    // a press that began in the bubble (a drag) may end over the page, e.g. when Esc removed the bubble meanwhile
    let ourPress = false;
    // Not isTrusted: made by the page's own script. It must not open, move or close anything of ours.
    ctx.addEventListener(document, 'pointerdown', (e: PointerEvent) => {
      if (!e.isTrusted) return;
      if ((ourPress = inOurUi(e))) return;
      pending = undefined;
      if (view.icon || view.panel) actions.close();
    }, { capture: true });

    ctx.addEventListener(document, 'pointerup', (e: PointerEvent) => {
      if (!e.isTrusted) return;
      const ours = ourPress;
      ourPress = false;  // consumed here: a page may hide its own next pointerdown from us
      if (e.button !== 0 || ours || inOurUi(e)) return;
      const x = e.clientX, y = e.clientY;
      // the selection is final only after the mouseup default action
      setTimeout(() => void check(x, y), 0);
    }, { capture: true });

    // no pointerup follows, e.g. a native drag of the bubble's own text
    ctx.addEventListener(document, 'pointercancel', (e) => { if (e.isTrusted) ourPress = false; }, { capture: true });

    let keyTimer = 0;
    ctx.addEventListener(document, 'keyup', (e: KeyboardEvent) => {
      if (!e.isTrusted || inOurUi(e) || !(e.shiftKey || e.key === 'Shift' || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a'))) return;
      clearTimeout(keyTimer);
      keyTimer = window.setTimeout(() => void check(), 250);
    }, { capture: true });

    // The browser, or the page, would close the dialog with the same key press that closes the bubble in it: all of it is ours, with
    // its repeats and its keyup. Not for the icon alone, which nobody opened.
    let ourEsc = false;
    // window, not document: before the listeners that the page added to its document when it was loaded
    ctx.addEventListener(window, 'keydown', (e: KeyboardEvent) => {
      if (!e.isTrusted || e.key !== 'Escape') return;
      if (!e.repeat) ourEsc = !!(view.panel && layer);
      if (ourEsc) { e.preventDefault(); e.stopImmediatePropagation(); }
      if (view.panel || view.icon) actions.close();
    }, { capture: true });
    ctx.addEventListener(window, 'keyup', (e: KeyboardEvent) => {
      if (!e.isTrusted || e.key !== 'Escape' || !ourEsc) return;
      ourEsc = false;
      e.stopImmediatePropagation();
    }, { capture: true });
    // the keyup goes to another window, tab or frame
    ctx.addEventListener(window, 'blur', () => { ourEsc = false; });

    ctx.addEventListener(window, 'scroll', () => { if (view.icon && !view.panel && !settling) hideIcon(); }, { capture: true, passive: true });

    browser.runtime.onMessage.addListener((raw: unknown) => {
      const m = raw as ToContent;
      if (import.meta.env.BROWSER !== 'firefox' && m?.type === 'agreed') return agreed();
      if (m?.type !== 'command' || m.name !== 'translate-selection') return;
      void settings.load().then((s) => {
        if (hostExcluded(pageHost(), s.excludedHosts)) return;
        const picked = pickSelection(document, { ignoreEditable: false, maxChars: s.maxChars, host: ui?.shadowHost });
        if (picked) void open(picked);
      }, () => {});
    });
  },
});
