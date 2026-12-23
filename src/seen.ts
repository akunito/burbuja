/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { browser } from 'wxt/browser';

const SEEN_MS = 500;

/** What trackVisibility leaves out (measured in Brave 159: a transparent mask on <html>, isVisible stays true): a mask on what
 *  is around the bubble, or a place for one that we cannot see, a shadow root of the page with our host in its slot. */
function masked(el: Element): boolean {
  for (let n = (el.getRootNode() as ShadowRoot).host?.parentElement; n; n = n.parentElement) {
    const s = getComputedStyle(n);
    if (s.maskImage !== 'none' || s.getPropertyValue('-webkit-mask-box-image-source') !== 'none' || browser.dom.openOrClosedShadowRoot(n)) return true;
  }
  return false;
}

/**
 * Chrome build: has the user really had `el` in view? A page cannot reach into the bubble, but it can move its host into a
 * transparent wrapper or paint over it, and get a click on a button that nobody sees. trackVisibility makes the browser itself
 * check that nothing covers, fades, filters or distorts the element, in the frames around it too.
 * true: whole and visible for half a second. undefined: too early to tell, the click may have been meant for what was there
 * before. false: not visible, which also happens on honest pages with a filter or an opacity of their own.
 */
export function watchSeen(el: Element): { seen(): boolean | undefined; stop(): void } {
  const start = performance.now();
  let since: number | undefined;
  const io = new IntersectionObserver((entries) => {
    const e = entries[entries.length - 1]! as IntersectionObserverEntry & { isVisible?: boolean };
    since = e.isVisible && e.intersectionRatio >= 0.95 ? since ?? performance.now() : undefined;
    if (import.meta.env.WXT_E2E === '1') document.documentElement.dataset.burbujaVisible = `${e.isVisible} ${e.intersectionRatio}`;
  }, { threshold: [0, 0.95], trackVisibility: true, delay: 100 } as IntersectionObserverInit);
  if (import.meta.env.WXT_E2E === '1') delete document.documentElement.dataset.burbujaVisible;
  io.observe(el);
  // a mask that is there until just before the click, too
  let mask = -Infinity;
  const look = () => { if (masked(el)) mask = performance.now(); };
  const timer = setInterval(look, 100);
  return {
    seen() {
      look();
      const now = performance.now();
      if (now - mask < SEEN_MS) return false;
      return since !== undefined ? now - since >= SEEN_MS || undefined : now - start < 2 * SEEN_MS ? undefined : false;
    },
    stop() { io.disconnect(); clearInterval(timer); },
  };
}
