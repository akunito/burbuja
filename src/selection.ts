/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { browser } from 'wxt/browser';

export interface Picked {
  text: string;
  /** Viewport rect of the selection (or of the input holding it). */
  rect: { left: number; top: number; right: number; bottom: number };
  /** Where it is: what layerOf() starts from. */
  node: Node;
}

const isTextInput = (el: Element | null): el is HTMLInputElement | HTMLTextAreaElement =>
  !!el && (el.tagName === 'TEXTAREA' || (el.tagName === 'INPUT' && /^(text|search|url|email|tel|)$/i.test((el as HTMLInputElement).type)));

/** Reads the current selection; null when there is nothing usable. `host` = our own UI, never translated. */
export function pickSelection(doc: Document, opts: { ignoreEditable: boolean; maxChars: number; host?: Element | null }): Picked | null {
  const active = doc.activeElement;
  if (isTextInput(active)) {
    // getSelection() is empty for selections inside form fields.
    if (opts.ignoreEditable) return null;
    const { selectionStart: s, selectionEnd: e } = active;
    if (s == null || e == null || s === e) return null;
    const text = active.value.slice(s, e).trim();
    if (!text || text.length > opts.maxChars) return null;
    const r = active.getBoundingClientRect();
    return { text, rect: { left: r.left, top: r.top, right: r.right, bottom: r.bottom }, node: active };
  }
  const sel = selectionOf(doc);
  if (!sel || sel.isCollapsed || sel.rangeCount === 0) return null;
  const anchor = sel.anchorNode;
  const anchorEl = anchor && (anchor.nodeType === 1 ? (anchor as Element) : anchor.parentElement);
  if (opts.host && anchorEl && opts.host.contains(anchorEl)) return null;
  if (opts.ignoreEditable && anchorEl && (anchorEl as HTMLElement).isContentEditable) return null;
  const text = sel.toString().trim();
  if (!text || text.length > opts.maxChars) return null;
  const range = sel.getRangeAt(sel.rangeCount - 1);
  let parts = [range];
  if (opts.host && range.intersectsNode(opts.host)) {
    // Our host is in the page's dialog, maybe in the middle of the text: its box, at the corner of the window, would count.
    const before = range.cloneRange(), after = range.cloneRange();
    before.setEndBefore(opts.host);
    after.setStartAfter(opts.host);
    parts = [before, after].filter((r) => !r.collapsed && r.getClientRects().length);
    if (!parts.length) return null;
  }
  const end = parts[parts.length - 1]!, rects = end.getClientRects();
  const last = rects.length ? rects[rects.length - 1]! : end.getBoundingClientRect();
  const all = parts.map((r) => r.getBoundingClientRect());
  return { text, rect: { left: Math.min(...all.map((r) => r.left)), top: Math.min(...all.map((r) => r.top)), right: last.right, bottom: last.bottom }, node: anchor! };
}

/** Chromium shows a selection inside a shadow root as a collapsed one in front of its host; the root (if open) has the real one. */
function selectionOf(doc: Document): Selection | null {
  let sel = doc.getSelection();
  while (sel?.isCollapsed) {
    const inner = (sel.anchorNode?.childNodes[sel.anchorOffset] as Element | undefined)?.shadowRoot as (ShadowRoot & { getSelection?(): Selection | null }) | null | undefined;
    if (!inner?.getSelection) break;
    sel = inner.getSelection();
  }
  return sel;
}

/** Part of a text that the user edits, also what cannot be edited itself but is in the middle of one. */
const inEditor = (e: Element) => (e as HTMLElement).isContentEditable || isTextInput(e) || !!e.closest('[contenteditable]:not([contenteditable="false" i])');

/** What an open layer of the page matches: nothing under it takes a click. */
export const OPEN = ':modal,:popover-open,:fullscreen';

/** The innermost open dialog, popover or fullscreen element of the page around `n`, also across slots and open shadow roots.
 *  Not one in an editor: our host would become part of the user's text, and be saved with it. The bubble then stays in the page:
 *  behind the popover where they overlap, and out of reach under a modal dialog. */
export function layerOf(n: Node | null | undefined, open = OPEN): Element | undefined {
  while (n && n !== document.documentElement) {
    if (n.nodeType === 1 && (n as Element).matches(open) && !inEditor(n as Element)) return n as Element;
    n = around(n);
  }
}

const around = (n: Node): Node | null => (n as Element).assignedSlot ?? n.parentNode ?? (n as ShadowRoot).host ?? null;

// Pressed, named or hidden by the page together with what is in it; or its content is never shown.
const UNFIT = 'a,button,label,summary,select,textarea,canvas,iframe,object,video,audio,progress,meter,svg,math,[title],[inert],[aria-hidden=true],[role=button],[role=link],[role=option],[role=tab],[role^=menuitem]';

/** The more elements without a place for us, the longer the page stands still. All 10,000 of a list of buttons took 67 ms in Brave
 *  and 180 ms in Zen, when each level looked at all of them again. */
const MAX_LOOKED = 1000;

/**
 * Where our host disturbs the page least inside of `layer`: an element with text and no element in it, the one that `n` is in or the
 * nearest one to it. A child more or less among other elements changes, wherever it is put, which of them the page's `:last-child`,
 * `:first-child`, `:nth-child()`, `:only-child` or `+` mean, and the dialog jumps. At the text that the user selected, because what
 * the page writes again is gone together with our host, and that text least likely while it is being read. First what comes after it:
 * what changes by itself, a counter or a clock, is mostly at the top. `lost`: where that has happened already.
 * undefined: none, or none among the nearest ones.
 */
