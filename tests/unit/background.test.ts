import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import background from '../../entrypoints/background';
import type { ChainResult } from '../../src/engines/chain';
import type { ToBackground, TtsReply } from '../../src/messages';
import { type Call, mockFetch } from './helpers';

let onMessage: (m: ToBackground, sender: unknown, reply: (r: unknown) => void) => unknown;
let calls: Call[];
/** Data permissions as Firefox reports them; undefined = the built-in consent is switched off; 'throws' = the API fails. */
let granted: string[] | undefined | 'throws';

async function start(settings: object = {}, key = ''): Promise<void> {
  fakeBrowser.reset();
  await fakeBrowser.storage.sync.set({ settings });
  if (key) await fakeBrowser.storage.local.set({ deeplKey: key });
  const ev = { addListener() {} };
  Object.assign(fakeBrowser, { commands: { onCommand: ev }, permissions: {
    onAdded: ev, onRemoved: ev,
    async getAll() { if (granted === 'throws') throw new Error('x'); return { origins: [], permissions: [], data_collection: granted }; },
    // what Firefox answers with the consent feature off (read in Zen 1.22.1b, ext-permissions.js)
    async contains() { if (granted === 'throws') throw new Error('x'); return granted === undefined || granted.length > 0; },
  } });
  vi.spyOn(fakeBrowser.runtime.onMessage, 'addListener').mockImplementation((l) => { onMessage = l as typeof onMessage; });
  void background.main();
}
const ask = <R,>(m: object, tab: object = {}): Promise<R> => new Promise((res) => onMessage(m as ToBackground, { tab: { id: 1, ...tab } }, (r) => res(r as R)));
const translate = (over: object = {}, tab: object = {}) => ask<ChainResult>({ type: 'translate', id: 1, text: 'Hello there', from: 'en', to: 'es', ...over }, tab);

beforeEach(() => {
  granted = [];
  calls = mockFetch((url) => [200, url.includes('deepl') ? '{"translations":[{"text":"DeepL"}]}' : '{"translation":"Hola"}']);
});

describe('background', () => {
  it('private windows neither fill nor read the translation cache', async () => {
    await start();
    await translate({}, { incognito: true });
    await translate({}, { incognito: true });
    expect(calls.length).toBe(2);
    await translate();
    expect(calls.length).toBe(3); // nothing left over from the private window
    await translate();
    expect(calls.length).toBe(3); // the cache works in normal windows
    await translate({}, { incognito: true });
    expect(calls.length).toBe(4);
  });
  it('listen asks Google only while a Google engine is enabled', async () => {
    const off = [{ id: 'google', enabled: false }, { id: 'google-gtx', enabled: false }];
    await start({ engines: off });
    expect(await ask<TtsReply>({ type: 'tts', text: 'Hola', lang: 'es' })).toEqual({ ok: false });
    expect(calls).toEqual([]);
    await start({ engines: [{ id: 'google', enabled: false }] });
    expect((await ask<TtsReply>({ type: 'tts', text: 'Hola', lang: 'es' })).ok).toBe(true);
    expect(calls[0]!.url).toContain('translate.google.com');
  });
  it('a saved DeepL key without consent is reported, never sent', async () => {
    await start({}, 'k:fx');
    expect((await translate({ engine: 'deepl' })).attempts).toEqual([{ engine: 'deepl', error: 'needs_permission', ms: 0 }]);
    expect(calls).toEqual([]);
    await start();
    expect((await translate({ engine: 'deepl' })).attempts[0]!.error).toBe('not_configured');
    granted = ['authenticationInfo'];
    await start({}, 'k:fx');
    expect((await translate({ engine: 'deepl' })).ok).toBe(true);
  });
  it('settings saved while the first read is pending win over it', async () => {
    let reply = (_: object) => {};
    const get = vi.spyOn(fakeBrowser.storage.sync, 'get').mockImplementation(() => new Promise((r) => { reply = r; }));
    await start();
    await fakeBrowser.storage.sync.set({ settings: { engines: [{ id: 'google', enabled: false }, { id: 'google-gtx', enabled: false }] } });
    reply({ settings: {} });
    get.mockRestore();
    expect((await translate()).attempts.map((a) => a.engine)).toEqual(['bing', 'deepl']); // no Google; the mocked reply is not in Bing's format
  });
  it('sends nothing while the settings cannot be read, and reads them again for the next request', async () => {
    const get = vi.spyOn(fakeBrowser.storage.sync, 'get').mockRejectedValue(new Error('x'));
    await start({ engines: [{ id: 'google', enabled: false }, { id: 'google-gtx', enabled: false }] });
    expect(await translate()).toMatchObject({ ok: false, aborted: false, attempts: [] });
    expect(await ask<TtsReply>({ type: 'tts', text: 'Hola', lang: 'es' })).toEqual({ ok: false });
    expect(calls).toEqual([]);
    get.mockRestore();
    expect((await translate()).attempts.map((a) => a.engine)).toEqual(['bing', 'deepl']);
  });
  it('an unreadable DeepL key costs DeepL only, and is read again for the next request', async () => {
    granted = ['authenticationInfo'];
    const get = vi.spyOn(fakeBrowser.storage.local, 'get').mockRejectedValue(new Error('x'));
    await start({}, 'k:fx');
    expect((await translate()).ok).toBe(true);
    expect((await translate({ engine: 'deepl' })).ok).toBe(false);
    get.mockRestore();
    expect((await translate({ engine: 'deepl' })).ok).toBe(true);
  });
  it('a failing consent API costs DeepL only, not the other engines', async () => {
    granted = 'throws';
    await start({}, 'k:fx');
    expect((await translate()).ok).toBe(true);
    expect((await translate({ engine: 'deepl' })).attempts[0]!.error).toBe('needs_permission');
  });
  it('the consent feature switched off is not a consent', async () => {
    granted = undefined;
    await start({}, 'k:fx');
    expect((await translate({ engine: 'deepl' })).attempts[0]!.error).toBe('needs_permission');
    expect(calls).toEqual([]);
  });
});
