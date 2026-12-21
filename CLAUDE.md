# Burbuja

Selection-translation bubble for Firefox/Zen: WXT + TypeScript + Preact, Firefox MV2 build plus a Chrome MV3 build. Plane project BUR. Plan and measured endpoint facts: `docs/plans/implementation.md`. Public repo: no personal data in code, fixtures or commit messages.

## Gate

`scripts/gate` before every push. The pre-push hook (`.githooks/pre-push`, enable once per clone with `git config core.hooksPath .githooks`; not enabled by default) runs it only when every pushed ref is HEAD and the tree is clean, so the gated tree is the pushed commit. Fast tier, ~16 s: typecheck, unit tests on captured engine replies, both builds, the repo rules in `scripts/checks.mjs` (self-tested; each message names the fix), web-ext lint against `scripts/web-ext-lint-baseline.json`. `scripts/gate --full`, ~50 s: runs the Zen e2e on recorded engine replies first. Node never runs on the host: use `./scripts/npm …` / `./scripts/npx …` (docker).

## Verify on the real surface

The real surface is the built add-on in Zen. `./scripts/e2e [case…]` installs the WXT_E2E build into the host's Zen (headless, throwaway profile, in docker; DESK/X13) and drives real input: select text → icon → bubble → translation, the options page, the engine fallback.

- Engines: `E2E_ENGINES=replay` (default, `tests/e2e/fixtures/engines.json`, container without network), `live` (real Google/Bing: the explicit live check before a release or after a breakage report), `record` (live, and rewrites the fixture; review its diff). `E2E_BLOCK_GOOGLE=1` makes Google unreachable, so Bing must answer. `./scripts/npm run smoke` is the live engine canary without a browser.
- New or changed behaviour: add a case to `tests/e2e/cases.py` (and to `ALL`), show it failing, then passing. Evidence: the `PASS`/`FAIL` lines; screenshots land in `.output/e2e/` (on failure, or `d.save_screenshot` in the case).
- After an e2e run `.output/` holds the WXT_E2E build (open shadow root): rebuild with `./scripts/npm run build` before loading or zipping `.output` by hand. The gate rebuilds first and refuses a build made with `WXT_E2E` set.
- Not automatable, ask Diego: real TTS playback (Web Audio stays suspended in the container) and the signed install in his Zen. Dev builds go in a separate Zen profile, never the one with the signed install (README FAQ).

## Release

0.2.0 is the first version prepared as a listed AMO add-on, without `update_url` (0.1.0 was signed unlisted). `scripts/release` (`--dry-run` first) submits; whole procedure and listing texts in `docs/amo-listing.md`, what is sent in `docs/amo-metadata.json`. Per version: bump `package.json` + lock, `release_notes` and `approval_notes` (both start with "Burbuja X.Y.Z", the gate checks it), tag `vX.Y.Z`. A new host or data type goes into the manifest, `docs/privacy-policy.md` (EN + ES) and the listing together. `.github/workflows/release.yml` does the same when a `v*` tag is pushed (Actions run since 2026-12-12): pushing the tag IS the submission, so ask the owner before pushing it. Distributed only for Firefox and Zen; the Chrome build stays in the gate but is not published.
