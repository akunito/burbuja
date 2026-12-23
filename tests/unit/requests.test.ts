import { afterEach, describe, expect, it, vi } from 'vitest';
import { speakFallback } from '../../src/audio';
import { bing } from '../../src/engines/bing';
import { makeDeepL } from '../../src/engines/deepl';
import { googleGtx, googlePa } from '../../src/engines/google';
import { fetchTts } from '../../src/tts';
import { mockFetch, signal } from './helpers';

afterEach(() => vi.unstubAllGlobals());

describe('every request', () => {
  const req = { text: 'Hello there', from: 'auto', to: 'es' };
  it.each([
    ['google', () => googlePa.translate(req, signal())], ['google-gtx', () => googleGtx.translate(req, signal())],
    ['bing', () => bing.translate(req, signal())], ['deepl', () => makeDeepL(() => 'k:fx').translate(req, signal())],
    ['listen', () => fetchTts('Hola. '.repeat(60), 'es', signal())],
  ] as const)('%s: no cookies, nothing in the disk cache', async (_name, ask) => {
    const calls = mockFetch(() => [200, '{}']);
    await ask().catch(() => {}); // '{}' is no answer for the engines
    expect(calls.length).toBeGreaterThan(0);
    for (const c of calls) expect(c.init).toMatchObject({ credentials: 'omit', cache: 'no-store' });
  });
});

describe('speakFallback', () => {
  it('gives the voice of the browser the text and its language, and ends when it does', async () => {
    const spoken: { text: string; lang: string; onend: () => void }[] = [];
    vi.stubGlobal('SpeechSynthesisUtterance', class { lang = ''; constructor(public text: string) {} });
    vi.stubGlobal('speechSynthesis', { cancel() {}, speak: (u: (typeof spoken)[number]) => spoken.push(u) });
    let ended = false;
    const p = speakFallback('Hola', 'es').then(() => { ended = true; });
    await Promise.resolve();
    expect([spoken.length, spoken[0]?.text, spoken[0]?.lang, ended]).toEqual([1, 'Hola', 'es', false]);
    spoken[0]!.onend();
    await p;
  });
});
