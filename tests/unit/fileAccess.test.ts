import { afterEach, expect, it, vi } from 'vitest';
import { fakeBrowser } from 'wxt/testing/fake-browser';
import { fileAccess } from '../../src/fileAccess';

afterEach(() => { vi.unstubAllGlobals(); });
/** answer: what the API says; an Error is thrown, undefined: there is no such API. */
function on(userAgent: string, answer: unknown) {
  vi.stubGlobal('navigator', { userAgent });
  Object.assign(fakeBrowser, { extension: answer === undefined ? {} : { isAllowedFileSchemeAccess: async () => { if (answer instanceof Error) throw answer; return answer; } } });
  return fileAccess();
}
const firefox = (v: number) => `Mozilla/5.0 (X11; Linux x86_64; rv:${v}.0) Gecko/20100101 Firefox/${v}.0`;

it.each([140, 152])('Firefox %i has no switch and says false although files work: nothing to show', async (v) => {
  expect(await on(firefox(v), false)).toBeUndefined();
});
it.each([153, 162])('Firefox %i: what the browser says', async (v) => {
  expect(await on(firefox(v), false)).toBe(false);
  expect(await on(firefox(v), true)).toBe(true);
});
it('no answer is never "off"', async () => {
  for (const a of [undefined, new Error('x'), null]) expect(await on(firefox(162), a)).toBeUndefined();
  expect(await on('something else', false)).toBeUndefined();
});
