/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import type { TargetedKeyboardEvent, TargetedPointerEvent } from 'preact';
import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { ChainResult } from '../../src/engines/chain';
import { ENGINE_IDS, type EngineId } from '../../src/engines/types';
import { ENGINE_LABEL, errText, t } from '../../src/i18n';
import { oncePerFrame } from '../../src/frames';
import type { Box, Picked } from '../../src/selection';
import { type Frame, clampBox, frame, place } from '../../src/selection';

export interface PanelState {
  text: string;
  from: string;
  to: string;
  loading: boolean;
  result?: ChainResult;
  /** Chrome build: the request that the background refused for lack of consent. Set = the bubble says that it has to ask first. */
  refused?: () => void;
  /** Chrome build: our page with the notice was opened from here. */
  asked?: true;
  enginesEnabled: readonly EngineId[];
}

export interface ViewState {
  theme: 'dark' | 'light';
  icon?: { x: number; y: number };
  /** Where we have put what is shown, by our own numbers: a page can hold our nodes and restyle them (meant() in index.tsx). */
  at: Box[];
  anchor?: Picked['rect'];
  panel?: PanelState;
  speaking: boolean;
  /** Listen ended without any sound: neither Google's voice nor one of the browser. */
  noVoice?: boolean;
  showDict: boolean;
  langs: readonly { code: string; name: string }[];
  langName: (code: string) => string;
  /** The control where the bubble begins. */
  first?: HTMLElement;
  /** Set while the engine menu is open. */
  closeMenu?: () => void;
}

export interface Actions {
  /** The user pressed this control where we show it. Every handler asks first. */
  meant(e: MouseEvent): boolean;
  /** A key pressed on this control counts: the user has gone to it. */
  went(el: EventTarget | null): boolean;
  /** Puts the focus on a control of ours where the user has just been, or not they (`users`). */
  focus(el: HTMLElement, users?: boolean): void;
  openFromIcon(): void;
  setFrom(code: string): void;
  setTo(code: string): void;
  swap(): void;
  /** undefined: Retry. */
  useEngine(id: EngineId | undefined): void;
  listen(): void;
  copy(): Promise<boolean>;
  close(): void;
  settings(): void;
  ask(): void;
}

const I = {
  logo: <svg viewBox="0 0 24 24" fill="none"><path d="M4 5h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8l-4.5 3.5V17H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z" fill="currentColor" style="color:var(--accent)"/><text x="12" y="13.6" font-size="7.5" font-weight="700" text-anchor="middle" fill="var(--accent-fg)" font-family="system-ui,sans-serif">Aa</text></svg>,
  swap: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 7h13l-4-4M17 17H4l4 4"/></svg>,
  speak: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H3v6h3l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg>,
  stop: <svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>,
  copy: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>,
  gear: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>,
  grip: <svg viewBox="0 0 8 14" fill="currentColor"><circle cx="2" cy="2" r="1.2"/><circle cx="6" cy="2" r="1.2"/><circle cx="2" cy="7" r="1.2"/><circle cx="6" cy="7" r="1.2"/><circle cx="2" cy="12" r="1.2"/><circle cx="6" cy="12" r="1.2"/></svg>,
  close: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>,
};

// The limits of bubble.css, in our px: a page that restyles the bubble does not enlarge where a click counts.
const MAX_W = 400, MAX_H = 380, MAX_MENU_W = 260, MAX_ENTRY_H = 40;
/** Bars, footer and the text's min-height: in a window with less room than this they get thinner (.low), or the footer would be cut off. */
const LOW = 148;

const press = (a: Actions, f: () => void) => (e: MouseEvent) => { if (a.meant(e)) f(); };
const onControl = (e: Event) => !!(e.target as Element).closest('select,button,.menu');
// the mousedown default would take the focus from a page field, and with it the text selected there; user-select:none does not prevent that
const keepSelection = (e: Event) => { if (!onControl(e)) e.preventDefault(); };

export function App({ s, a }: { s: ViewState; a: Actions }) {
  return (
    <div class="root" data-theme={s.theme}>
      {s.icon && !s.panel && (
        <button
          class="icon" data-testid="icon" title={t('uiTranslate')} aria-label={t('uiTranslate')}
          style={{ left: `${s.icon.x}px`, top: `${s.icon.y}px` }}
          // mousedown default would collapse the page selection before click fires
          onPointerDown={(e) => e.preventDefault()} onMouseDown={(e) => e.preventDefault()}
          onClick={press(a, a.openFromIcon)}
        >{I.logo}</button>
      )}
      {/* keyed by the anchor object, new in every open(): a reopened bubble forgets where it was dropped and ends a drag in progress */}
      {s.panel && s.anchor && <Panel key={s.anchor} s={s} p={s.panel} anchor={s.anchor} a={a} />}
    </div>
  );
}

