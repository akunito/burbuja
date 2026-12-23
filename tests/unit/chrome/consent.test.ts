import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import background from '../../../entrypoints/background';
import { type Call, mockFetch } from '../helpers';

const SELF = 'chrome-extension://abc';
const PAGE = { tab: { id: 1 }, frameId: 0, url: 'https://example.com/' };
const TRANSLATE = { type: 'translate', id: 1, text: 'Hello there', from: 'en', to: 'es' };
const TTS = { type: 'tts', text: 'Hola', lang: 'es' };
const REFUSED = { ok: false, needsConsent: true };

let onMessage: (m: unknown, sender: unknown, reply: (r: unknown) => void) => unknown;
let calls: Call[];

/** A service worker start; storage stays as it is. */
function start(): void {
  vi.spyOn(fakeBrowser.runtime.onMessage, 'addListener').mockImplementation((l) => { onMessage = l as unknown as typeof onMessage; });
  void background.main();
}
const ask = (m: object, sender: object = PAGE): Promise<unknown> => new Promise((res) => onMessage(m, sender, res));
const stored = async () => (await fakeBrowser.storage.local.get('consent')).consent;

beforeEach(() => {
  fakeBrowser.reset();
  Object.assign(fakeBrowser, { commands: { onCommand: { addListener() {} } } });
  Object.assign(fakeBrowser.runtime, { getURL: (p: string) => SELF + p });
  Object.assign(fakeBrowser.storage.local, { setAccessLevel: async () => {} });
  calls = mockFetch(() => [200, '{"translation":"Hola"}']);
});

describe('consent (Chrome build)', () => {
  it('refuses whatever a page asks for, in every form, and sends nothing', async () => {
    start();
    for (const m of [TRANSLATE, { ...TRANSLATE, from: 'auto', to: 'fr' }, { ...TRANSLATE, engine: 'bing' }, TTS]) expect(await ask(m)).toMatchObject(REFUSED);
    // frames without an address of their own, and a sender that says nothing about itself
    for (const url of ['about:blank', 'about:srcdoc', `https://example.com/${SELF}/`, undefined]) expect(await ask(TRANSLATE, { ...PAGE, url })).toMatchObject(REFUSED);
    expect(calls).toEqual([]);
    expect(await stored()).toBeUndefined();
  });
  it('Test in the options needs no consent, also when the page is open in a tab', async () => {
    start();
    expect(await ask(TRANSLATE, { ...PAGE, url: `${SELF}/options.html` })).toMatchObject({ ok: true });
    expect(await ask(TRANSLATE)).toMatchObject(REFUSED); // and gives none
  });
  it('the button allows every page from then on, also after a restart of the worker', async () => {
    start();
    expect(await ask(TRANSLATE)).toMatchObject(REFUSED);
    await ask({ type: 'consent' });
    expect(await stored()).toBe(1);
    expect(await ask(TRANSLATE)).toMatchObject({ ok: true });
    expect(await ask(TTS, { ...PAGE, tab: { id: 2 } })).toMatchObject({ ok: true });
    start();
    expect(await ask(TRANSLATE)).toMatchObject({ ok: true });
  });
  it('a value it does not know is no consent', async () => {
    await fakeBrowser.storage.local.set({ consent: true });
    start();
    expect(await ask(TRANSLATE)).toMatchObject(REFUSED);
  });
  it('sends nothing while the consent cannot be read, and reads it again for the next request', async () => {
    await fakeBrowser.storage.local.set({ consent: 1 });
    const get = vi.spyOn(fakeBrowser.storage.local, 'get').mockRejectedValue(new Error('x'));
    start();
    expect(await ask(TRANSLATE)).toMatchObject({ ok: false });
    expect(await ask(TTS)).toMatchObject({ ok: false });
    expect(calls).toEqual([]);
    get.mockRestore();
    expect(await ask(TRANSLATE)).toMatchObject({ ok: true });
  });
  it('a consent given while the first read is pending wins over it', async () => {
    const replies: ((r: object) => void)[] = [];
    const get = vi.spyOn(fakeBrowser.storage.local, 'get').mockImplementation(() => new Promise((r) => { replies.push(r); }));
    start();
    const answer = ask(TRANSLATE);
    await ask({ type: 'consent' });
    get.mockRestore();
    const timer = setInterval(() => { for (const r of replies.splice(0)) r({}); });
    expect(await answer).toMatchObject({ ok: true });
    expect(await ask(TRANSLATE)).toMatchObject({ ok: true });
    clearInterval(timer);
  });
  it('a consent that cannot be stored still counts until the worker stops', async () => {
    const set = vi.spyOn(fakeBrowser.storage.local, 'set').mockRejectedValue(new Error('x'));
    start();
    await ask({ type: 'consent' });
    expect(await ask(TRANSLATE)).toMatchObject({ ok: true });
    set.mockRestore();
    start();
    expect(await ask(TRANSLATE)).toMatchObject(REFUSED);
  });
  it('a consent removed from storage is gone at once', async () => {
    await fakeBrowser.storage.local.set({ consent: 1 });
    start();
    expect(await ask(TRANSLATE)).toMatchObject({ ok: true });
    await fakeBrowser.storage.local.remove('consent');
    expect(await ask(TRANSLATE)).toMatchObject(REFUSED);
  });
});

describe('incognito (Chrome build)', () => {
  it('neither fills nor reads the cache of the worker', async () => {
    await fakeBrowser.storage.local.set({ consent: 1 });
    start();
    const incognito = { ...PAGE, tab: { id: 1, incognito: true } };
    await ask(TRANSLATE, incognito);
    await ask(TRANSLATE, incognito);
    expect(calls.length).toBe(2);
    await ask(TRANSLATE);
    expect(calls.length).toBe(3); // nothing left over from the incognito window
    await ask(TRANSLATE);
    expect(calls.length).toBe(3); // the cache works otherwise
    await ask(TRANSLATE, incognito);
    expect(calls.length).toBe(4);
  });
});

describe('the question asked again in the options page (Chrome build)', () => {
  it('opens it while there is no consent, and only then', async () => {
    const create = vi.fn(async () => ({}));
    Object.assign(fakeBrowser.tabs, { create });
    start();
    expect(await ask({ type: 'askConsent' })).toBe(false);
    expect(create.mock.calls).toEqual([[{ url: `${SELF}/options.html#consent`, openerTabId: 1 }]]);
    expect(await ask(TRANSLATE)).toMatchObject(REFUSED);
    await ask({ type: 'consent' });
    expect(await ask({ type: 'askConsent' })).toBe(true);
    expect(create).toHaveBeenCalledTimes(1);
  });
});
