// Repo rules a machine can check. Runs inside the node container after the build (scripts/gate).
// Every violation message names the fix. `--self-test` proves each check fails on a bad sample.
import { execFileSync } from 'node:child_process';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const ENGINE_HOSTS = /translate-pa\.googleapis\.com|translate\.googleapis\.com|translate\.google\.com|edge\.microsoft\.com|deepl\.com/g;
const REL_UNIT = /(?<![\w-])\d*\.?\d+(rem|em)\b/g;

/** Bubble CSS: px only, rem/em follow the page's <html>/inherited font-size through the shadow root. */
export function pxOnly(file, css) {
  const out = [];
  for (const m of css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(REL_UNIT)) {
    out.push(`${file}: "${m[0]}" — use px in the bubble: rem/em follow the page's font-size into the shadow root (hostile_page e2e)`);
  }
  return out;
}

/** Built content script: no engine endpoints. Network, cache and the DeepL key live in the background. */
export function contentNoEngineHosts(file, js) {
  const hosts = [...new Set(js.match(ENGINE_HOSTS) ?? [])];
  return hosts.length
    ? [`${file}: contains ${hosts.join(', ')} — engine code got bundled into the content script; call the background via browser.runtime.sendMessage (src/messages.ts), never fetch from page context`]
    : [];
}

/** Built content script: not a WXT_E2E build (open shadow root + page-visible data-burbuja marks). */
export function noE2eBuild(file, js) {
  return /dataset\.burbuja\s*=/.test(js)
    ? [`${file}: is a WXT_E2E build (open shadow root, page-visible marks) — rebuild with ./scripts/npm run build; never zip, load or ship this output`]
    : [];
}

/** storage.sync only in src/settings.ts: the DeepL key must never leave the device with the Firefox account. */
export function syncOnlyInSettings(file, src) {
  return file !== 'src/settings.ts' && /storage\.sync\b/.test(src)
    ? [`${file}: uses storage.sync — only src/settings.ts may (DeepL key stays in storage.local); add synced fields to Settings there`]
    : [];
}

/** web-ext lint: 0 errors, and no warning beyond the committed baseline (count per code). */
export function lintBaseline(report, baseline) {
  const out = [];
  for (const e of report.errors ?? []) out.push(`web-ext lint error ${e.code}: ${e.message} (${e.file ?? ''}) — fix it; AMO rejects errors`);
  const seen = {};
  for (const w of report.warnings ?? []) seen[w.code] = (seen[w.code] ?? 0) + 1;
  for (const [code, n] of Object.entries(seen)) {
    const allowed = baseline[code] ?? 0;
    if (n > allowed) out.push(`web-ext lint: ${n}× ${code}, baseline allows ${allowed} — fix the new warning (do not raise scripts/web-ext-lint-baseline.json without a reason in the commit)`);
  }
  return out;
}

function walk(dir) {
  const out = [];
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const p = join(dir, e.name);
    if (e.isDirectory()) out.push(...walk(p));
    else if (/\.(ts|tsx|mts)$/.test(e.name)) out.push(p);
  }
  return out;
}

function run() {
  const v = [];
  const css = readdirSync('entrypoints/content').filter((n) => n.endsWith('.css'));
  if (!css.length) v.push('no CSS in entrypoints/content — point pxOnly in scripts/checks.mjs at where the bubble CSS lives');
  for (const f of css) {
    const p = `entrypoints/content/${f}`;
    v.push(...pxOnly(p, readFileSync(p, 'utf8')));
  }
  const srcs = [...walk('src'), ...walk('entrypoints')];
  if (!srcs.some((f) => f === 'src/settings.ts')) v.push('src/settings.ts not found — point syncOnlyInSettings in scripts/checks.mjs at the settings module');
  for (const f of srcs) v.push(...syncOnlyInSettings(f, readFileSync(f, 'utf8')));
  for (const p of ['.output/firefox-mv2/content-scripts/content.js', '.output/chrome-mv3/content-scripts/content.js']) {
    const js = readFileSync(p, 'utf8');
    v.push(...contentNoEngineHosts(p, js), ...noE2eBuild(p, js));
  }
  let raw;
  try {
    raw = execFileSync('node_modules/.bin/web-ext', ['lint', '--source-dir', '.output/firefox-mv2', '--self-hosted', '--output', 'json'], { encoding: 'utf8' });
  } catch (e) {
    raw = e.stdout; // exits 1 on lint errors; the JSON is still on stdout
  }
  v.push(...lintBaseline(JSON.parse(raw), JSON.parse(readFileSync('scripts/web-ext-lint-baseline.json', 'utf8'))));
  return v;
}

function selfTest() {
  const cases = [
    ['pxOnly bad', pxOnly('x.css', '.a { font-size: 1.2rem; margin: .5em }').length === 2],
    ['pxOnly good', pxOnly('x.css', '/* 1rem in a comment */ .a { width: 28px; transition: all 120ms }').length === 0],
    ...['translate-pa.googleapis.com', 'translate.googleapis.com', 'translate.google.com', 'edge.microsoft.com', 'api-free.deepl.com', 'api.deepl.com']
      .map((h) => [`contentNoEngineHosts bad ${h}`, contentNoEngineHosts('c.js', `fetch("https://${h}/x")`).length === 1]),
    ['contentNoEngineHosts good', contentNoEngineHosts('c.js', 'browser.runtime.sendMessage(m)').length === 0],
    ['noE2eBuild bad', noE2eBuild('c.js', 'document.documentElement.dataset.burbuja=`loaded`').length === 1],
    ['noE2eBuild good', noE2eBuild('c.js', 'e.dataset[t]=n').length === 0],
    ['syncOnlyInSettings bad', syncOnlyInSettings('entrypoints/options/main.tsx', 'browser.storage.sync.set({ deeplKey })').length === 1],
    ['syncOnlyInSettings good', syncOnlyInSettings('src/settings.ts', 'browser.storage.sync.get(SYNC_KEY)').length === 0],
    ['lintBaseline bad error', lintBaseline({ errors: [{ code: 'X', message: 'm' }], warnings: [] }, {}).length === 1],
    ['lintBaseline bad new warning', lintBaseline({ errors: [], warnings: [{ code: 'A' }, { code: 'A' }, { code: 'B' }] }, { A: 2 }).length === 1],
    ['lintBaseline good', lintBaseline({ errors: [], warnings: [{ code: 'A' }] }, { A: 2 }).length === 0],
  ];
  const bad = cases.filter(([, ok]) => !ok).map(([n]) => n);
  if (bad.length) { console.error(`checks self-test FAILED: ${bad.join(', ')}`); process.exit(1); }
  console.log(`checks self-test: ${cases.length} cases ok`);
}

if (process.argv[2] === '--self-test') selfTest();
else {
  const v = run();
  for (const m of v) console.error(`RULE ${m}`);
  if (v.length) process.exit(1);
  console.log('rules: ok');
}
