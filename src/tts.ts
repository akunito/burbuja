/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/.
 *
 * Endpoint and client id as used by TWP – Translate Web Pages, src/background/textToSpeech.js,
 * MPL-2.0, https://github.com/FilipePS/Traduzir-paginas-web commit 50a92116. */

import { charCost, chunk } from './engines/chunk';

// Measured 2026-10-24: q of 200 chars → 200, 260 → 400 (limit counts characters, CJK included).
const TTS_BUDGET = 200;
// client=gtx, as for translations. dict-chrome-ex, used until 0.2.0, is the id of Google's own dictionary extension. Compared
// 2026-12-23 (es, ja, de with 200 characters): the same status, format, bitrate and number of samples.

/** In one reply; the content script asks for a longer text in parts. About four minutes of speech in 15 to 20 requests. */
export const MAX_TTS_CHARS = 3000;

export async function fetchTts(text: string, lang: string, signal: AbortSignal): Promise<ArrayBuffer[] | null> {
  const pieces = chunk(text.slice(0, MAX_TTS_CHARS), TTS_BUDGET, charCost);
  const tl = encodeURIComponent(lang);
  const out: ArrayBuffer[] = [];
  for (const p of pieces) {
    const q = p.trim();
    if (!q) continue;
    const sound = await piece(`https://translate.google.com/translate_tts?ie=UTF-8&client=gtx&tl=${tl}&q=${encodeURIComponent(q)}`, signal);
    if (!sound) return null;
    out.push(sound);
  }
  return out.length ? out : null;
}

/**
 * Tried once more when the connection fails; an answer that is no sound is final. Zen 1.27.1b now and then fails a request at once
 * (NS_ERROR_UNKNOWN_HOST after 1 ms, nothing sent), and the whole voice was lost for it. Measured 2026-12-26, 26 times in about
 * 7,800 requests: a second try without a pause worked each of the 11 times, so there is none.
 */
async function piece(url: string, signal: AbortSignal): Promise<ArrayBuffer | null> {
  for (let again = false; ; again = true) {
    try {
      const res = await fetch(url, { signal, credentials: 'omit', cache: 'no-store' });  // the URL holds the text: never into the disk cache
      return res.ok ? await res.arrayBuffer() : null;
    } catch {
      if (again || signal.aborted) return null;
    }
  }
}

export function toBase64(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000) as unknown as number[]);
  return btoa(s);
}

export function fromBase64(b64: string): ArrayBuffer {
  const s = atob(b64);
  const bytes = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) bytes[i] = s.charCodeAt(i);
  return bytes.buffer;
}
