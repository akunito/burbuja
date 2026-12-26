/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { type DictEntry, type Engine, EngineError, type EngineId, type EngineRequest, type EngineResult, type ErrorKind } from './types';

export interface Attempt { engine: EngineId; error?: ErrorKind; ms: number }

export type ChainResult =
  | { ok: true; text: string; detectedFrom: string; from: string; to: string; engine: EngineId; dict?: DictEntry[]; attempts: Attempt[] }
  | { ok: false; aborted: boolean; attempts: Attempt[] };

export interface ChainRequest extends EngineRequest {
  /** Explicit engine from the bubble: that engine only, no fallback. */
  engine?: EngineId;
  /** Retry was pressed: if nothing else answers, a paused engine is asked after all: once, and once more for secondLang if it answers; a rate-limited one only when its wait is over (RETRY_MS). */
  retry?: boolean;
  /** Used when the detected language already equals the target. '' = off. */
  secondLang?: string;
  /** Private window: nothing of it may stay in the cache once the window is closed (AMO policy 6.3), and hits would mix sessions. */
  noCache?: boolean;
}

const CACHE_MAX = 200;
const CACHE_MAX_TEXT = 5000;
/** How long the chain leaves an engine alone after such an answer (longer if its Retry-After says so), but for a choice by hand and for Retry (ChainRequest). In memory: when Chrome stops the worker, only DeepL's quota pause is kept, by background.ts. DeepL: a 456 is not to be retried, and each try would send it the text for nothing. */
const PAUSE_MS: Partial<Record<ErrorKind, number>> = { rate_limited: 60_000, quota: 3_600_000 };
/** Retry leaves a rate-limited engine alone for this long, if it does not say itself how long (Retry-After). */
const RETRY_MS = 5_000;
/** ms: how long it was when last set, where that is not PAUSE_MS. retryAt: Retry may ask from then on, at once without it.
 *  since: its place among the requests (Translator.turn). */
export interface Pause { until: number; why: ErrorKind; ms?: number; retryAt?: number; since?: number }
const LETTERS = /\p{L}/u;

/** Identical output counts as a failure only for real sentences in another language (names, URLs, "taxi" are legit). */
export function suspiciousIdentical(input: string, output: string, from: string, to: string): boolean {
  if (!from || from === 'auto' || from === to) return false;
  if (input.trim().toLocaleLowerCase() !== output.trim().toLocaleLowerCase()) return false;
  let words = 0;
  for (const w of input.split(/\s+/)) if (LETTERS.test(w) && ++words >= 2) return true;
  return false;
}

export class Translator {
  private cache = new Map<string, EngineResult>();
  private paused = new Map<EngineId, Pause>();
  /** Counts the keys of an engine: what a request with an earlier one brings back says nothing about this one. */
  private keys = new Map<EngineId, number>();
  /** Order of requests and pauses. Not the clock: that one can be set back, and two of them can share a millisecond. */
  private turn = 0;

  constructor(
    private engines: ReadonlyMap<EngineId, Engine>,
    private order: () => readonly EngineId[],
    private now: () => number = Date.now,
    /** A pause has begun, or (undefined) is over: the engine has answered, or its time is up. */
    private onPause: (id: EngineId, pause?: Pause) => void = () => {},
  ) {}

  /** The engine has another key. */
  resume(id: EngineId): void {
    this.paused.delete(id);
    this.keys.set(id, (this.keys.get(id) ?? 0) + 1);
  }
  /** A pause from before this background started. */
  restore(id: EngineId, pause: Pause): void { if (!this.paused.has(id)) this.paused.set(id, pause); }

  /** Never longer than its length from now on: the clock may have been set back since. One that is over is forgotten here. */
  pauseOf(id: EngineId): Pause | undefined {
    const p = this.paused.get(id);
    if (!p) return;
    const left = p.until - this.now();
    if (left > 0 && left <= (p.ms ?? PAUSE_MS[p.why] ?? 0)) return p;
    this.paused.delete(id);
    this.onPause(id);
  }

