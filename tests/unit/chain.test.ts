import { describe, expect, it } from 'vitest';
import { Translator, suspiciousIdentical } from '../../src/engines/chain';
import { type Engine, EngineError, type EngineId, type EngineResult, type ErrorKind } from '../../src/engines/types';
import { signal } from './helpers';

type Script = (text: string, from: string, to: string, s: AbortSignal) => Promise<EngineResult>;
function fake(id: EngineId, script: Script, unavailable: ErrorKind | null = null, timeoutMs = 1000): Engine & { calls: number } {
  const e = { id, timeoutMs, calls: 0, unavailable: () => unavailable,
    translate: (r: { text: string; from: string; to: string }, s: AbortSignal) => { e.calls++; return script(r.text, r.from, r.to, s); } };
  return e;
}
const ok = (text: string, detectedFrom = 'en'): Script => async () => ({ text, detectedFrom });
const fail = (kind: ErrorKind): Script => async () => { throw new EngineError(kind); };
const make = (...es: Engine[]) => { let t = 1000; const tr = new Translator(new Map(es.map((e) => [e.id, e])), () => es.map((e) => e.id), () => t); return { tr, advance: (ms: number) => { t += ms; } }; };

describe('Translator', () => {
  it('falls back google 429 → gtx network → bing', async () => {
    const { tr } = make(fake('google', fail('rate_limited')), fake('google-gtx', fail('network')), fake('bing', ok('Hola')));
    const r = await tr.run({ text: 'Hello', from: 'auto', to: 'es' }, signal());
    expect(r.ok && r.engine).toBe('bing');
    expect(r.attempts.map((a) => a.error ?? 'ok')).toEqual(['rate_limited', 'network', 'ok']);
  });
  it('skips a rate-limited engine for 60 s', async () => {
    const g = fake('google', fail('rate_limited'));
    const { tr, advance } = make(g, fake('bing', ok('Hola')));
    await tr.run({ text: 'a b', from: 'auto', to: 'es' }, signal());
    await tr.run({ text: 'c d', from: 'auto', to: 'es' }, signal());
    expect(g.calls).toBe(1);
    advance(61_000);
    await tr.run({ text: 'e f', from: 'auto', to: 'es' }, signal());
    expect(g.calls).toBe(2);
  });
  it('a key without quota is not asked again for an hour, and the bubble still learns why', async () => {
    const d = fake('deepl', fail('quota'));
    const { tr, advance } = make(d, fake('bing', ok('Hola')));
    const run = async (text: string, engine?: EngineId) => (await tr.run({ text, from: 'auto', to: 'es', engine }, signal())).attempts[0]!.error;
    expect(await run('a b')).toBe('quota');
    advance(3_599_000);
    expect(await run('c d')).toBe('quota');
    expect(d.calls).toBe(1);
    expect(await run('e f', 'deepl')).toBe('quota');  // chosen by hand: asked
    expect(d.calls).toBe(2);
    advance(3_601_000);
    await run('g h');
    expect(d.calls).toBe(3);
  });
  it('a paused engine that answers when chosen by hand, or that has another key, is back in the chain', async () => {
    let spent = true;
    const d = fake('deepl', async () => { if (spent) throw new EngineError('quota'); return { text: 'Hola', detectedFrom: 'en' }; });
    const { tr } = make(d, fake('bing', ok('Hola')));
    const by = async (text: string, engine?: EngineId) => { const r = await tr.run({ text, from: 'auto', to: 'es', engine }, signal()); return r.ok && r.engine; };
    expect(await by('a b')).toBe('bing');
    spent = false;
    expect(await by('c d')).toBe('bing');
    expect(await by('e f', 'deepl')).toBe('deepl');
    expect(await by('g h')).toBe('deepl');
    spent = true;
    expect(await by('i j')).toBe('bing');
    spent = false;
    tr.resume('deepl');
    expect(await by('k l')).toBe('deepl');
  });
  it('what a request with the earlier key brings back late neither pauses the engine nor ends the pause of the new key', async () => {
    let end = (_: EngineError | EngineResult) => {};
    const d = fake('deepl', () => new Promise((res, rej) => { end = (x) => (x instanceof EngineError ? rej(x) : res(x)); }));
    const { tr } = make(d, fake('bing', ok('Hola')));
    const run = (text: string, engine?: EngineId) => tr.run({ text, from: 'auto', to: 'es', engine }, signal());
    const spent = new EngineError('quota'), hola = { text: 'Hola', detectedFrom: 'en' };
    const late = run('a b');
    tr.resume('deepl');
    end(spent);
    await late;
    const next = run('c d');
    expect(d.calls).toBe(2);  // asked, so not paused
    const endOld = end;
    tr.resume('deepl');
    const now = run('e f');
    end(spent);
    await now;
    endOld(hola);
    await next;
    await run('g h');
    expect(d.calls).toBe(3);  // still paused
  });
  it('Retry asks an engine without quota only when no other one answers; a new selection does not', async () => {
    let spent = true;
    const d = fake('deepl', async () => { if (spent) throw new EngineError('quota'); return { text: 'Hola', detectedFrom: 'en' }; });
    const run = (tr: Translator, text: string, retry?: boolean) => tr.run({ text, from: 'auto', to: 'es', retry }, signal());
    const { tr } = make(d);
    await run(tr, 'a b');
    await run(tr, 'c d');
    expect(d.calls).toBe(1);
    expect((await run(tr, 'c d', true)).attempts.map((a) => a.error)).toEqual(['quota']);
    expect(d.calls).toBe(2);
    await run(tr, 'e f');
    expect(d.calls).toBe(2);
    spent = false;
    expect((await run(tr, 'e f', true)).ok).toBe(true);
    expect((await run(tr, 'g h')).ok).toBe(true);
    spent = true;
    const both = make(d, fake('bing', ok('Hola'))).tr;
    await run(both, 'i j');
    const before = d.calls;
    expect(await run(both, 'k l', true)).toMatchObject({ ok: true, engine: 'bing' });
    expect(d.calls).toBe(before);
  });
  it('Retry: each engine is in the list once, and after the first 456 of the same press DeepL is not asked twice', async () => {
    const d = fake('deepl', fail('quota'));
    const { tr } = make(d, fake('bing', fail('network')));
    expect((await tr.run({ text: 'a b', from: 'auto', to: 'es', retry: true }, signal())).attempts.map((a) => a.engine)).toEqual(['deepl', 'bing']);
    expect(d.calls).toBe(1);
    expect((await tr.run({ text: 'a b', from: 'auto', to: 'es', retry: true }, signal())).attempts.map((a) => a.engine)).toEqual(['bing', 'deepl']);
    expect(d.calls).toBe(2);
  });
  it.each([[undefined, 5_000, 60_000], [2_000, 2_000, 60_000], [120_000, 120_000, 120_000]])('rate limited, Retry-After %s: Retry asks after %i ms, a new selection after %i ms', async (waitMs, retry, pause) => {
    const d = fake('deepl', async () => { throw new EngineError('rate_limited', 429, waitMs); });
    const { tr, advance } = make(d);
    const run = (r = false) => tr.run({ text: 'a b', from: 'auto', to: 'es', retry: r }, signal());
    await run();
    advance(retry - 1);
    expect((await run(true)).attempts.map((a) => a.error)).toEqual(['backoff']);
    expect(d.calls).toBe(1);
    advance(1);
    if (retry < pause) { await run(); expect(d.calls).toBe(1); }
    await run(true);
    expect(d.calls).toBe(2);  // a press that gets no answer: one request
    await run(true);
    expect(d.calls).toBe(2);
    advance(pause - 1);
    await run();
    expect(d.calls).toBe(2);
    advance(1);
    await run();
    expect(d.calls).toBe(3);
  });
  it.each([['shorter', 600_000, 'quota', 3_540_000], ['longer', 3_600_000, 'backoff', 3_600_000]] as const)('quota, then 429 with a %s wait: Retry keeps to the wait, new selections to the longer pause', async (_, wait, why, rest) => {
    let e = new EngineError('quota', 456);
    const d = fake('deepl', async () => { throw e; });
    const { tr, advance } = make(d);
    const run = async (retry = false) => (await tr.run({ text: 'a b', from: 'auto', to: 'es', retry }, signal())).attempts.map((a) => a.error);
    await run();
    advance(60_000);
    e = new EngineError('rate_limited', 429, wait);
    expect(await run(true)).toEqual(['rate_limited']);
    for (let i = 0; i < 5; i++) expect(await run(true)).toEqual([why]);
    advance(wait - 1);
    if (wait < rest) expect(await run()).toEqual([why]);
    await run(true);
    expect(d.calls).toBe(2);
    advance(1);
    e = new EngineError('network');  // leaves the pause as it is
    await run(true);
    expect(d.calls).toBe(3);
    advance(rest - wait - 1);
    if (wait < rest) { await run(); expect(d.calls).toBe(3); }
    advance(1);
    await run();
    expect(d.calls).toBe(4);
  });
  it.each([['429', new EngineError('rate_limited', 429)], ['456', new EngineError('quota', 456)]])('429 with a long wait, then %s without one when chosen by hand: Retry keeps to the long wait', async (_, next) => {
    let e = new EngineError('rate_limited', 429, 600_000);
    const d = fake('deepl', async () => { throw e; });
    const { tr, advance } = make(d);
    const run = (more = {}) => tr.run({ text: 'a b', from: 'auto', to: 'es', ...more }, signal());
    await run();
    e = next;
    await run({ engine: 'deepl' });
    advance(599_999);
    await run({ retry: true });
    expect(d.calls).toBe(2);
    advance(1);
    await run({ retry: true });
    expect(d.calls).toBe(3);
  });
  it('429 with a long wait, then 456 when chosen by hand: the hour of the quota, in which Retry may ask once the wait is over', async () => {
    let e = new EngineError('rate_limited', 429, 600_000);
    const d = fake('deepl', async () => { throw e; });
    const { tr, advance } = make(d);
    const run = async (more = {}) => (await tr.run({ text: 'a b', from: 'auto', to: 'es', ...more }, signal())).attempts.map((a) => a.error);
    await run();
    e = new EngineError('quota', 456);
    await run({ engine: 'deepl' });
    advance(3_599_999);
    expect(await run()).toEqual(['quota']);
    expect(d.calls).toBe(2);
    await run({ retry: true });
    expect(d.calls).toBe(3);
  });
  it('a clock that is set back ends a pause of two answers as well', async () => {
    let e = new EngineError('quota', 456);
    const d = fake('deepl', async () => { throw e; });
    const { tr, advance } = make(d);
    const run = (retry = false) => tr.run({ text: 'a b', from: 'auto', to: 'es', retry }, signal());
    advance(1e12);
    await run();
    e = new EngineError('rate_limited', 429, 600_000);
    await run(true);
    advance(-7_200_000);
    await run();
    expect(d.calls).toBe(3);
  });
  it('a request from before a 429 that succeeds late does not end the pause, one from after it does', async () => {
    let end = (_: EngineResult) => {}, n = 0;
    const hola = { text: 'Hola', detectedFrom: 'en' };
    const d = fake('deepl', () => (++n === 1 ? new Promise((r) => { end = r; }) : n === 2 ? Promise.reject(new EngineError('rate_limited', 429, 600_000)) : Promise.resolve(hola)));
    const { tr } = make(d);
    const run = (text: string, engine?: EngineId) => tr.run({ text, from: 'auto', to: 'es', engine }, signal());
    const old = run('a b');
    await run('c d');
    end(hola);
    expect((await old).ok).toBe(true);
    expect((await run('e f')).attempts.map((a) => a.error)).toEqual(['backoff']);
    expect(d.calls).toBe(2);
    await run('g h', 'deepl');
    expect((await run('i j')).ok).toBe(true);
    expect(d.calls).toBe(4);
  });
  it('a clock that is set back does not make the pause longer', async () => {
    const d = fake('deepl', fail('quota'));
    const { tr, advance } = make(d, fake('bing', ok('Hola')));
    advance(1e12);
    await tr.run({ text: 'a b', from: 'auto', to: 'es' }, signal());
    advance(-86_400_000);
    await tr.run({ text: 'c d', from: 'auto', to: 'es' }, signal());
    expect(d.calls).toBe(2);
    await tr.run({ text: 'e f', from: 'auto', to: 'es' }, signal());
    expect(d.calls).toBe(2);
  });
  it('quota used up between the two languages: the first translation stays, with the reason, and the pause begins', async () => {
    const d = fake('deepl', async (t, _from, to) => { if (to === 'en') throw new EngineError('quota'); return { text: t, detectedFrom: 'es' }; });
    const { tr } = make(d);
    const run = (text: string) => tr.run({ text, from: 'auto', to: 'es', secondLang: 'en' }, signal());
    const r = await run('Hola');
    expect(r).toMatchObject({ ok: true, to: 'es', engine: 'deepl' });
    expect(r.attempts.map((a) => a.error)).toEqual([undefined, 'quota']);
    expect((await run('Adiós')).ok).toBe(false);
    expect(d.calls).toBe(2);
  });
  it('unconfigured engines are skipped silently', async () => {
    const { tr } = make(fake('deepl', ok('x'), 'not_configured'), fake('bing', ok('Hola')));
    const r = await tr.run({ text: 'Hello', from: 'auto', to: 'es' }, signal());
    expect(r.ok && r.engine).toBe('bing');
  });
  it('explicit engine: no fallback', async () => {
    const b = fake('bing', ok('Hola'));
    const { tr } = make(fake('google', fail('network')), b);
    const r = await tr.run({ text: 'Hello', from: 'auto', to: 'es', engine: 'google' }, signal());
    expect(r.ok).toBe(false);
    expect(b.calls).toBe(0);
  });
  it('identical sentence falls through; if every engine agrees, first result wins without error', async () => {
    const { tr } = make(fake('google', ok('Good morning friends', 'en')), fake('bing', ok('Good morning friends', 'en')));
    const r = await tr.run({ text: 'Good morning friends', from: 'auto', to: 'es' }, signal());
    expect(r.ok && r.engine).toBe('google');
    expect(r.attempts.map((a) => a.error)).toEqual(['identical', 'identical']);
  });
  it('identical single word is legitimate', async () => {
    const b = fake('bing', ok('nope'));
    const { tr } = make(fake('google', ok('Taxi', 'en')), b);
    const r = await tr.run({ text: 'Taxi', from: 'auto', to: 'es' }, signal());
    expect(r.ok && r.text).toBe('Taxi');
    expect(b.calls).toBe(0);
  });
  it('detected == target → second language', async () => {
    const g = fake('google', async (t, from, to) => ({ text: to === 'en' ? 'Good morning' : t, detectedFrom: 'es' }));
    const { tr } = make(g);
    const r = await tr.run({ text: 'Buenos días', from: 'auto', to: 'es', secondLang: 'en' }, signal());
    expect(r.ok && [r.text, r.to, r.detectedFrom]).toEqual(['Good morning', 'en', 'es']);
  });
  it('per-engine timeout moves on', async () => {
    const slow = fake('google', (_t, _f, _to, s) => new Promise((_, rej) => s.addEventListener('abort', () => rej(new EngineError('timeout')))), null, 30);
    const { tr } = make(slow, fake('bing', ok('Hola')));
    const r = await tr.run({ text: 'Hello', from: 'auto', to: 'es' }, signal());
    expect(r.ok && r.engine).toBe('bing');
    expect(r.attempts[0]!.error).toBe('timeout');
  });
  it('outer abort stops the chain', async () => {
    const ac = new AbortController();
    const b = fake('bing', ok('Hola'));
    const g = fake('google', (_t, _f, _to, s) => new Promise((_, rej) => { ac.abort(); rej(new EngineError('aborted')); void s; }));
    const { tr } = make(g, b);
    const r = await tr.run({ text: 'Hello', from: 'auto', to: 'es' }, ac.signal);
    expect(r).toMatchObject({ ok: false, aborted: true });
    expect(b.calls).toBe(0);
  });
  it('caches per engine/from/to/text', async () => {
    const g = fake('google', ok('Hola'));
    const { tr } = make(g);
    await tr.run({ text: 'Hello', from: 'auto', to: 'es' }, signal());
    await tr.run({ text: '  Hello ', from: 'auto', to: 'es' }, signal());
    await tr.run({ text: 'Hello', from: 'auto', to: 'fr' }, signal());
    expect(g.calls).toBe(2);
  });
  it('empty input → not ok, no calls', async () => {
    const g = fake('google', ok('x'));
    const { tr } = make(g);
    expect((await tr.run({ text: '   ', from: 'auto', to: 'es' }, signal())).ok).toBe(false);
    expect(g.calls).toBe(0);
  });
});

describe('suspiciousIdentical', () => {
  it.each([
    ['Hello there', 'Hello there', 'en', 'es', true],
    ['Hello', 'Hello', 'en', 'es', false],
    ['https://x.y/z', 'https://x.y/z', 'en', 'es', false],
    ['12 345', '12 345', 'en', 'es', false],
    ['Hola amigos', 'Hola amigos', 'es', 'es', false],
    ['Hello there', 'Hola', 'en', 'es', false],
    ['Hello there', 'Hello there', '', 'es', false],
  ])('%s → %s (%s→%s) = %s', (i, o, f, t, exp) => expect(suspiciousIdentical(i, o, f, t)).toBe(exp));
});
