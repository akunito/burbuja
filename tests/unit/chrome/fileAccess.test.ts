import { afterEach, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import { fileAccess } from '../../../src/fileAccess';

afterEach(() => { vi.unstubAllGlobals(); });
/** answer: what the API says; an Error is thrown, undefined: there is no such API. */
function on(userAgent: string, answer: unknown) {
  vi.stubGlobal('navigator', { userAgent });
  Object.assign(fakeBrowser, { extension: answer === undefined ? {} : { isAllowedFileSchemeAccess: async () => { if (answer instanceof Error) throw answer; return answer; } } });
  return fileAccess();
}

it('Chrome: what the browser says, and no answer is never "off"', async () => {
  const chrome = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36';
  expect(await on(chrome, false)).toBe(false);
  expect(await on(chrome, true)).toBe(true);
  for (const a of [undefined, new Error('x')]) expect(await on(chrome, a)).toBeUndefined();
});
