import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import { DEFAULTS, liveSettings, normalize, saveSettings } from '../../src/settings';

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
});
