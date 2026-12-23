import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import background from '../../../entrypoints/background';
import { type Call, mockFetch } from '../helpers';

const SELF = 'chrome-extension://abc';
const OURS = { tab: { id: 9 }, frameId: 0, url: `${SELF}/options.html#consent-1-0` };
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
  it('no page and no content script can give the consent', async () => {
    start();
    for (const url of ['https://example.com/', `https://example.com/${SELF}/options.html`, 'about:blank', undefined]) {
      const reply = vi.fn();
      expect(onMessage({ type: 'consent' }, { ...PAGE, url }, reply)).toBe(false);
      expect(reply).not.toHaveBeenCalled();
    }
    expect(await stored()).toBeUndefined();
    expect(await ask(TRANSLATE)).toMatchObject(REFUSED);
  });
  it('the answer on our page allows every page from then on, also after a restart of the worker', async () => {
    start();
    expect(await ask(TRANSLATE)).toMatchObject(REFUSED);
    await ask({ type: 'consent' }, OURS);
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
    await ask({ type: 'consent' }, OURS);
    get.mockRestore();
    const timer = setInterval(() => { for (const r of replies.splice(0)) r({}); });
    expect(await answer).toMatchObject({ ok: true });
    expect(await ask(TRANSLATE)).toMatchObject({ ok: true });
    clearInterval(timer);
  });
  it('a consent that cannot be stored still counts until the worker stops', async () => {
    const set = vi.spyOn(fakeBrowser.storage.local, 'set').mockRejectedValue(new Error('x'));
    start();
    await ask({ type: 'consent' }, OURS);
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

describe('our page with the notice (Chrome build)', () => {
  interface Tab { id: number; windowId: number; url?: string }
  const url = (tab: number, frame = 0) => `${SELF}/options.html#consent-${tab}-${frame}`;
  let tabs: Tab[];
  let create: ReturnType<typeof vi.fn>, update: ReturnType<typeof vi.fn>, focus: ReturnType<typeof vi.fn>;
  /** ms from create() to a page that the browser knows by its address */
  let loading: number;
  const idle = (ms = 5) => new Promise((r) => setTimeout(r, ms));
  // as Chrome 140 without the "tabs" permission: no address in what tabs.* gives (measured)
  const bare = ({ id, windowId }: Tab) => ({ id, windowId });

  beforeEach(() => {
    loading = 0;
    tabs = [{ id: 1, windowId: 10 }];
    // as the browser: our pages do not open in an incognito window (20), and the opener has to be in the window of the new tab
    create = vi.fn(async (x: { url: string; openerTabId?: number; windowId?: number }) => {
      const windowId = x.windowId ?? 10;
      if (x.openerTabId === 666) throw new Error('Tab opener must be in the same window as the updated tab.');
      const tab: Tab = { id: 100 + tabs.length, windowId };
      tabs.push(tab);
      setTimeout(() => { tab.url = x.url; }, loading);
      return bare(tab);
    });
    update = vi.fn(async (id: number, x: { url: string }) => bare(Object.assign(tabs.find((t) => t.id === id)!, { url: x.url })));
    focus = vi.fn(async () => ({}));
    Object.assign(fakeBrowser.tabs, { create, update, query: async () => tabs.map(bare), get: async (id: number) => { if (!tabs.some((t) => t.id === id)) throw new Error('No tab with id'); } });
    // only what has begun to load, and only pages of ours
    Object.assign(fakeBrowser.runtime, { getContexts: async () => tabs.filter((t) => t.url?.startsWith(SELF)).map((t) => ({ tabId: t.id, windowId: t.windowId, documentUrl: t.url })) });
    Object.assign(fakeBrowser, { windows: { update: focus } });
    start();
  });
  const press = (tab: object, frameId = 0) => ask({ type: 'askConsent' }, { ...PAGE, tab, frameId });

  it('one page, whoever asks and however often, also after a restart of the worker; its address names who asked last', async () => {
    const tab = { id: 1, windowId: 10, incognito: false };
    expect(await Promise.all([press(tab), press(tab)])).toEqual([false, false]);
    await idle(60);
    expect(create.mock.calls).toEqual([[{ url: url(1), windowId: 10, openerTabId: 1 }]]);
    expect(focus).not.toHaveBeenCalled();
    start();
    await press({ id: 2, windowId: 11, incognito: false }, 7);
    await idle();
    expect(create).toHaveBeenCalledTimes(1);
    expect(update).toHaveBeenLastCalledWith(101, { active: true, url: url(2, 7) });
    expect(focus.mock.calls).toEqual([[10, { focused: true }]]); // the page is in another window than the second tab
  });
  it('from an incognito window, or one that takes no tab: without an opener, and its window comes to the front', async () => {
    await press({ id: 1, windowId: 20, incognito: true });
    await idle();
    expect(create.mock.calls).toEqual([[{ url: url(1) }]]);
    expect(focus.mock.calls).toEqual([[10, { focused: true }]]);
    tabs.length = 1;
    await press({ id: 666, windowId: 30, incognito: false });
    await idle(60);  // the press before looks for its page for up to 30 ms
    expect(create).toHaveBeenLastCalledWith({ url: url(666) });
    expect(tabs.length).toBe(2);
  });
  it('the second press of a double click waits for the page of the first to load; a tab taken elsewhere is not ours any more', async () => {
    loading = 40;
    const tab = { id: 1, windowId: 10, incognito: false };
    await press(tab);
    await idle(10);
    await press(tab);
    await idle(120);
    expect(create).toHaveBeenCalledTimes(1);
    expect(update).toHaveBeenCalledTimes(1);
    tabs[1]!.url = 'https://example.com/';
    await press(tab);
    await idle(120);
    expect(create).toHaveBeenCalledTimes(2);
    expect(update).toHaveBeenCalledTimes(1);
  });
  it('a page closed while it loads does not hold up the next press', async () => {
    loading = 1e6;
    const tab = { id: 1, windowId: 10, incognito: false };
    await press(tab);
    await idle(10);
    tabs.length = 1;
    loading = 0;
    await press(tab);
    await idle(100);
    expect(create).toHaveBeenCalledTimes(2);
  });
  it('a page that cannot be opened does not block the next press', async () => {
    create.mockRejectedValueOnce(new Error('x')).mockRejectedValueOnce(new Error('x'));
    await press({ id: 1, windowId: 10, incognito: false });
    await press({ id: 1, windowId: 10, incognito: false });
    await idle();
    expect(tabs.length).toBe(2);
  });
  it('is not opened any more once the user has agreed', async () => {
    await ask({ type: 'consent' }, OURS);
    expect(await press({ id: 1, windowId: 10, incognito: false })).toBe(true);
    await idle();
    expect(create).not.toHaveBeenCalled();
  });
});
