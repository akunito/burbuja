/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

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
  let range = sel.getRangeAt(sel.rangeCount - 1);
  if (opts.host && range.intersectsNode(opts.host)) {
    // Our host is in the page's dialog, after the text, and the selection runs to the end of it: the boxes of the bubble would count.
    range = range.cloneRange();
    range.setEndBefore(opts.host);
  }
  const rects = range.getClientRects();
  const last = rects.length ? rects[rects.length - 1]! : range.getBoundingClientRect();
  const all = range.getBoundingClientRect();
  return { text, rect: { left: all.left, top: all.top, right: last.right, bottom: last.bottom }, node: anchor! };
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

/** The innermost open dialog, popover or fullscreen element of the page around `n`, also across slots and open shadow roots.
 *  Not one that is being edited: our host would become part of the user's text. */
export function layerOf(n: Node | null | undefined, open = ':modal,:popover-open,:fullscreen'): Element | undefined {
  while (n && n !== document.documentElement) {
    if (n.nodeType === 1 && (n as Element).matches(open) && !(n as HTMLElement).isContentEditable && !isTextInput(n as Element)) return n as Element;
    n = (n as Element).assignedSlot ?? n.parentNode ?? (n as ShadowRoot).host;
  }
}

/** The modal dialog with the focus. Ctrl+A in it gives a selection that starts at <body>, outside of it (measured in Zen; the text is
 *  only that of the dialog, the rest of the page is inert). */
export function focusedModal(): Element | undefined {
  let a = document.activeElement;
  while (a?.shadowRoot?.activeElement) a = a.shadowRoot.activeElement;
  return layerOf(a, ':modal');
}

export function hostExcluded(host: string, excluded: readonly string[]): boolean {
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

/** Our `left`/`top` px in viewport px: where they start and their size (0, 0, 1 unless <html> has a transform or a zoom), and
 *  the viewport's size without its scrollbars, which innerWidth/innerHeight include and which are painted over us. */
export interface Frame { x: number; y: number; k: number; vw: number; vh: number }

/** `host` is 100 px wide at left 0, top 0 (bubble.css). scrollingElement: its client size is the viewport's in quirks mode too. */
export function frame(host: Element): Frame {
  const r = host.getBoundingClientRect(), v = document.scrollingElement;
  return { x: r.left, y: r.top, k: r.width / 100 || 1, vw: v?.clientWidth || innerWidth, vh: v?.clientHeight || innerHeight };
}