export function nest(layer: Element, n: Node, lost: { has(e: Element): boolean }): Element | undefined {
  let left = MAX_LOOKED;
  const fits = (e: Element) => {
    if (e.childElementCount || !e.textContent!.trim() || lost.has(e) || e.shadowRoot || e.localName.includes('-')) return false;
    const unfit = e.closest(UNFIT);
    return (!unfit || unfit.contains(layer)) && !inEditor(e) && (e as HTMLElement).checkVisibility();
  };
  /** The first or the last one in the tree of `e`. */
  const within = (e: Element, last: boolean): Element | undefined => {
    if (--left < 0) return;
    if (fits(e)) return e;
    for (let c = last ? e.lastElementChild : e.firstElementChild; c && left > 0; c = last ? c.previousElementSibling : c.nextElementSibling) {
      const found = within(c, last);
      if (found) return found;
    }
  };
  if (n.nodeType === 1) {
    const found = within(n as Element, false);
    if (found) return found;
  }
  for (let at: Node | null = n; at && at !== layer && left > 0;) {
    let before = (at as Element).previousElementSibling, after = (at as Element).nextElementSibling;
    while ((before || after) && left > 0) {
      const found = (after && within(after, false)) ?? (before && within(before, true));
      if (found) return found;
      before = before?.previousElementSibling ?? null;
      after = after?.nextElementSibling ?? null;
    }
    at = around(at);
    if (at?.nodeType === 1 && fits(at as Element)) return at as Element;
  }
}

/** The modal dialog with the focus. Ctrl+A in it gives a selection that starts at <body>, outside of it (measured in Zen; the text is
 *  only that of the dialog, the rest of the page is inert). */
export const focusedModal = (): Element | undefined => layerOf(focused(), ':modal');

/** The element with the focus, also in open shadow roots. */
export function focused(): Element | null {
  let a = document.activeElement;
  while (a?.shadowRoot?.activeElement) a = a.shadowRoot.activeElement;
  return a;
}

/** The frame that the focus of this document is in, also one inside of a closed shadow root: extensions may look into those. */
export function focusInFrame(): Element | undefined {
  let a = document.activeElement;
  for (let r; a && (r = openOrClosed(a)?.activeElement); ) a = r;
  return a && /^(?:i?frame|object|embed)$/.test(a.localName) ? a : undefined;
}
const openOrClosed = (e: Element): ShadowRoot | null | undefined => {
  if (import.meta.env.BROWSER === 'firefox') return (e as Element & { openOrClosedShadowRoot: ShadowRoot | null }).openOrClosedShadowRoot;
  try {
    return e instanceof HTMLElement ? (browser as { dom?: { openOrClosedShadowRoot(e: Element): ShadowRoot | null } }).dom?.openOrClosedShadowRoot(e) : null;
  } catch { return null; }  // the add-on was updated under an open page: it throws there, in the middle of a key or press that is to close the bubble
};

/** The host whose exclusion counts here. about:blank and srcdoc frames have no hostname, but the origin of the page that made
 *  them. In a sandbox they have not even that: neither browser runs content scripts there (measured in Zen and Brave). */
export function pageHost(): string {
  if (location.protocol !== 'about:') return location.hostname;
  try { return new URL(self.origin).hostname; } catch { return ''; }
}

export function hostExcluded(host: string, excluded: readonly string[]): boolean {
  if (host.endsWith('.')) host = host.slice(0, -1);  // the same site, and the list has it without
  for (const e of excluded) {
    const x = e.trim().toLowerCase();
    if (x && (host === x || host.endsWith(`.${x}`))) return true;
  }
  return false;
}

/** Fixed-position placement for a box of size w×h near `r`: below, else above, clamped to the viewport. */
export function place(r: Picked['rect'], w: number, h: number, vw: number, vh: number, gap = 8, margin = 8): { left: number; top: number } {
  let top = r.bottom + gap;
  if (top + h > vh - margin && r.top - gap - h >= margin) top = r.top - gap - h;
  return clampBox(r.left, top, w, h, vw, vh, margin);
}

/** Nearest position that keeps a w×h box inside the viewport; a box that does not fit sticks to the top left margin. */
export function clampBox(left: number, top: number, w: number, h: number, vw: number, vh: number, margin = 8): { left: number; top: number } {
  return { left: Math.max(margin, Math.min(left, vw - margin - w)), top: Math.max(margin, Math.min(top, vh - margin - h)) };
}

/** In viewport px. */
export interface Box { left: number; top: number; right: number; bottom: number }

/** The point is in one of `boxes`. A finger is taken for the control next to it. */
export function inBoxes(boxes: readonly Box[], x: number, y: number, pointer: string): boolean {
  const m = pointer === 'touch' ? 12 : 1;
  for (const b of boxes) if (x >= b.left - m && x <= b.right + m && y >= b.top - m && y <= b.bottom + m) return true;
  return false;
}

/** Our `left`/`top` px in viewport px: where they start and their size (0, 0, 1 unless <html> has a transform or a zoom), and
 *  the viewport's size without its scrollbars, which innerWidth/innerHeight include and which are painted over us. */
export interface Frame { x: number; y: number; k: number; vw: number; vh: number }

/** `host` is 100 px wide at left 0, top 0 (bubble.css). scrollingElement: its client size is the viewport's in quirks mode too. */
export function frame(host: Element): Frame {
  const r = host.getBoundingClientRect(), v = document.scrollingElement;
  return { x: r.left, y: r.top, k: r.width / 100 || 1, vw: v?.clientWidth || innerWidth, vh: v?.clientHeight || innerHeight };
}
