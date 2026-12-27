<h1 align="center">Burbuja</h1>

<p align="center">
  Translate selected text in a bubble, in <b>Firefox</b> and <b>Zen</b>, and in <b>Chrome</b> and <b>Brave</b>.<br>
  Select text on any page, click the small icon, read the translation. Dark by default, no account, no telemetry.
</p>

<p align="center">
  <a href="https://github.com/akunito/burbuja/releases/latest"><img alt="Download the latest release" src="https://img.shields.io/github/v/release/akunito/burbuja?label=download&color=6ea8ff&style=for-the-badge"></a>
  <a href="https://addons.mozilla.org/firefox/addon/burbuja-translate/"><img alt="Firefox Add-ons" src="https://img.shields.io/amo/v/burbuja-translate?label=Firefox%20Add-ons&color=6ea8ff&style=for-the-badge"></a>
  <a href="https://chromewebstore.google.com/detail/burbuja/bikbfckafaadibncbjhbpljfbddojpnj"><img alt="Chrome Web Store" src="https://img.shields.io/chrome-web-store/v/bikbfckafaadibncbjhbpljfbddojpnj?label=Chrome%20Web%20Store&color=6ea8ff&style=for-the-badge"></a>
  <img alt="Firefox 140+ and Zen" src="https://img.shields.io/badge/Firefox%20140%2B%20%C2%B7%20Zen-1b1f2a?style=for-the-badge">
  <a href="LICENSE"><img alt="License: MPL-2.0" src="https://img.shields.io/badge/license-MPL--2.0-3dd68c?style=for-the-badge"></a>
</p>