/**
 * Nothing in here gives the consent: the page around can cover, move, fade or enlarge the bubble, and get a click on a button that
 * nobody saw. The notice itself is on a page of ours. The text takes the focus, so that it is read out and Tab goes on to its
 * buttons, but Enter alone does nothing.
 */
function Ask({ a }: { a: Actions }) {
  const text = useRef<HTMLParagraphElement>(null);
  useLayoutEffect(() => {
    const el = text.current!;
    const before = document.activeElement as HTMLElement | null;
    el.focus({ preventScroll: true });
    return () => { if ((el.getRootNode() as ShadowRoot).activeElement) before?.focus?.({ preventScroll: true }); };
  }, []);
  return (
    <div class="ask" data-testid="ask">
      <p ref={text} tabIndex={-1} data-testid="ask-text">{t('uiAsk')}</p>
      <div>
        <button class="main" data-testid="ask-open" onClick={press(a, a.ask)}>{t('uiAskOpen')}</button>
        <button data-testid="not-now" onClick={press(a, a.close)}>{t('uiNotNow')}</button>
      </div>
    </div>
  );
}

function Panel({ s, p, anchor, a }: { s: ViewState; p: PanelState; anchor: Picked['rect']; a: Actions }) {
  const ref = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const chip = useRef<HTMLButtonElement>(null);
  const first = useRef<HTMLSelectElement>(null);
  const goTo = useRef<number>();  // the entry of the menu to go to as soon as it is there
  // both in viewport px, not in ours (frame())
  const at = useRef({ left: 0, top: 0 });
  const moved = useRef<{ left: number; top: number }>();  // where the user dropped the bubble
  const placed = useRef<Frame>();
  const [menu, setMenu] = useState(false);
  const [copied, setCopied] = useState(false);
  const r = p.result;
  const blocked = r?.attempts.find((x) => x.error === 'needs_permission');
  const spent = r?.attempts.find((x) => x.error === 'quota');
  const detected = r?.ok ? r.detectedFrom : '';
  const effFrom = p.from === 'auto' ? detected : p.from;
  const effTo = r?.ok ? r.to : p.to;

  // Written straight to the element (its style prop is constant, so Preact never overwrites it): no render per pointermove.
  const put = () => {
    const el = ref.current;
    if (!el?.offsetWidth) return;  // not displayed: the page's dialog with us in it was closed a moment ago
    const f = frame((el.getRootNode() as ShadowRoot).host);
    placed.current = f;
    el.style.maxWidth = `${(f.vw - 16) / f.k}px`;  // 100vw and 100vh have the page's scrollbars in them
    const room = (f.vh - 16) / f.k;
    el.style.maxHeight = `${Math.min(MAX_H, room)}px`;
    el.classList.toggle('low', room < LOW);
    const m = moved.current;
    const w = Math.min(el.offsetWidth, MAX_W) * f.k, h = Math.min(el.offsetHeight, MAX_H) * f.k;
    const p = at.current = m ? clampBox(m.left, m.top, w, h, f.vw, f.vh) : place(anchor, w, h, f.vw, f.vh);
    el.style.left = `${(p.left - f.x) / f.k}px`;
    el.style.top = `${(p.top - f.y) / f.k}px`;
    const list = menuRef.current;
    s.at = [{ left: p.left, top: p.top, right: p.left + w, bottom: p.top + h }];
    if (!list) return;
    // above the engine button, under it where the window ends, over it in a window too low for both
    const foot = list.offsetParent as HTMLElement, mh = Math.min(list.offsetHeight, ENGINE_IDS.length * MAX_ENTRY_H) * f.k, end = p.top + h;
    const up = end - 39 * f.k - mh;
    const top = clampBox(0, up >= 8 ? up : end - 5 * f.k, 0, mh, f.vw, f.vh).top;
    list.style.top = `${(top - p.top) / f.k - el.clientTop - foot.offsetTop - foot.clientTop}px`;
    const left = p.left + 8 * f.k;
    s.at.push({ left, top, right: left + Math.min(list.offsetWidth, MAX_MENU_W) * f.k, bottom: top + mh });
  };
  const items = () => [...menuRef.current?.querySelectorAll<HTMLElement>('button') ?? []];
  useLayoutEffect(() => {
    put();
    s.first = first.current!;
    const list = items();
    s.closeMenu = list.length ? () => {
      const on = (list[0]!.getRootNode() as ShadowRoot).activeElement as HTMLElement | null;
      if (on && list.includes(on)) a.focus(chip.current!, a.went(on));
      setMenu(false);
    } : undefined;
    const to = goTo.current !== undefined && list.at(goTo.current);
    if (to) a.focus(to);
    goTo.current = undefined;
  });
  useEffect(() => {
    // <html> with a transform, `contain` or a perspective takes us along when the page scrolls: a click would come where we are not.
    const follow = oncePerFrame(() => {
      const el = ref.current, was = placed.current;
      if (!el || !was) return;
      const f = frame((el.getRootNode() as ShadowRoot).host);
      if (f.x !== was.x || f.y !== was.y) put();
    });
    addEventListener('resize', put);
    addEventListener('scroll', follow.ask, { passive: true });
    return () => { removeEventListener('resize', put); removeEventListener('scroll', follow.ask); follow.cancel(); };
  }, []);

  /** Arrow keys, Home and End in the engine menu; an arrow on its button opens it. */
  const menuKeys = (e: TargetedKeyboardEvent<HTMLElement>) => {
    const k = e.key, down = k === 'ArrowDown', up = k === 'ArrowUp';
    if (!(down || up || (menu && (k === 'Home' || k === 'End'))) || e.shiftKey || e.ctrlKey || e.altKey || e.metaKey || !e.isTrusted || !a.went(e.target)) return;
    e.preventDefault();
    const list = items(), i = list.indexOf(e.target as HTMLElement), n = list.length;
    if (!n) { goTo.current = down ? 0 : -1; setMenu(true); }
    else a.focus(list[k === 'Home' ? 0 : k === 'End' ? n - 1 : down ? (i + 1) % n : (i > 0 ? i : n) - 1]!);
  };

  const drag = (e: TargetedPointerEvent<HTMLDivElement>) => {
    const el = ref.current;
    if (!el || !e.isTrusted || e.button !== 0 || !e.isPrimary || onControl(e)) return;
    const zone = e.currentTarget;
    const dx = e.clientX - at.current.left, dy = e.clientY - at.current.top;
    zone.setPointerCapture(e.pointerId);
    zone.classList.add('dragging');
    zone.onpointermove = (ev) => {
      if (!ev.isTrusted || ev.pointerId !== e.pointerId) return;
      if (!zone.hasPointerCapture(e.pointerId)) return end();  // taken out of the page and put back meanwhile (putBack in index.tsx)
      moved.current = { left: ev.clientX - dx, top: ev.clientY - dy };
      put();
      moved.current = at.current;
    };
    // Where the page stops mousedown before keepSelection, Chromium starts a native drag of the page's selection, and its
    // pointercancel ends ours. Only while we hold the pointer: when a reopened bubble removes this element,
    // onlostpointercapture never fires here (measured in Zen and Brave) and the page would lose its own drags for good.
    const noNativeDrag = (ev: Event) => {
      if (zone.hasPointerCapture(e.pointerId)) ev.preventDefault();
      else removeEventListener('dragstart', noNativeDrag, true);
    };
    addEventListener('dragstart', noNativeDrag, true);
    const end = () => {
      removeEventListener('dragstart', noNativeDrag, true);
      zone.onpointermove = zone.onlostpointercapture = null;
      zone.classList.remove('dragging');
    };
    zone.onlostpointercapture = end;  // also fires after pointerup and pointercancel
  };
  // layout, not passive: a passive effect runs after the paint and would close a menu opened by a click in between
  useLayoutEffect(() => { setMenu(false); }, [p.loading]);
  useEffect(() => { if (!copied) return; const id = setTimeout(() => setCopied(false), 1200); return () => clearTimeout(id); }, [copied]);

  return (
    <div
      class="panel" ref={ref} role="dialog" aria-label="Burbuja" data-testid="panel"
      style={{ left: '-9999px', top: '0px' }}
    >
      <div class="bar" onPointerDown={drag} onMouseDown={keepSelection}>
        <span class="grip" aria-hidden="true">{I.grip}</span>
        <select class="from" ref={first} aria-label={t('uiSource')} title={t('uiSource')} data-testid="from" value={p.from} onChange={(e) => { if (e.isTrusted) a.setFrom(e.currentTarget.value); }}>
          <option value="auto">{detected ? t('uiDetected', s.langName(detected)) : t('uiAutoDetect')}</option>
          {s.langs.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
        </select>
        <button class="btn" title={t('uiSwap')} aria-label={t('uiSwap')} data-testid="swap" disabled={!effFrom || p.loading} onClick={press(a, a.swap)}>{I.swap}</button>
        <select aria-label={t('uiTarget')} title={t('uiTarget')} data-testid="to" value={effTo} onChange={(e) => { if (e.isTrusted) a.setTo(e.currentTarget.value); }}>
          {s.langs.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
        </select>
      </div>

      <div class="body" aria-live="polite">
        {import.meta.env.BROWSER !== 'firefox' && p.refused ? <Ask a={a} /> : <>
        {p.loading && <div class="loading"><span class="spinner" />{t('uiLoading')}</div>}
        {!p.loading && r?.ok && (
          <>
            <div class="out" dir="auto" lang={effTo} data-testid="out">{r.text}</div>
            {s.showDict && r.dict && r.dict.length > 0 && (
              <div class="dict" aria-label={t('uiDictionary')} data-testid="dict">
                {r.dict.map((d) => <div class="dict-row" key={d.pos}><span class="dict-pos">{d.pos}</span><span dir="auto">{d.terms.join(', ')}</span></div>)}
              </div>
            )}
            {s.noVoice && <div class="note" role="status" data-testid="no-voice">{t('uiNoVoice')}</div>}
            {effFrom === r.to && <div class="note" data-testid="same">{t('uiSame')}</div>}
            {blocked && <div class="note" data-testid="blocked">{ENGINE_LABEL[blocked.engine]}: {errText('needs_permission')} <button class="link" onClick={press(a, a.settings)}>{t('uiSettings')}</button></div>}
            {spent && <div class="note" data-testid="quota">{ENGINE_LABEL[spent.engine]}: {errText('quota')}{spent.engine !== r.engine && ` ${t('uiInstead', ENGINE_LABEL[r.engine])}`}</div>}
          </>
        )}
        {!p.loading && r && !r.ok && (
          <div data-testid="error">
            <div class="error">{t('uiFailed')}</div>
            <ul class="attempts">
              {r.attempts.filter((x) => x.error && (x.error !== 'not_configured' || r.attempts.length === 1)).map((x) => <li key={x.engine}>{ENGINE_LABEL[x.engine]}: {errText(x.error!)}</li>)}
            </ul>
            <button class="link" onClick={press(a, () => a.useEngine(undefined))}>{t('uiRetry')}</button>
            {(blocked || spent || (r.attempts.length === 1 && r.attempts[0]!.error === 'not_configured')) && <> <button class="link" onClick={press(a, a.settings)}>{t('uiSettings')}</button></>}
          </div>
        )}
        </>}
      </div>

      <div class="foot" onPointerDown={drag} onMouseDown={keepSelection}>
        {r?.ok && (
          <button class="chip" ref={chip} data-testid="engine" title={t('uiEngine', ENGINE_LABEL[r.engine])} aria-haspopup="menu" aria-expanded={menu} onKeyDown={menuKeys} onClick={press(a, () => setMenu(!menu))}>
            {ENGINE_LABEL[r.engine]} <span aria-hidden="true">▾</span>
          </button>
        )}
        {menu && r?.ok && (
          <div class="menu" role="menu" ref={menuRef} onKeyDown={menuKeys}>
            {ENGINE_IDS.filter((id) => p.enginesEnabled.includes(id)).map((id) => (
              <button role="menuitem" key={id} data-engine={id} aria-current={id === r.engine} onClick={press(a, () => { a.focus(chip.current!); setMenu(false); a.useEngine(id); })}>{ENGINE_LABEL[id]}</button>
            ))}
          </div>
        )}
        <span class="spacer" />
        {copied && <span class="toast" role="status">{t('uiCopied')}</span>}
        <button class={`btn${s.speaking ? ' on' : ''}`} title={s.speaking ? t('uiStop') : t('uiListen')} aria-label={s.speaking ? t('uiStop') : t('uiListen')} data-testid="listen" disabled={!r?.ok} onClick={press(a, a.listen)}>{s.speaking ? I.stop : I.speak}</button>
        <button class="btn" title={t('uiCopy')} aria-label={t('uiCopy')} data-testid="copy" disabled={!r?.ok} onClick={press(a, async () => setCopied(await a.copy()))}>{I.copy}</button>
        <button class="btn" title={t('uiSettings')} aria-label={t('uiSettings')} data-testid="settings" onClick={press(a, a.settings)}>{I.gear}</button>
        <button class="btn" title={t('uiClose')} aria-label={t('uiClose')} data-testid="close" onClick={press(a, a.close)}>{I.close}</button>
      </div>
    </div>
  );
}
