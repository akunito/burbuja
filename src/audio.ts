/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { fromBase64 } from './tts';

let ctx: AudioContext | undefined;
let current: AudioBufferSourceNode | undefined;
let token = 0;
let heard = false;
/** Ends speakFallback(), whose utterance may get no event any more. */
let dropWait: (() => void) | undefined;

/** Was there any sound since the press of Listen (primeAudio)? */
export const wasHeard = (): boolean => heard;

export function stopAudio(): void {
  token++;
  try { current?.stop(); } catch { /* already stopped */ }
  current = undefined;
  dropWait?.();
  dropWait = undefined;
  if (typeof speechSynthesis !== 'undefined') speechSynthesis.cancel();
}

/**
 * Plays MP3 chunks through Web Audio: no URL is loaded, so the page's CSP media-src cannot block it
 * (blob: URLs in <audio> can be). Resolves when playback ends or is stopped.
 */
/**
 * Must run synchronously inside the click handler, before any await: autoplay policy only lets an
 * AudioContext start under user activation, and a resume() issued later can stay pending forever.
 */
export function primeAudio(): void {
  heard = false;
  try {
    ctx ??= new AudioContext();
    if (ctx.state === 'suspended') void ctx.resume();
  } catch { /* no Web Audio: speechSynthesis fallback */ }
}

export async function playChunks(chunks: (ArrayBuffer | string)[]): Promise<void> {
  stopAudio();
  const my = ++token;
  ctx ??= new AudioContext();
  if (ctx.state !== 'running') {
    const started = await Promise.race([ctx.resume().then(() => true), new Promise<false>((r) => setTimeout(() => r(false), 2000))]);
    if (!started) throw new DOMException('audio context did not start', 'NotAllowedError');
  }
  for (const c of chunks) {
    if (my !== token) return;
    const buf = await ctx.decodeAudioData(typeof c === 'string' ? fromBase64(c) : c.slice(0));
    if (my !== token) return;
    await new Promise<void>((resolve) => {
      const src = ctx!.createBufferSource();
      src.buffer = buf;
      src.connect(ctx!.destination);
      src.onended = () => resolve();
      current = src;
      src.start();
      heard = true;
    });
  }
}

// Without a voice Zen 1.27.1b (Linux, no speech service) ends the first utterance with an error and leaves every later one
// pending for ever, without any event (measured 2026-12-26).
/** No voice at all: they may still be loading. */
const NO_VOICE_MS = 5_000;
/** There are voices, but ours has not begun: an online one may need this long. */
const NO_START_MS = 10_000;
const LOOK_MS = 500;

/** The browser's own voice. false: it has none, it failed, or stopAudio() ended it. */
export function speakFallback(text: string, lang: string): Promise<boolean> {
  stopAudio();
  return new Promise((resolve) => {
    if (typeof speechSynthesis === 'undefined') return resolve(false);
    let none = !speechSynthesis.getVoices().length;
    let quiet = 0;
    const loaded = () => { if (none && speechSynthesis.getVoices().length) { none = false; quiet = 0; } };
    const timer = setInterval(() => {
      // Firefox: another page speaks and ours is in the queue behind it. Chrome's `speaking` may be our own that has not begun
      // (no voice in the tests to measure it), so there one that waits for another page is cut after NO_START_MS.
      if (import.meta.env.BROWSER === 'firefox' && speechSynthesis.speaking) quiet = 0;
      else if ((quiet += LOOK_MS) >= (none ? NO_VOICE_MS : NO_START_MS)) stopAudio();
    }, LOOK_MS);
    const waited = () => { clearInterval(timer); speechSynthesis.removeEventListener('voiceschanged', loaded); };
    const end = (spoken: boolean) => { waited(); resolve(spoken); };
    dropWait = () => end(false);
    speechSynthesis.addEventListener('voiceschanged', loaded);
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang;
    u.onstart = u.onboundary = () => { heard = true; waited(); };
    u.onend = () => { heard = true; end(true); };
    u.onerror = () => end(false);
    speechSynthesis.speak(u);
  });
}