> **Built on [Simple Translate](https://github.com/sienori/simple-translate) and [TWP – Translate Web Pages](https://github.com/FilipePS/Traduzir-paginas-web).** The engine adapters (how to talk to Google's and Bing's free endpoints) are derived from those two MPL-2.0 projects; the bubble, the options page and the fallback chain are Burbuja's. If an engine stops answering, those projects are usually the first place a fix shows up: star and support them too.

<p align="center">
  <img src="docs/screenshots/panel-dark.png" width="640" alt="A Polish paragraph selected on an article; the dark bubble below it shows Polish (detected) → English and the English translation, with the Google engine chip, listen, copy, settings and close">
</p>

> The article in these pictures is a made-up demo page from the test suite; the translations are real answers from Google Translate.

## What this is

Burbuja is a small browser extension that translates **what you select**, where you are reading it. No new tab, no copy and paste, no page rewritten: a bubble opens next to the text and closes with <kbd>Esc</kbd> or a click outside.

It uses the **free Google Translate endpoints** first and falls back to **Bing** by itself when Google does not answer; **DeepL** joins the chain if you give it your own free API key. There is no Burbuja server, no account and no telemetry: the text you select goes only to the translation engines you enable, and only when you ask for a translation ([privacy policy](docs/privacy-policy.md)).

Licence: **MPL-2.0**, the same as the projects the engine code comes from.

## Download

- **Firefox / Zen**: [Burbuja on addons.mozilla.org](https://addons.mozilla.org/firefox/addon/burbuja-translate/).
- **Chrome / Brave**: [Burbuja in the Chrome Web Store](https://chromewebstore.google.com/detail/burbuja/bikbfckafaadibncbjhbpljfbddojpnj).
- **As a file, Firefox / Zen**: `burbuja-<version>.xpi` in the [latest release](https://github.com/akunito/burbuja/releases/latest), the same one, signed by Mozilla.

## Features

- **Translate a selection** — select text, click the small icon that appears next to it, and the bubble shows the translation. Or skip the icon and use <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>T</kbd> (<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Y</kbd> in Chrome and Brave).
- **Source language detected** ("Polish (detected)") and changeable in the bubble if the guess is wrong; the text is translated again at once.
- **Target language** — your browser's language by default, changeable in the bubble or in the options. A **second language** takes over when the text is already in your target language (English by default). If the two are the same, or the second is off, the bubble says so and you choose another.
- **Swap** — one click turns it around and translates the result back.
- **Engines with automatic fallback** — Google → Google (alt) → Bing → DeepL. If one fails the next one answers; the chip at the bottom says which one did, and its menu re-runs the text with another engine.
- **Dictionary for single words** — select one word and you also get its meanings by part of speech (from Google).
- **Movable** — drag the bubble if it covers something. It stays on top of the page, also in the page's dialogs, popovers and fullscreen.
- **Listen** (Google text-to-speech, or your browser's own voices if that fails or you switch both Google engines off) and **copy** the translation.
- **Dark, light or system theme**; the page's own styles never leak into the bubble.
- **Excluded sites**, a maximum selection length, and selections inside text fields ignored by default.
- **Interface in English, Spanish and Polish**, following the browser.

## Requirements

- **Firefox 140 or newer** on a computer, or **Zen** (current versions are fine). Not for Firefox for Android.
- Or **Chrome 140 or newer**, or **Brave** on that version of Chromium or newer. The test suite runs in Brave.
- An internet connection: the translation itself is done by Google, Bing or DeepL.

## Installation

### From addons.mozilla.org

In Firefox or Zen, open [Burbuja's page](https://addons.mozilla.org/firefox/addon/burbuja-translate/) and press *Add to Firefox*. Reload the tabs that were already open. Updates arrive by themselves. A Burbuja installed from a signed file moves to this version by itself and keeps its settings.

### From the Chrome Web Store

In Chrome or Brave, open [Burbuja's page](https://chromewebstore.google.com/detail/burbuja/bikbfckafaadibncbjhbpljfbddojpnj) and press *Add*. Reload the tabs that were already open. Updates arrive by themselves.

### From the signed file

Firefox and Zen only, for who prefers a file; it is the same one as on addons.mozilla.org.

1. **Download `burbuja-<version>.xpi`** from the [latest release](https://github.com/akunito/burbuja/releases/latest).
2. **Open it with Firefox or Zen**: clicking the downloaded file is usually enough; otherwise drag it onto a browser window, or *about:addons* → gear menu → *Install Add-on From File…*.
3. **Accept the prompt.** The browser shows the permissions: access to the sites you visit, needed to read your selection there, and that website content (the text you select) is shared. Click *Add*.

Updates arrive by themselves, like for any other add-on. Version 0.1.0 checks `updates.json` on this repository's GitHub Pages; later versions are updated by addons.mozilla.org.

## Using it

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/icon.png" alt="A selected paragraph with the small Burbuja icon where the mouse button was released"><br><sub><b>Select</b> — the small icon appears next to the selection; click it</sub></td>
    <td width="50%"><img src="docs/screenshots/dictionary.png" alt="One Spanish word selected; the bubble shows journey and the dictionary line noun: trip, travel, journey, tour, voyage, ride"><br><sub><b>One word</b> — the translation plus its dictionary entries</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/engine-menu.png" alt="The engine chip menu open with Google, Google (alt), Bing and DeepL"><br><sub><b>Engine menu</b> — re-run the same text with another engine</sub></td>
    <td width="50%"><img src="docs/screenshots/panel-light.png" alt="The light theme bubble translating a German paragraph into English"><br><sub><b>Light theme</b> — dark, light, or follow the system</sub></td>
  </tr>
</table>

| | |
|---|---|
| select text, click the icon | open the bubble |
| <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>T</kbd> | translate the selection without the icon (change it in *about:addons* → gear menu → *Manage Extension Shortcuts*). In Chrome and Brave: <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Y</kbd>, changed in *chrome://extensions/shortcuts*. If you have been in a frame of the page since you selected the text, it does nothing: select the text again |
| <kbd>Tab</kbd> after that shortcut | go into the bubble; <kbd>Esc</kbd> takes you back to where you were. Until then the cursor stays in the page; only the question about your data, the first time in Chrome and Brave, takes it at once. In the engine menu: <kbd>↑</kbd> <kbd>↓</kbd> <kbd>Home</kbd> <kbd>End</kbd> |
| source / target menus | change the detected language or the target; the text is translated again |
| ⇄ | swap the languages and translate the result back |
| engine chip (*Google ▾*) | which engine answered; its menu re-runs the text with another one |
| 🔊 | listen to the translation |
| ⧉ | copy the translation |
| ⚙ | open the options |
| drag the top bar or the footer | move the bubble; it stays there, always inside the window, until you close it or translate another selection |
| <kbd>Esc</kbd>, a click outside, or ✕ | close the bubble. A click in a frame of the page where add-ons cannot run does not |

## Engines and fallback

Burbuja tries the engines in the order set in the options, and moves to the next one when an engine fails (network error, block, rate limit):

1. **Google** — Google Translate's web endpoint (`translate-pa.googleapis.com`), no key.
2. **Google (alt)** — the older keyless `gtx` endpoint, used when the first one fails.
3. **Bing** — Microsoft Translator through the endpoint Microsoft Edge uses, no key.
4. **DeepL** — only with **your own DeepL API key**; a free one works too, up to the character limit that DeepL gives it. Without a key it is skipped, and when its limit is reached the bubble says so and the other engines answer. With a free key, DeepL may keep your texts and train its systems with them: see [Privacy](#privacy).

The Google and Bing endpoints are free and unofficial: they can change without notice, which is exactly why the chain exists. Each engine can be switched off, moved up or down, and checked with its **Test** button in the options.

## Options

*about:addons* → Burbuja → *Options* (Preferences), in Chrome and Brave *chrome://extensions* → Burbuja → *Details* → *Extension options*, or the ⚙ button in the bubble. Every change saves itself, except the DeepL key, which has a *Save* button.

<p align="center">
  <img src="docs/screenshots/options.png" width="560" alt="The options page: languages, engines with order and test buttons, DeepL key, theme and behaviour">
</p>

- **Languages** — *Translate into* (default: the browser's language) and *When the text is already in that language, translate into* (default: English; *Off* to disable).
- **Engines** — enable, order and test each engine; the **DeepL API key** is stored only on this device (`storage.local`, never synced). When you save one, Firefox and Zen ask whether Burbuja may send it to DeepL; without that permission DeepL is skipped.
- **Appearance** — theme: dark (default), light or system.
- **Behaviour** — when text is selected: show the small icon, or nothing and translate only with the shortcut; maximum characters per selection (5000); ignore selections inside text fields; show dictionary entries for single words; sites where Burbuja is disabled (one per line; each one covers its subdomains too); whether it may work in files on your computer, and where to allow it.

## Privacy

The developer of Burbuja receives **nothing**: no statistics, no analytics, no account, no server of its own. The translation services do receive the text you translate, which is why the install prompt of Firefox and Zen lists *website content*. Chrome and Brave do not say it at install, so there Burbuja does, on a page of its own the first time you ask for a translation, and sends nothing until you agree. Full text, in English and Spanish: [privacy policy](docs/privacy-policy.md).

The text you select is sent only to the translation engines you have enabled, and only when you ask for a translation:

- **translate-pa.googleapis.com**, **translate.googleapis.com** — Google Translate (and **translate.google.com** for text-to-speech when you press listen; not used if both Google engines are off).
- **edge.microsoft.com** — the Bing fallback.
- **api-free.deepl.com** / **api.deepl.com** — only if you saved a DeepL key (and, in Firefox and Zen, allowed sending it).

Settings are in the browser's sync storage, so Firefox Sync or Chrome sync copies them to your other devices if you use it for add-ons; the DeepL key never leaves this device except to DeepL.

Those services have their own privacy policies. With a **free DeepL key**, DeepL may keep your texts permanently and use them to train its systems, and its [terms](https://www.deepl.com/pro-license) do not allow personal data: do not use it for personal or confidential text. With a paid key it does neither. Do not translate text you would not paste into Google Translate yourself; add sites where you never want the icon to *excluded sites*.

## FAQ

**The icon does not appear.**
Check that the site is not in *excluded sites* and that *When text is selected* is set to *Show a small icon*. Selections inside text fields are ignored by default. Browser pages (about:, chrome://, the add-on stores) do not allow extensions to run. In Chrome and Brave, reload the tabs that were already open when you installed Burbuja.

**Nothing happens in a file on my computer (`file://`).**
Only you can allow that, with a switch of the browser. The end of *Options → Behaviour* shows whether it is on and helps you find it:

- Firefox 153 and newer, Zen: *about:addons* → Burbuja → *Permissions and data* → under *Optional*, the first switch, *Access local files on your computer*. Then reload the file. Older versions of Firefox have no such switch, and files just work.
- Chrome and Brave: *chrome://extensions* → Burbuja → *Details* → *Allow access to file URLs*. The browser then reloads Burbuja, so reload the pages that were open.

Pages on `localhost` need none of this. PDF files do not work yet, from your disk or from the web, because the browser shows them in a viewer of its own; nor do JSON files in Firefox and Zen.

**The chip says Bing instead of Google.**
Google did not answer (blocked network, rate limit, endpoint changed), so the next engine did. Nothing to do; if it keeps happening, *Options → Engines → Test* shows which engines work from your connection.

**Do I need a DeepL key?**
No. Google and Bing need no key. DeepL is optional and only used with your own key from deepl.com, free or paid. Read [Privacy](#privacy) before you use a free one.

**Burbuja stopped working and is missing from about:addons.**
Open the signed `.xpi` from the [latest release](https://github.com/akunito/burbuja/releases/latest) again and accept the install. Do not remove the add-on first: reinstalling keeps your settings and DeepL key, removing deletes them. This happens when a temporary copy with the same id (loaded from `about:debugging`) was active while the signed one was installed and the browser then closed without a clean shutdown (power off, crash): Firefox only re-shows the installed copy when the temporary one is removed during a clean shutdown.

**Listen does not play.**
It uses Google's text-to-speech and falls back to the browser's own speech voices when Google does not start playing within 2 seconds, or when both Google engines are switched off. If the browser has no voice either, the bubble says so; Firefox and Zen on Linux have voices only with a speech service such as speech-dispatcher. Check that the tab is not muted.

## Building from source

Nothing runs on the host: every npm command goes through a throwaway Node 24.14.0 container, pinned by digest in `scripts/npm`.

```bash
./scripts/npm ci
./scripts/npm run build      # .output/firefox-mv2 and .output/chrome-mv3
./scripts/npm test
./scripts/npm run lint:ext   # web-ext lint on the Firefox build
```

Load the Firefox build temporarily from `about:debugging` → This Firefox → Load Temporary Add-on → `.output/firefox-mv2/manifest.json`. Do this in a separate test profile, not in the profile where the signed build is installed: a temporary copy with the same id hides the installed one, and if the browser then ends without a clean shutdown the installed copy stays hidden and disabled (measured on Zen 1.22.1b; fix in the FAQ).

For Chrome and Brave: `chrome://extensions` → *Developer mode* → *Load unpacked* → the folder `.output/chrome-mv3`. A copy loaded like this does not update itself.

### Tests

```bash
scripts/gate                 # typecheck, unit tests, builds, repo rules, web-ext lint (pre-push hook)
scripts/gate --full          # + the Zen and the Brave e2e below at the same time, on recorded engine replies, also with Google blocked
git config core.hooksPath .githooks   # once per clone: run scripts/gate on every push
./scripts/npm test           # unit tests on captured engine responses
./scripts/npm run smoke      # live canary against Google/Bing/TTS
./scripts/e2e                # real input in Zen (headless, throwaway profile, host Zen from /nix), recorded engine replies
E2E_ENGINES=live ./scripts/e2e     # the same against the real Google/Bing
E2E_ENGINES=record ./scripts/e2e   # live, and rewrites tests/e2e/fixtures/engines.json
E2E_BLOCK_GOOGLE=1 ./scripts/e2e   # Google unreachable → fallback must answer
E2E_ENGINES=live ./scripts/e2e screenshots   # regenerates docs/screenshots/ (not part of the suite)
./scripts/e2e screenshots_options  # the three of the options page only, without the network
./scripts/e2e-chrome         # the same cases and the Chrome-only ones in the host's Brave (headless, throwaway profile)
./scripts/sites              # by hand: ~30 public pages in Zen and Brave, one load each; a red line may be the site
./scripts/store-images       # regenerates docs/chrome-store/ and the store icon (Brave, recorded engine replies)
./scripts/e2e migration      # the signed 0.1.0 updates to this version and then follows addons.mozilla.org, settings kept
scripts/release --dry-run    # everything of an addons.mozilla.org submission but the upload (docs/amo-listing.md)
scripts/release-chrome --dry-run   # makes the Chrome Web Store package, checks it and loads it in Brave (docs/chrome-listing.md)
```

### AMO reviewers

Build environment: Linux (Debian 12 container), Node 24.14.0 with its npm 11.9.0, which are the versions of the default AMO reviewer environment. The build is checked on x86-64; the default reviewer machine is ARM64, for which the lockfile has the native tools, but that has not been tried. From the unpacked source archive:

```bash
npm ci
npx wxt build -b firefox     # output: .output/firefox-mv2, byte for byte the submitted package
```

Versions after 0.3.0 also have `npm run build-for-amo`, the script that AMO's own builder looks for; it is the same build.

The same with Docker only, in the exact image the release is built with:

```bash
docker run --rm -v "$PWD:/app" -w /app node:24.14.0-bookworm@sha256:5a593d74b632d1c6f816457477b6819760e13624455d587eef0fa418c8d0777b sh -c 'npm ci && npx wxt build -b firefox'
```

All dependencies come from the npm registry at the versions in `package-lock.json`; the only one that ends up in the add-on, besides WXT's own runtime, is Preact. `scripts/release` makes the same rebuild from the source archive and stops if one byte differs. Tests and `docs/` are only in the [repository](https://github.com/akunito/burbuja), not in the archive.

Repository layout:

| | |
|---|---|
| `entrypoints/background.ts` | engine chain, messages from the bubble and the options page, shortcut |
| `entrypoints/content/` | the selection icon and the bubble (Preact, closed shadow root) |
| `entrypoints/options/` | the options page |
| `src/engines/` | Google, Bing and DeepL adapters and the fallback chain |
| `public/_locales/` | interface strings (en, es, pl) |
| `tests/` | unit tests, live smoke canary, e2e in Zen (`tests/e2e`) and Brave (`tests/e2e_chrome`), real pages (`tests/sites`) |
| `scripts/` | docker wrappers for npm/npx, the e2e runners, the gate, the store images and the releases |

Issues and pull requests are welcome here. Fixes to the free Google or Bing endpoints are worth sending upstream too, to [Simple Translate](https://github.com/sienori/simple-translate) and [TWP](https://github.com/FilipePS/Traduzir-paginas-web).

## Credits and licence

- **[Simple Translate](https://github.com/sienori/simple-translate)** (sienori) — MPL-2.0; the Google translation adapter is derived from it.
- **[TWP – Translate Web Pages](https://github.com/FilipePS/Traduzir-paginas-web)** (FilipePS) — MPL-2.0; the Bing (Edge endpoint) adapter and the Google text-to-speech endpoint come from it.
- Translations by Google Translate, Microsoft Translator and DeepL, through their public endpoints; Burbuja is not affiliated with any of them.

Burbuja is distributed under the **MPL-2.0**; the full text is [`LICENSE`](LICENSE).
