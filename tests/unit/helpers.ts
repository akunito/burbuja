import { readFileSync } from 'node:fs';
import { vi } from 'vitest';
import { speakFallback } from '../../src/audio';

export const fixture = (name: string): string => readFileSync(new URL(`../fixtures/${name}`, import.meta.url), 'utf8');

export interface Call { url: string; init?: RequestInit }

/** Replaces global fetch; handler returns [status, body] or throws. Records calls. */
export function mockFetch(handler: (url: string, init?: RequestInit) => [number, string] | Promise<[number, string]>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    calls.push({ url: String(url), init });
    if (init?.signal?.aborted) throw new DOMException('aborted', 'AbortError');
    const [status, body] = await handler(String(url), init);
    return new Response(body, { status });
  });
  return calls;
}

export const signal = (): AbortSignal => new AbortController().signal;

interface Said { text: string; lang: string; onstart(): void; onboundary(): void; onend(): void; onerror(): void }
/** A speechSynthesis that does nothing by itself. */
export function speech(voices: number) {
  const said: Said[] = [], heardBy = new Set<() => void>(), cancel = vi.fn();
  const synth = {
    speaking: false, cancel, getVoices: () => Array(voices).fill({}), speak: (u: Said) => said.push(u),
    addEventListener: (_: string, f: () => void) => heardBy.add(f), removeEventListener: (_: string, f: () => void) => heardBy.delete(f),
  };
  vi.stubGlobal('SpeechSynthesisUtterance', class { lang = ''; constructor(public text: string) {} });
  vi.stubGlobal('speechSynthesis', synth);
  return {
    said, cancel, synth, listeners: () => heardBy.size,
    load: (n: number) => { voices = n; for (const f of [...heardBy]) f(); },
    speak: (text = 'Hola') => {
      const r: { got?: boolean } = {};
      void speakFallback(text, 'es').then((x) => { r.got = x; });
      cancel.mockClear();
      return r;
    },
  };
}
