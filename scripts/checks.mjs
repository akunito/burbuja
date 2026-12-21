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

/** Firefox manifest goes to AMO as a listed add-on: AMO rejects update_url, and without the id it would create a new add-on. */
export function listedManifest(m) {
  const g = m.browser_specific_settings?.gecko ?? {};
  const out = [];
  if ('update_url' in g) out.push('manifest: gecko.update_url is set — remove it in wxt.config.ts: AMO rejects it (MANIFEST_UPDATE_URL) and installs would keep polling that URL instead of AMO');
  if (g.id !== 'burbuja@akunito.com') out.push(`manifest: gecko.id is ${g.id} — it must stay burbuja@akunito.com: AMO and existing installs know the add-on by it`);
  return out;
}

// In bundles of others, not requests: a link in a WXT warning, XML namespaces.
const INERT_HOSTS = new Set(['developer.mozilla.org', 'www.w3.org']);
/** Only the background talks to the network: a host in the content script or the options page is an undeclared request. */
export function noHosts(file, js) {
  const hosts = new Set([...js.matchAll(/https?:\/\/([a-z0-9.-]+)/gi)].map((x) => x[1]).filter((h) => !INERT_HOSTS.has(h)));
  return [...hosts].map((h) => `${file}: contains ${h} — requests belong in the background, where dataDeclared checks them; if it is only a link, add it to INERT_HOSTS in scripts/checks.mjs`);
}

