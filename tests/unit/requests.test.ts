import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { primeAudio, speakFallback, stopAudio, wasHeard } from '../../src/audio';
import { bing } from '../../src/engines/bing';
import { makeDeepL } from '../../src/engines/deepl';
import { googleGtx, googlePa } from '../../src/engines/google';
import { fetchTts } from '../../src/tts';
import { mockFetch, signal, speech } from './helpers';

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

describe('fetchTts, when a request fails', () => {
  const sound = () => new Response(new Uint8Array(3));
  /** One entry for each request, the last one for all that follow. */
  const answers = (...a: (() => Response)[]) => { const f = vi.fn(async () => (a.length > 1 ? a.shift()! : a[0]!)()); vi.stubGlobal('fetch', f); return f; };
  const lost = () => { throw new TypeError('NetworkError when attempting to fetch resource.'); };
  const get = (text = 'Hola') => fetchTts(text, 'es', signal());
  it('asks once more, for this piece only', async () => {
    const f = answers(sound, lost, sound);
    expect((await get('Hola. '.repeat(90)))?.length).toBe(3);
    expect(f).toHaveBeenCalledTimes(4);
  });
  it('gives up after the second failure', async () => {
    const f = answers(lost);
    expect(await get('Hola. '.repeat(90))).toBeNull();
    expect(f).toHaveBeenCalledTimes(2);
  });
  it('an HTTP error is an answer: not asked again', async () => {
    const f = answers(() => new Response('', { status: 503 }));
    expect(await get()).toBeNull();
    expect(f).toHaveBeenCalledTimes(1);
  });
  it('cancelled: not asked again', async () => {
    const ac = new AbortController();
    const f = answers(() => { ac.abort(); return lost(); });
    expect(await fetchTts('Hola', 'es', ac.signal)).toBeNull();
    expect(f).toHaveBeenCalledTimes(1);
  });
});

describe('speakFallback', () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => { stopAudio(); vi.useRealTimers(); });
  const ms = (n: number) => vi.advanceTimersByTimeAsync(n);
  it.each([[0, 5_000], [1, 10_000]])('%i voices and no event at all: ends after %i ms', async (voices, limit) => {
    const b = speech(voices);
    const r = b.speak();
    await ms(limit - 1);
    expect(r.got).toBeUndefined();
    await ms(1);
    expect(r.got).toBe(false);
    expect(b.cancel).toHaveBeenCalledTimes(1);
    expect(wasHeard()).toBe(false);
  });
  it('voices that load late: 10 s from then on, however often the list changes', async () => {
    const b = speech(0);
    const r = b.speak();
    await ms(2_500);
    b.load(1);
    await ms(6_000);
    b.load(2);
    await ms(3_999);
    expect(r.got).toBeUndefined();
    await ms(1);
    expect(r.got).toBe(false);
  });
  it('waits while another page speaks, and 10 s more', async () => {
    const b = speech(1);
    const r = b.speak();
    b.synth.speaking = true;
    await ms(60_000);
    b.synth.speaking = false;
    await ms(9_999);
    expect(r.got).toBeUndefined();
    await ms(1);
    expect(r.got).toBe(false);
  });
  it.each(['onstart', 'onboundary'] as const)('%s: it has begun and is not cut off', async (event) => {
    const b = speech(1);
    const r = b.speak();
    b.said[0]![event]();
    await ms(300_000);
    expect(r.got).toBeUndefined();
    b.said[0]!.onend();
    await ms(0);
    expect(r.got).toBe(true);
  });
  it('knows a voice that breaks off from one that never came, for all parts since the press', async () => {
    const b = speech(1);
    primeAudio();
    b.speak();
    b.said[0]!.onstart();
    await ms(30_000);
    b.said[0]!.onerror();
    await ms(0);
    expect(wasHeard()).toBe(true);
    b.speak('part 2');
    b.said[1]!.onerror();
    await ms(0);
    expect(wasHeard()).toBe(true);
    primeAudio();
    const r = b.speak();
    b.said[2]!.onerror();
    await ms(0);
    expect([r.got, wasHeard()]).toEqual([false, false]);
  });
  it('stopped while it waits: ends at once, and does not cancel the next one later', async () => {
    const b = speech(0);
    const old = b.speak();
    await ms(1_000);
    stopAudio();
    await ms(0);
    expect(old.got).toBe(false);
    const r = b.speak('Adiós');
    expect(b.listeners()).toBe(1);
    b.said[1]!.onstart();
    await ms(20_000);
    expect(b.cancel).not.toHaveBeenCalled();
    expect(r.got).toBeUndefined();
  });
  it.each(['start', 'end', 'error', 'stop', 'time'])('no listener and no timer is left after: %s', async (how) => {
    const b = speech(0);
    b.speak();
    expect([b.listeners(), vi.getTimerCount()]).toEqual([1, 1]);
    if (how === 'stop') stopAudio();
    else if (how === 'time') await ms(5_000);
    else b.said[0]![`on${how as 'start' | 'end' | 'error'}`]();
    expect([b.listeners(), vi.getTimerCount()]).toEqual([0, 0]);
  });
  it('gives the voice of the browser the text and its language', () => {
    const b = speech(1);
    b.speak('Hola');
    expect(b.said.map((u) => [u.text, u.lang])).toEqual([['Hola', 'es']]);
  });
});
