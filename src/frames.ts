/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/** `run` at the next frame, however often `ask` is called until then. */
export function oncePerFrame(run: () => void): { ask: () => void; cancel: () => void } {
  let due = 0;
  const now = () => { due = 0; run(); };
  return { ask: () => { due ||= requestAnimationFrame(now); }, cancel: () => { cancelAnimationFrame(due); due = 0; } };
}
