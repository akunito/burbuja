import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import { DEFAULTS, editSettings, liveSettings, mergeHosts, normalize, saveSettings } from '../../src/settings';

describe('normalize', () => {
  it('defaults on garbage', () => expect(normalize(null)).toEqual(DEFAULTS));
  it('keeps order, drops unknown/duplicate engines, appends missing', () => {
    const s = normalize({ engines: [{ id: 'bing', enabled: false }, { id: 'nope', enabled: true }, { id: 'bing', enabled: true }, { id: 'google', enabled: true }] });
    expect(s.engines).toEqual([
      { id: 'bing', enabled: false }, { id: 'google', enabled: true }, { id: 'google-gtx', enabled: true }, { id: 'deepl', enabled: true },
    ]);
  });
  it('repairs bad numbers', () => expect(normalize({ maxChars: -3 }).maxChars).toBe(5000));
});

describe('editSettings', () => {
  beforeEach(() => fakeBrowser.reset());
  const stored = async () => (await fakeBrowser.storage.sync.get('settings')).settings;
  const idle = () => new Promise((r) => setTimeout(r, 5));

  it('writes in the same task, one field on the newest value', async () => {
    const shown: string[] = [];
    const edit = editSettings((s) => shown.push(s.targetLang + s.showDict));
    await edit.load();
    await saveSettings({ ...DEFAULTS, targetLang: 'fr' }); // elsewhere
    const set = vi.spyOn(fakeBrowser.storage.sync, 'set');
    const done = edit.save(() => ({ showDict: false }));
    expect(set).toHaveBeenCalledTimes(1);
    set.mockRestore();
    await done;
    expect(await stored()).toEqual({ ...DEFAULTS, targetLang: 'fr', showDict: false });
    expect(shown.slice(0, 2)).toEqual(['frtrue', 'frfalse']);
  });
  it('changes one after another without a wait all count, and none shows up again half done', async () => {
    const shown: string[] = [];
    const edit = editSettings((s) => shown.push(s.excludedHosts.join('')));
    await edit.load();
    const add = (h: string) => edit.save((s) => ({ excludedHosts: [...s.excludedHosts, h] }));
    await Promise.all([add('a'), add('b'), add('c')]);
    await idle();
    expect(await stored()).toMatchObject({ excludedHosts: ['a', 'b', 'c'] });
    expect([...new Set(shown)]).toEqual(['a', 'ab', 'abc']);
  });
  it('writes nothing over settings it could not read, and the next change works', async () => {
    await saveSettings({ ...DEFAULTS, targetLang: 'fr' });
    const get = vi.spyOn(fakeBrowser.storage.sync, 'get').mockRejectedValue(new Error('x'));
    const edit = editSettings(() => {});
    await expect(edit.load()).rejects.toThrow('x');
    await expect(edit.save(() => ({ showDict: false }))).rejects.toThrow('x');
    get.mockRestore();
    expect(await stored()).toMatchObject({ targetLang: 'fr', showDict: true });
    await edit.save(() => ({ showDict: false }));
    expect(await stored()).toMatchObject({ targetLang: 'fr', showDict: false });
  });
  it('a change that cannot be written goes back on screen', async () => {
    const shown: boolean[] = [];
    const edit = editSettings((s) => shown.push(s.showDict));
    await edit.load();
    const set = vi.spyOn(fakeBrowser.storage.sync, 'set').mockRejectedValue(new Error('quota'));
    await expect(edit.save(() => ({ showDict: false }))).rejects.toThrow('quota');
    set.mockRestore();
    await idle();
    expect(shown).toEqual([false, true]);
  });
});

describe('mergeHosts', () => {
  it('keeps what was added elsewhere, drops what was removed elsewhere', () => {
    expect(mergeHosts(['a', 'b'], ['a', 'b', 'mine'], ['b', 'other'])).toEqual(['b', 'mine', 'other']);
  });
  it('without a change elsewhere it is the typed list', () => {
    expect(mergeHosts(['a', 'b'], ['c', 'a'], ['a', 'b'])).toEqual(['c', 'a']);
    expect(mergeHosts(['a'], [], ['a'])).toEqual([]);
  });
});