  async run(req: ChainRequest, signal: AbortSignal): Promise<ChainResult> {
    const text = req.text.trim();
    if (!text) return { ok: false, aborted: false, attempts: [] };
    const base: EngineRequest = { text, from: req.from, to: req.to };
    const list = req.engine ? [req.engine] : this.order();
    const held: EngineId[] = [];
    let first = await this.runList(list, base, signal, !!req.engine, !!req.noCache, held);
    if (!first.ok && !first.aborted && req.retry && held.length) {
      const others = first.attempts.filter((a) => !held.includes(a.engine));
      first = await this.runList(held, base, signal, true, !!req.noCache);
      first.attempts = others.concat(first.attempts);
    }
    const second = req.secondLang;
    if (first.ok && req.from === 'auto' && second && second !== req.to && first.detectedFrom === req.to) {
      const again = await this.runList(
        [first.engine, ...list.filter((id) => id !== first.engine)],
        { text, from: first.detectedFrom, to: second }, signal, !!req.engine, !!req.noCache,
      );
      if (again.ok) {
        again.attempts = first.attempts.concat(again.attempts);
        again.detectedFrom = first.detectedFrom;
        return again;
      }
      if (!again.aborted) first.attempts = first.attempts.concat(again.attempts);  // why it is not in the second language
    }
    return first;
  }

  private async runList(list: readonly EngineId[], req: EngineRequest, signal: AbortSignal, explicit: boolean, noCache: boolean, held: EngineId[] = []): Promise<ChainResult> {
    const attempts: Attempt[] = [];
    let candidate: (EngineResult & { engine: EngineId }) | undefined;
    for (const id of list) {
      const engine = this.engines.get(id);
      if (!engine) continue;
      const why = engine.unavailable(req);
      if (why) { attempts.push({ engine: id, error: why, ms: 0 }); continue; }
      const pause = explicit ? undefined : this.pauseOf(id);
      if (pause) {
        if (this.now() >= (pause.retryAt ?? 0)) held.push(id);
        attempts.push({ engine: id, error: pause.why === 'quota' ? 'quota' : 'backoff', ms: 0 });
        continue;
      }

      const key = !noCache && req.text.length <= CACHE_MAX_TEXT ? `${id}|${req.from}|${req.to}|${req.text}` : '';
      let r = key ? this.cache.get(key) : undefined;
      const t0 = this.now();
      if (r) {
        this.cache.delete(key); this.cache.set(key, r); // LRU touch
      } else {
        const withKey = this.keys.get(id), turn = ++this.turn;
        try {
          r = await engine.translate(req, AbortSignal.any([signal, AbortSignal.timeout(engine.timeoutMs)]));
          // Chosen by hand, tested or retried, and it answers again. A request from before the pause says nothing about it.
          if (withKey === this.keys.get(id) && turn > (this.paused.get(id)?.since ?? 0) && this.paused.delete(id)) this.onPause(id);
        } catch (e) {
          if (signal.aborted) return { ok: false, aborted: true, attempts };
          const kind: ErrorKind = e instanceof EngineError ? e.kind : 'bad_response';
          const now = this.now();
          const wait = kind === 'rate_limited' ? (e as EngineError).waitMs ?? RETRY_MS : 0;
          const ms = Math.max(PAUSE_MS[kind] ?? 0, wait);
          if (ms && withKey === this.keys.get(id)) {
            // The longer of two pauses stays, but when Retry may ask is what the engine said last; an answer that names no time shortens nothing.
            const old = this.pauseOf(id);
            const { until, why } = old && old.until > now + ms ? old : { until: now + ms, why: kind };
            const named = (e as EngineError).waitMs !== undefined;
            const retryAt = Math.max(now + wait, named ? 0 : old?.retryAt ?? 0);
            const pause: Pause = { until, why, ms: until - now, retryAt, since: ++this.turn };
            this.paused.set(id, pause);
            this.onPause(id, pause);
          }
          attempts.push({ engine: id, error: kind, ms: this.now() - t0 });
          continue;
        }
      }
      const ms = this.now() - t0;
      if (!r.text.trim()) { attempts.push({ engine: id, error: 'empty', ms }); continue; }
      const from = r.detectedFrom || req.from;
      if (!explicit && suspiciousIdentical(req.text, r.text, from, req.to)) {
        attempts.push({ engine: id, error: 'identical', ms });
        candidate ??= { ...r, engine: id };
        continue;
      }
      if (key && !this.cache.has(key)) {
        this.cache.set(key, r);
        if (this.cache.size > CACHE_MAX) this.cache.delete(this.cache.keys().next().value!);
      }
      attempts.push({ engine: id, ms });
      return { ok: true, text: r.text, detectedFrom: r.detectedFrom, from: req.from, to: req.to, engine: id, dict: r.dict, attempts };
    }
    if (candidate) {
      return { ok: true, text: candidate.text, detectedFrom: candidate.detectedFrom, from: req.from, to: req.to, engine: candidate.engine, dict: candidate.dict, attempts };
    }
    return { ok: false, aborted: false, attempts };
  }
}
