/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { browser } from 'wxt/browser';

/** Is the browser's switch for pages from the disk (file:) on? undefined: it has none or does not say. No extension can ask for it.
 *  Not permissions.contains({ origins: ['file:///*'] }): Zen 1.27.1b says true with the switch off (measured). */
export async function fileAccess(): Promise<boolean | undefined> {
  // Firefox before 153 has no switch, files work with the access to all sites, and the call says false all the same (MDN).
  // From the user agent, because Zen gives its own version elsewhere.
  if (import.meta.env.BROWSER === 'firefox' && !(Number(/ Firefox\/(\d+)/.exec(navigator.userAgent)?.[1]) >= 153)) return undefined;
  try {
    const on: unknown = await browser.extension.isAllowedFileSchemeAccess();
    return typeof on === 'boolean' ? on : undefined;
  } catch {
    return undefined;
  }
}