describe('liveSettings', () => {
  beforeEach(() => fakeBrowser.reset());
  const save = (maxChars: number) => saveSettings({ ...DEFAULTS, maxChars });

  it('reads storage once, on the first load()', async () => {
    await save(10);
    const get = vi.spyOn(fakeBrowser.storage.sync, 'get');
    const live = liveSettings();
    expect(live.now).toBeUndefined();
    expect(get).not.toHaveBeenCalled();
    const [a, b] = await Promise.all([live.load(), live.load()]);
    expect([a.maxChars, b.maxChars, (await live.load()).maxChars, live.now?.maxChars]).toEqual([10, 10, 10, 10]);
    expect(get).toHaveBeenCalledTimes(1);
    get.mockRestore();
  });
  it('later changes reach load(), now and the callback', async () => {
    const seen: number[] = [];
    const live = liveSettings((s) => seen.push(s.maxChars));
    await live.load();
    await save(20);
    expect([(await live.load()).maxChars, live.now?.maxChars, seen]).toEqual([20, 20, [20]]);
  });
  it('a change during the first read wins over it, also for who was already waiting', async () => {
    let reply = (_: object) => {};
    const get = vi.spyOn(fakeBrowser.storage.sync, 'get').mockImplementation(() => new Promise((r) => { reply = r; }));
    const live = liveSettings();
    const waiting = live.load();
    await save(30);
    reply({ settings: { ...DEFAULTS, maxChars: 10 } });
    expect([(await waiting).maxChars, (await live.load()).maxChars]).toEqual([30, 30]);
    get.mockRestore();
  });
  it('a failed read is reported and not kept: the next load() reads again', async () => {
    await save(40);
    const get = vi.spyOn(fakeBrowser.storage.sync, 'get').mockRejectedValueOnce(new Error('x'));
    const live = liveSettings();
    await expect(Promise.all([live.load(), live.load()])).rejects.toThrow('x');
    expect(live.now).toBeUndefined();
    expect((await live.load()).maxChars).toBe(40);
    expect(get).toHaveBeenCalledTimes(2);
    get.mockRestore();
  });
  it('a change during a read that fails is the answer', async () => {
    let fail = () => {};
    const get = vi.spyOn(fakeBrowser.storage.sync, 'get').mockImplementation(() => new Promise((_, no) => { fail = () => no(new Error('x')); }));
    const live = liveSettings();
    const waiting = live.load();
    await save(50);
    fail();
    expect((await waiting).maxChars).toBe(50);
    get.mockRestore();
  });
  it('forget(): the next load() reads storage again', async () => {
    await save(10);
    const live = liveSettings();
    await live.load();
    const get = vi.spyOn(fakeBrowser.storage.sync, 'get').mockImplementation(async () => ({ settings: { ...DEFAULTS, maxChars: 60 } })); // changed without an event
    expect((await live.load()).maxChars).toBe(10);
    live.forget();
    expect(live.now).toBeUndefined();
    expect([(await live.load()).maxChars, live.now?.maxChars]).toEqual([60, 60]);
    get.mockRestore();
  });
  it('forget() during a read: its old answer reaches nobody', async () => {
    const replies: ((r: object) => void)[] = [];
    const get = vi.spyOn(fakeBrowser.storage.sync, 'get').mockImplementation(() => new Promise((r) => { replies.push(r); }));
    const live = liveSettings();
    const waiting = live.load();
    live.forget();
    const fresh = live.load();
    replies[0]!({ settings: { ...DEFAULTS, maxChars: 10 } });
    replies[1]!({ settings: { ...DEFAULTS, maxChars: 70 } });
    expect([(await waiting).maxChars, (await fresh).maxChars, live.now?.maxChars]).toEqual([70, 70, 70]);
    get.mockRestore();
  });
});
