import { defineConfig } from 'vitest/config';
import { WxtVitest } from 'wxt/testing/vitest-plugin';

export default defineConfig({
  plugins: [WxtVitest({ browser: 'firefox' })],
  test: { include: ['tests/unit/**/*.test.ts?(x)'], environment: 'node' },
});
