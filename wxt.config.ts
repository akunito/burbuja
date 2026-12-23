import { defineConfig } from 'wxt';

export default defineConfig({
  srcDir: '.',
  outDir: '.output',
  vite: () => ({
    oxc: { jsx: { runtime: 'automatic', importSource: 'preact' } },
  }),
  zip: {
    // For the AMO reviewer: only what builds the add-on (WXT drops *.test.ts by itself, half a test suite helps nobody).
    // scripts/release.mjs rebuilds from this archive and fails on any file in it that git does not track.
    excludeSources: ['docs/**', 'tests/**', 'vitest*.config.ts', 'CLAUDE.md', '**/__pycache__/**'],
  },
  hooks: {
    // The Chrome Web Store takes the 128 px icon from the package and wants 16 transparent pixels around the artwork. Only there:
    // at 16 to 48 px, and in the header of the options page, the margin makes it look too small. Made by scripts/store-images.
    'build:publicAssets': (wxt, files) => {
      if (wxt.config.browser === 'chrome') files.push({ absoluteSrc: `${wxt.config.root}/assets-src/store-icon-128.png`, relativeDest: 'icon/128-store.png' });
    },
  },
  manifest: ({ browser }) => ({
    name: '__MSG_extName__',
    description: '__MSG_extDescription__',
    default_locale: 'en',
    permissions: ['storage'],
    host_permissions: [
      'https://translate-pa.googleapis.com/*',
      'https://translate.googleapis.com/*',
      'https://translate.google.com/*',
      'https://edge.microsoft.com/*',
      'https://api-free.deepl.com/*',
      'https://api.deepl.com/*',
    ],
    icons: { 16: 'icon/16.png', 32: 'icon/32.png', 48: 'icon/48.png', 96: 'icon/96.png', 128: browser === 'chrome' ? 'icon/128-store.png' : 'icon/128.png' },
    commands: {
      'translate-selection': {
        // Alt+Shift+T is Chromium's own "focus the toolbar": it leaves the command without any key (measured, Brave 1.101).
        suggested_key: { default: browser === 'firefox' ? 'Alt+Shift+T' : 'Alt+Shift+Y' },
        description: '__MSG_cmdTranslateSelection__',
      },
    },
    ...(browser === 'firefox'
      ? {
          browser_specific_settings: {
            gecko: {
              id: 'burbuja@akunito.com',
              strict_min_version: '140.0',
              // No update_url: AMO rejects it (linter MANIFEST_UPDATE_URL); without it the browser asks AMO for updates.
              // No gecko_android either: AMO would then always list the add-on for Android, where it is untested.
              //
              // AMO requires this key for new add-ons since 2025-11-03; the built-in consent UI needs Firefox 140.
              // websiteContent: the selected text goes to Google/Bing/DeepL. authenticationInfo: the user's DeepL key goes
              // to DeepL; optional, so it is asked for when a key is saved (src/settings.ts), not of everyone at install.
              data_collection_permissions: { required: ['websiteContent'], optional: ['authenticationInfo'] },
            },
          },
        }
      : // storage.local.setAccessLevel (entrypoints/background.ts), which hides the DeepL key from content scripts: without it the
        // service worker does not start. Measured: missing in 124 and 139, there in 140.
        { minimum_chrome_version: '140' }),
  }),
});
