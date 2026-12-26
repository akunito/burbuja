/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

export type EngineId = 'google' | 'google-gtx' | 'bing' | 'deepl';
export const ENGINE_IDS: readonly EngineId[] = ['google', 'google-gtx', 'bing', 'deepl'];

export type ErrorKind =
  | 'network' | 'timeout' | 'rate_limited' | 'auth' | 'quota' | 'unsupported_lang' | 'bad_response' | 'empty'
  | 'not_configured' | 'needs_permission' | 'aborted' | 'http' | 'identical' | 'backoff';

export class EngineError extends Error {
  /** waitMs: how long the engine asks to be left alone (Retry-After). */
  constructor(public kind: ErrorKind, public status = 0, public waitMs?: number) {
    super(status ? `${kind} (${status})` : kind);
  }
}

export interface DictEntry { pos: string; terms: string[] }

export interface EngineResult {
  text: string;
  /** Canonical code, '' when the engine did not report it (fixed source). */
  detectedFrom: string;
  dict?: DictEntry[];
}

export interface EngineRequest {
  text: string;
  /** 'auto' or canonical code. */
  from: string;
  /** Canonical code. */
  to: string;
}

export interface Engine {
  id: EngineId;
  timeoutMs: number;
  /** null = ready; otherwise why it cannot run (skipped silently by the chain). */
  unavailable(req: EngineRequest): ErrorKind | null;
  translate(req: EngineRequest, signal: AbortSignal): Promise<EngineResult>;
}

/** Whole seconds or an HTTP date, which is exactly what toUTCString() writes: Date.parse alone also reads "soon 2030". An hour at most. */
function retryAfter(v: string | null): number | undefined {
  if (!v) return;
  const at = new Date(v);
  const ms = /^\d+$/.test(v) ? +v * 1000 : at.toUTCString() === v ? +at - Date.now() : 0;
  return ms > 0 ? Math.min(ms, 3_600_000) : undefined;
}

/** Shared HTTP→ErrorKind mapping. 400 means "unsupported language" only where the adapter says so. */
export function httpError({ status, headers }: Response): EngineError {
  if (status === 429 || status === 503 || status === 529) return new EngineError('rate_limited', status, retryAfter(headers.get('Retry-After')));
  if (status === 401 || status === 403) return new EngineError('auth', status);
  return new EngineError('http', status);
}

// Measured 2026-12-21 on Zen 1.22.1b: a POST from the background carries "Origin: moz-extension://<uuid>", and that uuid is
// random per installation and permanent, so Bing and DeepL would get a stable identifier. Firefox counts hosts in the
// add-on's permissions as same-origin, and only in that mode does no-referrer turn the header into "Origin: null".
const ANONYMOUS: RequestInit = import.meta.env.BROWSER === 'firefox' ? { mode: 'same-origin', referrerPolicy: 'no-referrer' } : {};

export async function doFetch(url: string, init: RequestInit, signal: AbortSignal): Promise<Response> {
  try {
    return await fetch(url, { ...ANONYMOUS, ...init, signal, credentials: 'omit', cache: 'no-store' });
  } catch (e) {
    if (signal.aborted) throw new EngineError(signal.reason?.name === 'TimeoutError' ? 'timeout' : 'aborted');
    throw new EngineError('network');
  }
}
