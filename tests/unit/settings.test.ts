import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import { DEFAULTS, TooLong, editSettings, liveSettings, mergeHosts, normalize, saveSettings, siteOf } from '../../src/settings';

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

describe('excluded sites', () => {
  it.each([
    ['example.com', 'example.com'], [' Example.COM ', 'example.com'], ['https://example.com/a?b=1#c', 'example.com'], ['example.com:8080', 'example.com'],
    ['example.com/', 'example.com'], ['*.example.com', 'example.com'], ['.example.com', 'example.com'], ['*://*.example.com/*', 'example.com'],
    ['http://user@example.com/', undefined], ['münchen.de', 'xn--mnchen-3ya.de'], ['https://ĄĘ.pl/x', 'xn--2da4b.pl'], ['example.com.', 'example.com'],
    ['nas', 'nas'], ['127.0.0.1:8765', '127.0.0.1'], ['http://[::1]:80/', '[::1]'], ['my_host.lan', 'my_host.lan'],
    ['a.com, b.com', undefined], ['a.com b.com', undefined], ['goo*le.com', undefined], ['me@example.com', undefined], ['file:///home/me', undefined], ['about:blank', undefined], ['*', undefined], ['https://', undefined],
    // an address with a slip in its beginning: what is left of that is no name of a site
    ['https//example.com', undefined], ['http//:example.com', undefined], ['http:/example.com', undefined], ['https.//example.com', undefined],
    ['https://https://example.com', undefined], ['https', undefined], ['htps://example.com', 'example.com'], ['http.example.com', 'http.example.com'],
  ])('%s is the site %s', (line, site) => expect(siteOf(line)).toBe(site));
  it('a list stored by an older version works at once; what is no site stays to be seen', () => {
    expect(normalize({ excludedHosts: ['https://Mail.example.com/inbox', 'mail.example.com', 'two words', ' ', 5] }).excludedHosts).toEqual(['mail.example.com', 'two words']);
  });
  it('the edited list is saved as sites, once each, also against what was added elsewhere', () => {
    expect(mergeHosts(['a.com'], ['a.com', 'https://b.com/x', 'B.com'], ['a.com', 'c.com'])).toEqual(['a.com', 'b.com', 'c.com']);
    expect(mergeHosts(['a.com'], ['https://c.com'], ['a.com', 'c.com'])).toEqual(['c.com']);
  });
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
  it('one write at a time, the next with everything changed meanwhile: Firefox may store writes that overlap in another order', async () => {
    const edit = editSettings(() => {});
    await edit.load();
    const real = fakeBrowser.storage.sync.set.bind(fakeBrowser.storage.sync);
    let first = true;
    const set = vi.spyOn(fakeBrowser.storage.sync, 'set').mockImplementation(async (x: object) => {
      const wait = first ? 20 : 0;
      first = false;
      await new Promise((r) => setTimeout(r, wait));
      return real(x);
    });
    const add = (h: string) => edit.save((s) => ({ excludedHosts: [...s.excludedHosts, h] }));
    await Promise.all([add('a'), add('b'), add('c')]);
    expect(await stored()).toMatchObject({ excludedHosts: ['a', 'b', 'c'] });
    expect(set).toHaveBeenCalledTimes(2);
    const left = [add('d'), add('e')];
    edit.flush(); // the page goes away: nothing waits for the write under way
    expect(set).toHaveBeenCalledTimes(4);
    expect(set.mock.calls.at(-1)).toMatchObject([{ settings: { excludedHosts: ['a', 'b', 'c', 'd', 'e'] } }]);
    await Promise.all(left);
    edit.flush();
    expect(set.mock.calls.length).toBeLessThanOrEqual(5); // nothing waits, nothing is written
    set.mockRestore();
  });
  it('refused writes: the changes stay on screen and one write for all follows, on what was stored elsewhere meanwhile', async () => {
    vi.useFakeTimers();
    const shown: string[] = [];
    const refused = vi.fn();
    const edit = editSettings((s) => shown.push(`${s.targetLang}|${s.excludedHosts}|${s.showDict}`), refused);
    await edit.load();
    const set = vi.spyOn(fakeBrowser.storage.sync, 'set').mockRejectedValue(new Error('This request exceeds the MAX_WRITE_OPERATIONS_PER_MINUTE quota.'));
    const add = (h: string) => edit.save((s) => ({ excludedHosts: [...s.excludedHosts, h] }));
    let done = 0;
    const saves = [add('a'), add('b'), edit.save(() => ({ showDict: false }))].map((p) => p.then(() => { done++; }));
    await vi.advanceTimersByTimeAsync(12_000); // two attempts later
    expect([shown.at(-1), done, refused.mock.calls.length, set.mock.calls.length]).toEqual(['|a,b|false', 0, 1, 4]);
    saves.push(add('c'));
    set.mockRestore();
    await saveSettings({ ...DEFAULTS, targetLang: 'fr', excludedHosts: ['other'] });
    expect(shown.at(-1)).toBe('|a,b,c|false');
    const again = vi.spyOn(fakeBrowser.storage.sync, 'set');
    await vi.advanceTimersByTimeAsync(5000);
    await Promise.all(saves);
    expect(again).toHaveBeenCalledTimes(1);
    expect(await stored()).toEqual({ ...DEFAULTS, targetLang: 'fr', excludedHosts: ['other', 'a', 'b', 'c'], showDict: false });
    await vi.advanceTimersByTimeAsync(20_000);
    expect([shown.at(-1), again.mock.calls.length]).toEqual(['fr|other,a,b,c|false', 1]);
    await edit.save(() => ({ showDict: true })); // and writes go out at once again
    expect(again).toHaveBeenCalledTimes(2);
    again.mockRestore();
    vi.useRealTimers();
  });
  it('a refused change does not come back over a later one that was stored', async () => {
    vi.useFakeTimers();
    const edit = editSettings(() => {});
    await edit.load();
    const set = vi.spyOn(fakeBrowser.storage.sync, 'set').mockRejectedValueOnce(new Error('quota'));
    const saves = [edit.save(() => ({ targetLang: 'fr' })), edit.save(() => ({ targetLang: 'de' }))];
    await vi.advanceTimersByTimeAsync(6000);
    await Promise.all(saves);
    expect(await stored()).toMatchObject({ targetLang: 'de' });
    set.mockRestore();
    vi.useRealTimers();
  });
  it('refused, and with what another tab stored meanwhile it is too long: that change is given up, the others are stored', async () => {
    vi.useFakeTimers();
    const waits: boolean[] = [];
    const shown: string[] = [];
    const edit = editSettings((s) => shown.push(`${s.targetLang}|${s.excludedHosts.length}`), (on) => waits.push(on));
    await edit.load();
    const hosts = (name: string, n: number) => Array.from({ length: n }, (_, i) => `${name}${String(i).padStart(4, '0')}.example.com`);
    const set = vi.spyOn(fakeBrowser.storage.sync, 'set').mockRejectedValue(new Error('This request exceeds the MAX_WRITE_OPERATIONS_PER_MINUTE quota.'));
    const ends: unknown[] = [];
    const end = (p: Promise<void>) => { p.then(() => ends.push('stored'), (e) => ends.push(e)); };
    end(edit.save((s) => ({ excludedHosts: [...s.excludedHosts, ...hosts('mine', 100)] })));
    end(edit.save(() => ({ targetLang: 'fr' })));
    await vi.advanceTimersByTimeAsync(1000);
    set.mockRestore();
    await saveSettings({ ...DEFAULTS, excludedHosts: hosts('other', 300) });
    await vi.advanceTimersByTimeAsync(30_000);
    expect(ends).toHaveLength(2);
    expect(ends).toContain('stored');
    expect(ends.find((e) => e !== 'stored')).toBeInstanceOf(TooLong);
    expect(await stored()).toMatchObject({ targetLang: 'fr', excludedHosts: hosts('other', 300) });
    expect([shown.at(-1), waits]).toEqual(['fr|300', [true, false]]);
    vi.useRealTimers();
  });
  it('a refused change that a later write has stored already is not written once more, over what another tab changed by then', async () => {
    vi.useFakeTimers();
    const waits: boolean[] = [];
    const edit = editSettings(() => {}, (on) => waits.push(on));
    await edit.load();
    const refuse = vi.spyOn(fakeBrowser.storage.sync, 'set').mockRejectedValueOnce(new Error('quota'));
    const saves = [edit.save(() => ({ targetLang: 'fr' })), edit.save(() => ({ targetLang: 'de' }))];
    await vi.advanceTimersByTimeAsync(1000);
    expect(await stored()).toMatchObject({ targetLang: 'de' });
    refuse.mockRestore();
    const set = vi.spyOn(fakeBrowser.storage.sync, 'set');
    await vi.advanceTimersByTimeAsync(20_000);
    await Promise.all(saves);
    expect(set).not.toHaveBeenCalled();
    expect(waits).toEqual([true, false]);
    set.mockRestore();
    vi.useRealTimers();
  });
  it('a change too long to be stored is refused at once: nothing written, the old value stays, the next change works', async () => {
    const shown: number[] = [];
    const edit = editSettings((s) => shown.push(s.excludedHosts.length));
    await edit.load();
    const set = vi.spyOn(fakeBrowser.storage.sync, 'set');
    const hosts = Array.from({ length: 450 }, (_, i) => `host${String(i).padStart(4, '0')}.example.com`);
    await expect(edit.save(() => ({ excludedHosts: hosts }))).rejects.toBeInstanceOf(TooLong);
    expect(set).not.toHaveBeenCalled();
    set.mockRestore();
    await edit.save(() => ({ excludedHosts: hosts.slice(0, 300) }));
    await idle();
    expect(shown).not.toContain(450);
    expect((await stored() as { excludedHosts: string[] }).excludedHosts.length).toBe(300);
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