/** Declared data types and hosts vs what the built background really sends, and vs what the privacy policy says. */
export function dataDeclared(m, background, options, policy) {
  const out = [];
  const d = m.browser_specific_settings?.gecko?.data_collection_permissions ?? {};
  const required = d.required ?? [];
  const optional = d.optional ?? [];
  const known = { websiteContent: background.match(ENGINE_HOSTS), authenticationInfo: /DeepL-Auth-Key/.test(background) };
  for (const [type, sent] of Object.entries(known)) {
    const declared = required.includes(type) || optional.includes(type);
    if (sent && !declared) out.push(`manifest: the background sends ${type} but data_collection_permissions does not declare it — add it in wxt.config.ts and to docs/privacy-policy.md`);
    if (!sent && declared) out.push(`manifest: ${type} is declared but nothing in the background sends it — drop it from data_collection_permissions`);
  }
  for (const type of [...required, ...optional]) if (!(type in known)) out.push(`manifest: data type ${type} is declared but dataDeclared in scripts/checks.mjs does not know what sends it — teach it or drop the type`);
  if (optional.includes('authenticationInfo') && !(/permissions\.getAll/.test(background) && /permissions\.request/.test(options))) {
    out.push('authenticationInfo is optional but the build does not ask for it (options: permissions.request) or check it (background: permissions.getAll) — see hasKeyConsent in src/settings.ts');
  }
  const [en, es = ''] = policy.split('\n## Español');
  const sentTo = new Set([...background.matchAll(/https:\/\/([a-z0-9.-]+)/g)].map((x) => x[1]));
  const allowed = new Set((m.permissions ?? []).flatMap((p) => /^https:\/\/([^/]+)\//.exec(p)?.[1] ?? []));
  for (const h of sentTo) if (!allowed.has(h)) out.push(`background: ${h} is not in host_permissions — add it in wxt.config.ts and to docs/privacy-policy.md, or remove the request`);
  for (const h of allowed) {
    if (!sentTo.has(h)) out.push(`manifest: host permission ${h} is unused — AMO wants only the needed ones, drop it from wxt.config.ts`);
    for (const [lang, text] of [['English', en], ['Spanish', es]]) if (!text.includes(h)) out.push(`docs/privacy-policy.md: the ${lang} text does not name ${h}`);
  }
  return out;
}

const LIMITS = { name: 50, summary: 250, description: 15000 }; // addons-server src/olympia/addons/models.py, read 2026-12-21
/** docs/amo-metadata.json (sent to AMO) within AMO's limits, and quoted word for word in docs/amo-listing.md. */
export function amoMetadata(meta, listing, version) {
  const out = [];
  const f = 'docs/amo-metadata.json';
  for (const [field, max] of Object.entries(LIMITS)) {
    if (!meta[field]?.['en-US']) out.push(`${f}: ${field} needs an en-US text (AMO's default locale)`);
    for (const [loc, text] of Object.entries(meta[field] ?? {})) {
      if (text.length > max) out.push(`${f}: ${field} ${loc} is ${text.length} characters, AMO allows ${max}`);
      if (!listing.includes(text)) out.push(`docs/amo-listing.md: does not quote ${field} ${loc} of ${f} word for word — change both`);
      if (field === 'summary' && /https?:|www\./.test(text)) out.push(`${f}: summary ${loc} has a URL, AMO refuses it`);
      if (/<\/?[a-z][^>]*>/i.test(text)) out.push(`${f}: ${field} ${loc} has HTML — AMO takes Markdown`);
    }
  }
  const notes = meta.version?.approval_notes ?? '';
  if (!notes || notes.length > 3000) out.push(`${f}: version.approval_notes is ${notes.length} characters, AMO allows 1-3000`);
  if (!listing.includes(notes)) out.push(`docs/amo-listing.md: does not quote version.approval_notes of ${f} word for word — change both`);
  const start = new RegExp(`^Burbuja ${version.replaceAll('.', '\\.')}(?!\\.?\\d)`);
  const texts = { approval_notes: notes };
  for (const [loc, text] of Object.entries(meta.version?.release_notes ?? { 'en-US': '' })) texts[`release_notes ${loc}`] = text;
  for (const [k, text] of Object.entries(texts)) if (!start.test(text)) out.push(`${f}: version.${k} must start with "Burbuja ${version}" — it still describes another version, rewrite it`);
  if (meta.version?.license !== 'MPL-2.0') out.push(`${f}: version.license must be MPL-2.0`);
  if (!meta.categories?.length || meta.categories.length > 3) out.push(`${f}: categories needs 1-3 slugs`);
  return out;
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
  const dir = '.output/firefox-mv2';
  v.push(...noHosts(`${dir}/content-scripts/content.js`, readFileSync(`${dir}/content-scripts/content.js`, 'utf8')));
  for (const n of readdirSync(`${dir}/chunks`)) v.push(...noHosts(`${dir}/chunks/${n}`, readFileSync(`${dir}/chunks/${n}`, 'utf8')));
  const manifest = JSON.parse(readFileSync(`${dir}/manifest.json`, 'utf8'));
  const options = readdirSync(`${dir}/chunks`).map((n) => readFileSync(`${dir}/chunks/${n}`, 'utf8')).join('\n');
  v.push(...listedManifest(manifest), ...dataDeclared(manifest, readFileSync(`${dir}/background.js`, 'utf8'), options, readFileSync('docs/privacy-policy.md', 'utf8')));
  v.push(...amoMetadata(JSON.parse(readFileSync('docs/amo-metadata.json', 'utf8')), readFileSync('docs/amo-listing.md', 'utf8'), JSON.parse(readFileSync('package.json', 'utf8')).version));
  let raw;
  try {
    raw = execFileSync('node_modules/.bin/web-ext', ['lint', '--source-dir', dir, '--output', 'json'], { encoding: 'utf8' });
  } catch (e) {
    raw = e.stdout; // exits 1 on lint errors; the JSON is still on stdout
  }
  v.push(...lintBaseline(JSON.parse(raw), JSON.parse(readFileSync('scripts/web-ext-lint-baseline.json', 'utf8'))));
  return v;
}

function selfTest() {
  const gecko = (g, permissions = ['storage', 'https://edge.microsoft.com/*']) => ({ permissions, browser_specific_settings: { gecko: { id: 'burbuja@akunito.com', ...g } } });
  const data = (required, optional = []) => gecko({ data_collection_permissions: { required, optional } });
  const bg = 'fetch("https://edge.microsoft.com/x")';
  const bgKey = `${bg};h="DeepL-Auth-Key ";b.permissions.getAll()`;
  const pol = 'edge.microsoft.com\n## Español\nedge.microsoft.com';
  const ver = (approval_notes, rel = 'Burbuja 1.0.0.') => ({ license: 'MPL-2.0', approval_notes, release_notes: { 'en-US': rel } });
  const meta = (over = {}) => ({ name: { 'en-US': 'N' }, summary: { 'en-US': 'S' }, description: { 'en-US': 'D' }, categories: ['c'], version: ver('Burbuja 1.0.0'), ...over });
  const amo = (over, listing = 'N S D Burbuja 1.0.0') => amoMetadata(meta(over), listing, '1.0.0').length;
  const cases = [
    ['listedManifest bad update_url', listedManifest(gecko({ update_url: 'https://x/u.json' })).length === 1],
    ['listedManifest bad id', listedManifest(gecko({ id: 'x@y' })).length === 1],
    ['listedManifest good', listedManifest(gecko({})).length === 0],
    ['dataDeclared bad none', dataDeclared(data(['none']), bg, '', pol).length === 2],
    ['dataDeclared bad key undeclared', dataDeclared(data(['websiteContent']), bgKey, '', pol).length === 1],
    ['dataDeclared bad key never asked for', dataDeclared(data(['websiteContent'], ['authenticationInfo']), bgKey, '', pol).length === 1],
    ['dataDeclared bad declared but not sent', dataDeclared(data(['websiteContent', 'authenticationInfo']), bg, '', pol).length === 1],
    ['dataDeclared bad unknown host', dataDeclared(data(['websiteContent']), `${bg};fetch("https://stats.example.com/")`, '', pol).length === 1],
    ['dataDeclared bad unused host', dataDeclared(gecko({ data_collection_permissions: { required: ['websiteContent'] } }, ['https://edge.microsoft.com/*', 'https://x.example/*']), bg, '', 'edge.microsoft.com x.example\n## Español\nedge.microsoft.com x.example').length === 1],
    ['dataDeclared bad host missing in one language', dataDeclared(data(['websiteContent']), bg, '', 'edge.microsoft.com edge.microsoft.com\n## Español\n').length === 1],
    ['dataDeclared good', dataDeclared(data(['websiteContent'], ['authenticationInfo']), bgKey, 'b.permissions.request(c)', pol).length === 0],
    ['amoMetadata bad long summary', amo({ summary: { 'en-US': 'S'.repeat(251) } }, `N ${'S'.repeat(251)} D Burbuja 1.0.0`) === 1],
    ['amoMetadata bad URL in summary', amo({ summary: { 'en-US': 'https://x' } }, 'N https://x D Burbuja 1.0.0') === 1],
    ['amoMetadata bad HTML', amo({ description: { 'en-US': '<b>D</b>' } }, 'N S <b>D</b> Burbuja 1.0.0') === 1],
    ['amoMetadata bad listing drifted', amo({}, 'N S other Burbuja 1.0.0') === 1],
    ['amoMetadata bad HTML with attributes', amo({ description: { 'en-US': '<a href="x">D</a>' } }, 'N S <a href="x">D</a> Burbuja 1.0.0') === 1],
    ['amoMetadata bad notes of another version', amo({ version: ver('Burbuja 0.9.0') }, 'N S D Burbuja 0.9.0') === 1],
    ['amoMetadata bad notes name the version later', amo({ version: ver('After Burbuja 1.0.0') }, 'N S D After Burbuja 1.0.0') === 1],
    ['amoMetadata bad notes of a longer version', amo({ version: ver('Burbuja 1.0.0.1') }, 'N S D Burbuja 1.0.0.1') === 1],
    ['amoMetadata bad stale release notes', amo({ version: ver('Burbuja 1.0.0', 'Burbuja 0.9.0.') }) === 1],
    ['noHosts bad', noHosts('c.js', 'fetch("https://stats.example.com/x")').length === 1],
    ['noHosts good', noHosts('c.js', '"http://www.w3.org/2000/svg" "https://developer.mozilla.org/x"').length === 0],
    ['amoMetadata good', amo({}) === 0],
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
