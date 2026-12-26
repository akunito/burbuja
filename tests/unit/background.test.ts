import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import background from '../../entrypoints/background';
import type { ChainResult } from '../../src/engines/chain';
import type { ToBackground, TtsReply } from '../../src/messages';
import { type Call, mockFetch } from './helpers';

let onMessage: (m: ToBackground, sender: unknown, reply: (r: unknown) => void) => unknown;
let onCommand: (name: string) => Promise<void>;
let calls: Call[];
/** Data permissions as Firefox reports them; undefined = the built-in consent is switched off; 'throws' = the API fails. */
let onPermission: (() => void)[] = [];
let granted: string[] | undefined | 'throws';

async function start(settings: object = {}, key = ''): Promise<void> {
  fakeBrowser.reset();
  await fakeBrowser.storage.sync.set({ settings });
  if (key) await fakeBrowser.storage.local.set({ deeplKey: key });
  onPermission = [];
  const ev = { addListener(l: () => void) { onPermission.push(l); } };
  Object.assign(fakeBrowser, { commands: { onCommand: { addListener(l: typeof onCommand) { onCommand = l; } } }, permissions: {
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
  it('closing the bubble ends the download of the voice, and so does a new listen; "only" leaves the translation alone', async () => {
    // what fetch does: rejects when its signal aborts
    const held = () => { calls = mockFetch((_, init) => new Promise((_res, rej) => init!.signal!.addEventListener('abort', () => rej(new DOMException('x', 'AbortError'))))); };
    const tts = (text = 'Hola. '.repeat(100)) => ask<TtsReply>({ type: 'tts', text, lang: 'es' });
    const sent = (n: number) => vi.waitFor(() => expect(calls.length).toBe(n));
    for (const end of [{ type: 'cancel' }, { type: 'cancel', only: 'tts' }]) {
      await start();
      held();
      const voice = tts();
      await sent(1);
      onMessage(end as ToBackground, { tab: { id: 1 } }, () => {});
      expect(await voice).toEqual({ ok: false });
      expect(calls.length).toBe(1);
    }
    const first = tts();
    await sent(2);
    const second = tts();
    expect(await first).toEqual({ ok: false });
    await sent(3);
    const translation = translate();
    await sent(4);
    onMessage({ type: 'cancel', only: 'tts' }, { tab: { id: 1 } }, () => {});
    expect(await second).toEqual({ ok: false });
    onMessage({ type: 'cancel' }, { tab: { id: 1 } }, () => {});
    expect((await translation as { aborted?: boolean }).aborted).toBe(true);
  });
  it('tests of two engines do not cancel each other; a new translation in a page cancels the one before', async () => {
    await start();
    const waiting: (() => void)[] = [];
    calls = mockFetch((_, init) => new Promise((res, rej) => { init!.signal!.addEventListener('abort', () => rej(new DOMException('x', 'AbortError'))); waiting.push(() => res([200, '{"translation":"Hola"}'])); }));
    const ours = (engine: string) => new Promise<ChainResult>((res) => onMessage({ type: 'translate', id: 1, text: 'Hello', from: 'en', to: 'es', engine } as ToBackground, { tab: { id: 1 }, frameId: 0, url: fakeBrowser.runtime.getURL('/options.html' as never) }, (r) => res(r as ChainResult)));
    const both = [ours('google'), ours('bing')];
    await vi.waitFor(() => expect(waiting.length).toBe(2));
    waiting.forEach((f) => f());
    expect((await both[0])!.ok).toBe(true);
    expect((await both[1])!.attempts.map((a) => a.error)).not.toContain('aborted');
    const old = translate({ text: 'One' });
    await vi.waitFor(() => expect(waiting.length).toBe(3));
    void translate({ text: 'Two' });
    expect((await old as { aborted?: boolean }).aborted).toBe(true);
  });
  it('the shortcut goes to one frame: the top one, or the one that it names; where it cannot answer or knows none, the one with the focus', async () => {
    await start();
    const sent: unknown[][] = [];
    let top: () => Promise<unknown> = async () => undefined;
    Object.assign(fakeBrowser.tabs, { query: async () => [{ id: 7 }], sendMessage: async (...a: unknown[]) => { sent.push(a); return (a[2] as { frameId?: number }).frameId === 0 ? top() : undefined; } });
    const press = async () => { sent.length = 0; await onCommand('translate-selection'); return sent.map((a) => [(a[2] as { frameId?: number }).frameId, (a[1] as { if?: string }).if]); };
    expect(await press()).toEqual([[0, undefined]]);
    top = async () => ({ frame: 4 });
    expect(await press()).toEqual([[0, undefined], [4, undefined]]);
    top = async () => ({ frame: 4, if: 'focus' });
    expect(await press()).toEqual([[0, undefined], [4, 'focus']]);
    top = async () => ({ if: 'alone' });
    expect(await press()).toEqual([[0, undefined], [undefined, 'alone']]);
    top = async () => { throw new Error('Receiving end does not exist'); };
    expect(await press()).toEqual([[0, undefined], [undefined, 'alone']]); // also when no frame has told of itself to this worker
    for (const type of ['here', 'left'] as const) {
      onMessage({ type }, { tab: { id: 7 }, frameId: 9 }, () => {});
      expect(sent.at(-1)).toEqual([7, { type, frame: 9 }, { frameId: 0 }]);
    }
    await new Promise((r) => setTimeout(r));
    expect(await press()).toEqual([[0, undefined], [undefined, 'alone']]); // never to the frame of before: the user may be in another one now
  });
  it('a bubble that opens, and a press outside of it, are told to all frames of the tab and to nobody else', async () => {
    await start();
    const sent: unknown[][] = [];
    Object.assign(fakeBrowser.tabs, { sendMessage: async (...a: unknown[]) => { sent.push(a); } });
    for (const type of ['opened', 'outside'] as const) {
      onMessage({ type, by: 0.5 }, { tab: { id: 7 }, frameId: 9 }, () => {});
      expect(sent.splice(0)).toEqual([[7, { type, by: 0.5 }]]);
      onMessage({ type, by: 0.5 }, {}, () => {});
      expect(sent).toEqual([]);
    }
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
  it('a new DeepL key is asked at once, whatever the old one had used up', async () => {
    granted = ['authenticationInfo'];
    await start({ engines: ['deepl', 'google'].map((id) => ({ id, enabled: true })) }, 'old:fx');
    calls = mockFetch((url, init) => (url.includes('deepl') ? (JSON.stringify(init!.headers).includes('old') ? [456, ''] : [200, '{"translations":[{"text":"DeepL"}]}']) : [200, '{"translation":"Hola"}']));
    const by = async (text: string) => { const r = await translate({ text }); return r.ok && r.engine; };
    expect(await by('one two')).toBe('google');
    expect(await by('three four')).toBe('google');
    expect(calls.filter((c) => c.url.includes('deepl')).length).toBe(1);
    await fakeBrowser.storage.local.set({ deeplKey: 'new:fx' });
    expect(await by('five six')).toBe('deepl');
  });
  it('consent for the DeepL key withdrawn and given back during a pause: the same key is still paused', async () => {
    granted = ['authenticationInfo'];
    await start({ engines: ['deepl', 'google'].map((id) => ({ id, enabled: true })) }, 'k:fx');
    calls = mockFetch((url) => (url.includes('deepl') ? [456, ''] : [200, '{"translation":"Hola"}']));
    const why = async (text: string) => (await translate({ text })).attempts.map((a) => a.error);
    const change = (to: string[]) => { granted = to; for (const l of onPermission) l(); };
    expect(await why('one two')).toEqual(['quota', undefined]);
    change([]);
    expect(await why('three four')).toEqual(['needs_permission', undefined]);
    change(['authenticationInfo']);
    expect(await why('five six')).toEqual(['quota', undefined]);
    expect(calls.filter((c) => c.url.includes('deepl')).length).toBe(1);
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
