// @vitest-environment happy-dom
import { readFileSync } from 'node:fs';
import { render } from 'preact';
import { describe, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import { type Actions, App, type ViewState } from '../../entrypoints/content/App';
import type { Attempt, ChainResult } from '../../src/engines/chain';

type Messages = Record<string, { message: string }>;
const texts = (loc: string): Messages => JSON.parse(readFileSync(`public/_locales/${loc}/messages.json`, 'utf8'));
const speak = (m: Messages, loc: string) => Object.assign(fakeBrowser.i18n, { getMessage: (k: string, sub = '') => m[k]?.message.replace('$P1$', sub) ?? '', getUILanguage: () => loc });

const DEEPL_SPENT: Attempt = { engine: 'deepl', error: 'quota', ms: 1 };
function bubble(result: ChainResult): HTMLElement {
  const s: ViewState = {
    theme: 'dark', at: [], anchor: { left: 0, top: 0, right: 9, bottom: 9 } as ViewState['anchor'], speaking: false, showDict: true, langs: [], langName: (c) => c,
    panel: { text: 'Hello', from: 'en', to: 'es', loading: false, result, enginesEnabled: ['deepl', 'bing'] },
  };
  const el = document.createElement('div');
  document.body.append(el);
  render(<App s={s} a={{} as Actions} />, el);
  return el;
}

describe.each([
  ['en', 'key has reached its character limit', /free key.*permanently.*train.*personal or confidential.*paid key/],
  ['es', 'ha llegado a su límite de caracteres', /clave gratuita.*para siempre.*entrenar.*personales o confidenciales.*clave de pago/],
  ['pl', 'klucz osiągnął limit znaków', /darmowym kluczu.*trwale.*trenowania.*osobistych ani poufnych.*płatnym kluczu/],
])('%s', (loc, spent, privacy) => {
  it('quota used up: the bubble says so, and who answered instead', () => {
    speak(texts(loc), loc);
    const note = bubble({ ok: true, text: 'Hola', detectedFrom: 'en', from: 'en', to: 'es', engine: 'bing', attempts: [DEEPL_SPENT, { engine: 'bing', ms: 1 }] }).querySelector('[data-testid=quota]');
    expect(note?.textContent).toContain(`DeepL: `);
    expect(note?.textContent).toContain(spent);
    expect(note?.textContent).toMatch(/Bing/);
  });
  it('quota used up in the second language: DeepL answered, so nobody did instead', () => {
    const m = texts(loc);
    speak(m, loc);
    const note = bubble({ ok: true, text: 'Hola', detectedFrom: 'es', from: 'auto', to: 'es', engine: 'deepl', attempts: [{ engine: 'deepl', ms: 1 }, DEEPL_SPENT] }).querySelector('[data-testid=quota]');
    expect(note?.textContent).toBe(`DeepL: ${m.errQuota!.message}`);
  });
  it('DeepL alone and its quota used up: Retry and the way to the settings are there', () => {
    const m = texts(loc);
    speak(m, loc);
    const buttons = [...bubble({ ok: false, aborted: false, attempts: [DEEPL_SPENT] }).querySelectorAll('[data-testid=error] button')].map((b) => b.textContent);
    expect(buttons).toEqual([m.uiRetry!.message, m.uiSettings!.message]);
  });
  it('quota used up and no other engine asked: the error says so; a rejected key keeps its own text', () => {
    const m = texts(loc);
    speak(m, loc);
    expect(bubble({ ok: false, aborted: false, attempts: [DEEPL_SPENT] }).querySelector('[data-testid=error]')?.textContent).toContain(spent);
    const rejected = bubble({ ok: false, aborted: false, attempts: [{ engine: 'deepl', error: 'auth', ms: 1 }] }).querySelector('[data-testid=error]')?.textContent;
    expect(rejected).toContain(`DeepL: ${m.errAuth!.message}`);
    expect(rejected).not.toContain(spent);
  });
  it('the options say, beside the DeepL key, what DeepL does with the texts', async () => {
    speak(texts(loc), loc);
    document.body.innerHTML = '<div id="app"></div>';
    vi.resetModules();
    await import('../../entrypoints/options/main');
    await vi.waitFor(() => expect(document.querySelector('#deepl')).toBeTruthy());
    expect(document.querySelector('#deepl')!.closest('.row')!.querySelector('#deepl-privacy')?.textContent).toMatch(privacy);
  });
});

const read = (f: string) => readFileSync(f, 'utf8');
const FREE_KEY = { en: /free (DeepL API |DeepL )?key.*permanently.*train.*personal data.*personal or confidential/i, es: /clave gratuita.*para siempre.*entrenar.*datos personales.*personales o confidenciales/ };

it('the privacy policy says the same, in both languages, and does not deny it further down', () => {
  const [en, es = ''] = read('docs/privacy-policy.md').split('\n## Español');
  expect(en).toMatch(FREE_KEY.en);
  expect(es).toMatch(FREE_KEY.es);
  expect(en).not.toMatch(/text you select is used only/);
  expect(es).not.toMatch(/texto que seleccionas se usa solo/);
});

it('so do the README and the description in each store, within its length', () => {
  expect(read('README.md').replaceAll('**', '')).toMatch(FREE_KEY.en);
  const { description } = JSON.parse(read('docs/amo-metadata.json')) as { description: Record<string, string> };
  const [chromeEn, chromeEs] = [...read('docs/chrome-listing.md').matchAll(/### Descrip(?:tion|ción)\n\n```text\n([\s\S]*?)\n```/g)].map((m) => m[1]!);
  for (const [text, says, max] of [[description['en-US'], FREE_KEY.en, 15000], [description['es-ES'], FREE_KEY.es, 15000], [chromeEn, FREE_KEY.en, 16000], [chromeEs, FREE_KEY.es, 16000]] as const) {
    expect(text).toMatch(says);
    expect(text!.length).toBeLessThanOrEqual(max);
  }
});

it('no text promises an amount or a month: DeepL changes its free plans, and the present one never renews', () => {
  for (const f of ['README.md', 'docs/amo-metadata.json', 'docs/chrome-listing.md', ...['en', 'es', 'pl'].map((l) => `public/_locales/${l}/messages.json`)]) {
    expect(read(f), f).not.toMatch(/500[.,\s]000|characters a month|monthly quota|caracteres al mes|cuota mensual|znaków miesięcznie|miesięczny limit/);
  }
});
