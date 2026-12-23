# Burbuja

Selection-translation bubble for Firefox/Zen and Chrome/Brave: WXT + TypeScript + Preact, Firefox MV2 and Chrome MV3 build. Plane project BUR. Plan and measured endpoint facts: `docs/plans/implementation.md`. Public repo: no personal data in code, fixtures or commit messages.

## Gate

`scripts/gate` before every push. The pre-push hook (`.githooks/pre-push`, enable once per clone with `git config core.hooksPath .githooks`; not enabled by default) runs it only when every pushed ref is HEAD and the tree is clean, so the gated tree is the pushed commit. Fast tier, ~16 s: typecheck, unit tests on captured engine replies, both builds, the repo rules in `scripts/checks.mjs` (self-tested; each message names the fix), web-ext lint against `scripts/web-ext-lint-baseline.json`. `scripts/gate --full`, 2 to 4 min depending on the load of the machine: runs the Zen and the Brave e2e first, at the same time, on recorded engine replies, and last `tests/e2e/closed.py` on the release builds. Node never runs on the host: use `./scripts/npm …` / `./scripts/npx …` (docker).

## Verify on the real surface

The real surface is the built add-on in Zen. `./scripts/e2e [case…]` installs the WXT_E2E build into the host's Zen (headless, throwaway profile, in docker; DESK/X13) and drives real input: select text → icon → bubble → translation, the options page, the engine fallback.

- Engines: `E2E_ENGINES=replay` (default, `tests/e2e/fixtures/engines.json`, container without network), `live` (real Google/Bing: the explicit live check before a release or after a breakage report), `record` (live, and rewrites the fixture; review its diff). `E2E_BLOCK_GOOGLE=1` makes Google unreachable, so Bing must answer. `./scripts/npm run smoke` is the live engine canary without a browser.
- New or changed behaviour: add a case to `tests/e2e/cases.py` or `cases_more.py` (and to its `ALL`), show it failing, then passing. Both files run in both browsers; what a browser does its own way is a function that `setup()` in `tests/e2e_chrome/cases.py` replaces. `MOCK.fail`, `.hang` and `.late` make an engine fail, hang or answer late; `MOCK.seen` and `.full` are the requests. `E2E_NO_BUILD=1` tests the build that is already there, `E2E_CPUS=2` leaves the machine more air (4 by default).
- After every case both runners look for the texts of the cases (`TEXTS` in `cases_more.py`) in every console, pages and background: a new text in a test page goes into that list. Evidence: the `PASS`/`FAIL` lines; screenshots land in `.output/e2e/` (on failure, or `d.save_screenshot` in the case).
- After an e2e run `.output/` holds the WXT_E2E build (open shadow root): rebuild with `./scripts/npm run build` before loading or zipping `.output` by hand. The gate rebuilds first and refuses a build made with `WXT_E2E` set.
- The closed shadow root is no security boundary: in Firefox events give the page its nodes (`originalTarget`, `explicitOriginalTarget`, `rangeParent`). Every handler of a control goes through `actions.meant()` (`entrypoints/content/index.tsx`): trusted, a click inside of the box where we have put icon, bubble or menu, a key only on a control that the user went to. A new control does the same, and nothing secret goes into the root. The e2e builds have an open root and cannot see this: `E2E_MODULE=tests.e2e.closed ./scripts/e2e` and `E2E_MODULE=tests.e2e_chrome.closed ./scripts/e2e-chrome`, with `E2E_NO_BUILD=1` after `./scripts/npm run build`, run `pages/greedy.html` against the release builds.
- The shortcut translates in one frame: the background asks the top one, which answers with the frame that the user was in last (`command()` in `entrypoints/content/index.tsx`). A test that sends the command itself does both steps (`command_page`).
- Not automatable, ask Diego: real TTS playback (Web Audio stays suspended in the container) and the signed install in his Zen. Dev builds go in a separate Zen profile, never the one with the signed install (README FAQ).

### Chrome build in Brave

`./scripts/e2e-chrome [case…]` runs the cases of `tests/e2e/cases.py` and `cases_more.py` plus the Chrome-only ones in `tests/e2e_chrome/cases.py` in the host's Brave: strict page CSP, clipboard on plain http, the real shortcut key, audible playback, DeepL key without consent, translating after the service worker was stopped, the consent before the first translation, also in incognito. Headless, in docker, throwaway profile, no debugging port; Shields at its default. `BRAVE_BIN` takes another Chromium ELF, `E2E_ENGINES` is `replay` or `live` (record with `./scripts/e2e`), `E2E_BLOCK_GOOGLE=1` as above. On demand, not in the default list: `sw_real_idle` (~35 s, the browser's own idle stop), `real_write_limits` (~70 s, what `storage.sync` really refuses).

- `tests/e2e_chrome/cdp.py` is Selenium's WebDriver class over CDP on a pipe, so no chromedriver has to match the browser. A command it lacks raises NotImplementedError with its name: add it there.
- It builds into `.output/chrome-mv3-e2e` (`wxt build --mode e2e`), apart from the gate's output. To see a case fail, break the files in that directory and run with `E2E_NO_BUILD=1`; the next normal run rebuilds them.
- Any error thrown by the add-on's own code in the page fails the case.
- Nothing is translated in the Chrome build before the user agrees to the notice on our own page, `options.html#consent` (`Consent` in `entrypoints/options/main.tsx`). The bubble only asks to open it: a page can cover or move the bubble and get the click, so no button in it may give the consent, and `entrypoints/background.ts` takes that message only from our page and refuses everything (`needsConsent`) until then. The rule `consentOnOwnPage` in `scripts/checks.mjs` holds it. The run gives the consent once (`give_consent` in `run.py`); a case about it takes it away with `without_consent`, and `agree(d)` goes through our page. Unit tests of what only Chrome does: `tests/unit/chrome`.

### Real web pages

`./scripts/sites [--zen|--brave] [--smoke|name…]`: ~30 public pages in both browsers, one load each, results in `.output/sites/results.md`. Manual tool, never in the gate: a red line may be the site. Engine replies are canned locally except on the few pages marked live in `tests/sites/sites.py`. A bot check or login wall is recorded as "not testable", never worked around. Consent walls stay untouched, or are declined when the page has no other selectable text.

## Release

0.2.0 is the first version prepared as a listed AMO add-on, without `update_url` (0.1.0 was signed unlisted). `scripts/release` (`--dry-run` first) submits; whole procedure and listing texts in `docs/amo-listing.md`, what is sent in `docs/amo-metadata.json`. Per version: bump `package.json` + lock, `release_notes` and `approval_notes` (both start with "Burbuja X.Y.Z", the gate checks it), tag `vX.Y.Z`. A new host or data type goes into the manifest, `docs/privacy-policy.md` (EN + ES) and the listing together. `.github/workflows/release.yml` does the same when a `v*` tag is pushed (Actions run since 2026-12-12): pushing the tag IS the submission, so ask the owner before pushing it.

Chrome Web Store: same version and commit, listing texts and procedure in `docs/chrome-listing.md`. `scripts/release-chrome --dry-run` makes and checks the zip; the upload is by hand. Nothing published there yet. After a change in the look of the bubble or the options run `scripts/store-images` and look at every picture.
