import { defineConfig } from 'vitest/config';
import { WxtVitest } from 'wxt/testing/vitest-plugin';

// What only the Chrome build does has its own project, tests/unit/chrome. test.env: Vitest keeps the import.meta.env.BROWSER
// of WxtVitest in one place for all projects, so without it both would test the same browser.
const project = async (browser: 'firefox' | 'chrome', include: string, exclude: string[] = []) => ({
  plugins: await WxtVitest({ browser }),
  test: { name: browser, include: [include], exclude, environment: 'node' as const, env: { BROWSER: browser } },
});

export default defineConfig({
  test: {
    projects: [
      await project('firefox', 'tests/unit/**/*.test.ts?(x)', ['tests/unit/chrome/**']),
      await project('chrome', 'tests/unit/chrome/**/*.test.ts'),
    ],
  },
});
