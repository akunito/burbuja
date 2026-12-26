import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import background from '../../../entrypoints/background';
import type { ChainResult } from '../../../src/engines/chain';
import { type Call, mockFetch } from '../helpers';

const HOUR = 3_600_000;
let onMessage: (m: unknown, sender: unknown, reply: (r: unknown) => void) => unknown;
let calls: Call[];

/** A service worker start: its memory is new, storage stays, and the worker before it hears nothing more. */
function start(): void {
  fakeBrowser.storage.onChanged.removeAllListeners();
  vi.spyOn(fakeBrowser.runtime.onMessage, 'addListener').mockImplementation((l) => { onMessage = l as unknown as typeof onMessage; });
  void background.main();
}
let n = 0;
const by = async (more: object = {}): Promise<unknown> => {
  const r = await new Promise<ChainResult>((res) => onMessage({ type: 'translate', id: 1, text: `Hello ${n++}`, from: 'en', to: 'es', ...more }, { tab: { id: 1 }, frameId: 0, url: 'https://example.com/' }, res as never));
  return r.ok && r.engine;
};
const deepl = () => calls.filter((c) => c.url.includes('deepl')).length;
const session = () => fakeBrowser.storage.session.get(null) as Promise<Record<string, { until: number }>>;
const engines = (...on: string[]) => fakeBrowser.storage.sync.set({ settings: { engines: ['deepl', 'google', 'google-gtx', 'bing'].map((id) => ({ id, enabled: on.includes(id) })) } });

beforeEach(async () => {
  vi.restoreAllMocks();
  fakeBrowser.reset();
  Object.assign(fakeBrowser, { commands: { onCommand: { addListener() {} } } });
  Object.assign(fakeBrowser.runtime, { getURL: (p: string) => `chrome-extension://abc${p}` });
  Object.assign(fakeBrowser.storage.local, { setAccessLevel: async () => {} });
  await fakeBrowser.storage.local.set({ consent: 1, deeplKey: 'old:fx' });
  await engines('deepl', 'google');
  calls = mockFetch((url, init) => (!url.includes('deepl') ? [200, '{"translation":"Hola"}'] : JSON.stringify(init!.headers).includes('old') ? [456, ''] : [200, '{"translations":[{"text":"DeepL"}]}']));
  start();
  expect(await by()).toBe('google');
  expect(deepl()).toBe(1);
  await vi.waitFor(async () => expect(Object.keys(await session())).toEqual(['deeplPause']));
});

describe('the pause of a DeepL key without quota (Chrome build)', () => {
  it('outlives the worker, for the hour and no longer', async () => {
    start();
    expect(await by()).toBe('google');
    start();
    expect(await by()).toBe('google');
    expect(deepl()).toBe(1);
    const now = Date.now();
    vi.spyOn(Date, 'now').mockReturnValue(now + HOUR + 1);
    start();
    await engines('google');
    await vi.waitFor(async () => expect(await session()).toEqual({}));  // the hour is over: nothing of it stays, also if DeepL is not asked
    await engines('deepl', 'google');
    await by();
    expect(deepl()).toBe(2);
  });
  it('holds neither the key nor the text', async () => {
    expect(JSON.stringify(await session())).not.toMatch(/old|Hello/);
  });
  it('a key changed while no worker runs is asked at once', async () => {
    fakeBrowser.storage.onChanged.removeAllListeners();
    await fakeBrowser.storage.local.set({ deeplKey: 'new:fx' });
    start();
    expect(await by()).toBe('deepl');
  });
  it('a key changed while the worker runs: the next worker does not find the old pause', async () => {
    await fakeBrowser.storage.local.set({ deeplKey: 'new:fx' });
    expect(await by()).toBe('deepl');
    await vi.waitFor(async () => expect(await session()).toEqual({}));
    start();
    expect(await by()).toBe('deepl');
  });
  it('a 429 meanwhile leaves the stored hour as it is, and is not stored itself', async () => {
    const before = await session();
    calls = mockFetch((url) => (url.includes('deepl') ? [429, ''] : [200, '{"translation":"Hola"}']));
    expect(await by({ engine: 'deepl' })).toBe(false);
    expect(deepl()).toBe(1);
    start();
    expect(await by()).toBe('google');
    expect(deepl()).toBe(1);
    expect(await session()).toEqual(before);
    await fakeBrowser.storage.local.set({ deeplKey: 'new:fx' });
    expect(await by()).toBe('google');
    expect(deepl()).toBe(2);
    expect(await session()).toEqual({});
  });
  it('a pause that ends because DeepL answers is over for the next worker too', async () => {
    calls = mockFetch((url) => [200, url.includes('deepl') ? '{"translations":[{"text":"DeepL"}]}' : '{"translation":"Hola"}']);
    expect(await by()).toBe('google');
    expect(await by({ engine: 'deepl' })).toBe('deepl');
    await vi.waitFor(async () => expect(await session()).toEqual({}));
    start();
    expect(await by()).toBe('deepl');
  });
  it('stored before the clock was set back, it does not count', async () => {
    const now = Date.now();
    vi.spyOn(Date, 'now').mockReturnValue(now - 24 * HOUR);
    start();
    await vi.waitFor(async () => expect(await session()).toEqual({}));
    await by();
    expect(deepl()).toBe(2);
  });
  it('is waited for before DeepL would get a text, and by nobody who has DeepL switched off', async () => {
    let read = () => {};
    const get = fakeBrowser.storage.session.get.bind(fakeBrowser.storage.session);
    vi.spyOn(fakeBrowser.storage.session, 'get').mockImplementation(((k: string) => new Promise<void>((r) => { read = r; }).then(() => get(k))) as never);
    start();
    const waits = by();
    await new Promise((r) => setTimeout(r, 30));
    expect(calls.length).toBe(1 + 1);
    read();
    expect(await waits).toBe('google');
    expect(deepl()).toBe(1);
    await engines('google');
    start();
    expect(await by()).toBe('google');
  });
});
