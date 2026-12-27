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

/** Built content script: a page that knows the name of our element before it exists gets our closed shadow root (hostName in index.tsx). */
export function hostNameRandom(file, js) {
  const names = js.match(/burbuja-ui.{0,3}/g) ?? [];
  return names.length && names.every((n) => n === 'burbuja-ui-${')
    ? []
    : [`${file}: our element is named ${names.join(' and ') || 'something else'} — the name needs a random end in each page: with a known one the page defines that custom element first, and attachInternals() gives it our closed shadow root`];
}

/** storage.sync only in src/settings.ts: the DeepL key must never leave the device with the Firefox account. */
export function syncOnlyInSettings(file, src) {
  return file !== 'src/settings.ts' && /storage\.sync\b/.test(src)
    ? [`${file}: uses storage.sync — only src/settings.ts may (DeepL key stays in storage.local); add synced fields to Settings there`]
    : [];
}

/** Requests are made in two places, both without cookies and without the disk cache (tests/unit/requests.test.ts). */
export function requestsOnlyInTwo(file, src) {
  return !['src/engines/types.ts', 'src/tts.ts'].includes(file) && /\bfetch\(|\bXMLHttpRequest\b|\bsendBeacon\b|\bWebSocket\b|\bEventSource\b/.test(src)
    ? [`${file}: makes a request of its own — use doFetch (src/engines/types.ts), which leaves out cookies and the disk cache`]
    : [];
}

/** Text in pages is in frames too, also in frames without an address of their own. */
export function framesInManifest(browser, m) {
  const out = [];
  for (const c of m.content_scripts ?? []) {
    for (const k of ['all_frames', 'match_about_blank']) if (c[k] !== true) out.push(`${browser} manifest: ${k} of the content script is ${c[k]} — nothing would work in ${k === 'all_frames' ? 'frames' : 'about:blank and srcdoc frames'}; set it in entrypoints/content/index.tsx`);
  }
  return out;
}

// Keys that no code names, each with the reason why it stays. None now.
const UNUSED_OK = new Set([]);
/** Each text exists in every language with the same placeholders, and every text the code asks for exists. t() shows the bare key otherwise. */
export function texts(byLocale, sources) {
  const out = [];
  const { en } = byLocale;
  const holes = (m) => Object.keys(m.placeholders ?? {}).sort().join() + (m.message.match(/\$\w+\$/g) ?? []).sort().join();
  for (const [loc, messages] of Object.entries(byLocale)) {
    const f = `public/_locales/${loc}/messages.json`;
    for (const k of Object.keys(en)) if (!messages[k]?.message) out.push(`${f}: ${k} is missing — people with that language read the English text`);
    for (const [k, m] of Object.entries(messages)) {
      if (!en[k]) out.push(`${f}: ${k} is not in the English file, the default — add it there or drop it`);
      else if (holes(m) !== holes(en[k])) out.push(`${f}: ${k} does not have the placeholders of the English text`);
    }
  }
  const used = new Set([...sources.matchAll(/\bt\(\s*['"`](\w+)['"`]|['"`]((?:ui|opt|err)[A-Z]\w*)['"`]|__MSG_(\w+)__/g)].map((m) => m[1] ?? m[2] ?? m[3]));
  for (const k of used) if (!en[k]) out.push(`the code asks for the text ${k}, which is not in public/_locales/en/messages.json`);
  for (const k of Object.keys(en)) if (!used.has(k) && !UNUSED_OK.has(k)) out.push(`public/_locales: no code uses ${k} — drop it from the three files, or add it to UNUSED_OK in scripts/checks.mjs with the reason`);
  return out;
}

const RECEIVERS = ['Google', 'Microsoft Bing', 'DeepL'];
/** Chrome's data notice names everyone who gets the text, in every language. */
export function noticeNames(byLocale) {
  const out = [];
  for (const loc of ['en', 'es', 'pl']) {
    for (const name of RECEIVERS) if (!byLocale[loc]?.uiConsent?.message.includes(name)) out.push(`public/_locales/${loc}: uiConsent does not name ${name} — the user agrees to what this text says (docs/chrome-listing.md, Consent)`);
  }
  return out;
}

const HOSTS = ['https://translate-pa.googleapis.com/*', 'https://translate.googleapis.com/*', 'https://translate.google.com/*', 'https://edge.microsoft.com/*', 'https://api-free.deepl.com/*', 'https://api.deepl.com/*'];

/** The Firefox manifest asks for what 0.3.0 did: with a new permission every user is asked again at the update, or keeps the old version. */
export function firefoxPermissions(m) {
  const out = [];
  const want = ['storage', ...HOSTS].sort().join();
  if ([...(m.permissions ?? [])].sort().join() !== want) out.push(`Firefox manifest: permissions is [${m.permissions}], expected [${want}] — a new one needs docs/privacy-policy.md, docs/amo-listing.md and this list`);
  for (const k of ['optional_permissions', 'host_permissions', 'optional_host_permissions']) if (m[k]) out.push(`Firefox manifest: ${k} is set — nothing in Burbuja needs it`);
  if (m.content_scripts?.flatMap((c) => c.matches).join() !== '<all_urls>') out.push('Firefox manifest: the content script must match <all_urls> and nothing else');
  return out;
}

/** Firefox manifest goes to AMO as a listed add-on: AMO rejects update_url, and without the id it would create a new add-on. */
export function listedManifest(m) {
  const g = m.browser_specific_settings?.gecko ?? {};
  const out = [];
  if ('update_url' in g) out.push('manifest: gecko.update_url is set — remove it in wxt.config.ts: AMO rejects it (MANIFEST_UPDATE_URL) and installs would keep polling that URL instead of AMO');
  if (g.id !== 'burbuja@akunito.com') out.push(`manifest: gecko.id is ${g.id} — it must stay burbuja@akunito.com: AMO and existing installs know the add-on by it`);
  return out;
}

/** Chrome manifest: what docs/chrome-listing.md justifies and nothing else, and a shortcut that Chrome accepts. */
export function chromeManifest(m) {
  const out = [];
  const same = (what, got = [], want) => {
    if ([...got].sort().join() !== [...want].sort().join()) out.push(`Chrome manifest: ${what} is [${got}], expected [${want}] — a new one needs a justification in docs/chrome-listing.md, docs/privacy-policy.md and this list; Chrome disables the add-on at the update until the user accepts it`);
  };
  same('permissions', m.permissions, ['storage']);
  same('host_permissions', m.host_permissions, HOSTS);
  same('content script matches', m.content_scripts?.flatMap((c) => c.matches), ['<all_urls>']);
  for (const k of ['optional_permissions', 'optional_host_permissions', 'externally_connectable', 'web_accessible_resources']) if (m[k]) out.push(`Chrome manifest: ${k} is set — nothing in Burbuja needs it, see docs/chrome-listing.md`);
  if (m.minimum_chrome_version !== '140') out.push(`Chrome manifest: minimum_chrome_version is ${m.minimum_chrome_version}, expected 140 — older ones have no storage.local.setAccessLevel and the service worker does not start`);
  const keys = Object.values(m.commands ?? {}).flatMap((c) => Object.values(c.suggested_key ?? {}));
  if (!keys.length || keys.includes('Alt+Shift+T')) out.push(`Chrome manifest: the shortcut is ${keys.join() || 'missing'} — Alt+Shift+T is Chrome's own, the command would get no key at all (wxt.config.ts)`);
  return out;
}

/** The store's summary comes from the package: extDescription, at most 132 characters, and quoted in the listing. */
export function summaries(byLocale, listing) {
  const out = [];
  for (const [loc, text] of Object.entries(byLocale)) {
    if (!text || text.length > 132) out.push(`public/_locales/${loc}: extDescription is ${text?.length ?? 0} characters, Chrome allows 1-132`);
    if (!listing.includes(text)) out.push(`docs/chrome-listing.md: does not quote extDescription of ${loc} word for word — change both`);
  }
  return out;
}

/** What the reviewer of the Chrome Web Store reads (docs/chrome-test-steps.md). */
export function testInstructions(steps, version) {
  const text = /```text\n([\s\S]*?)\n```/.exec(steps)?.[1] ?? '';
  return text.endsWith(`/tree/v${version}`) && !/<\w/.test(text) ? [] : [`docs/chrome-test-steps.md: the test instructions must end with the link to the source of v${version} and have nothing left to fill in`];
}

/** Chrome: the user agrees on our own page only, below the full notice. In the bubble the page around could get the click. */
export function consentOnOwnPage(content, options) {
  const out = [];
  if (/type:\s*["'`]consent["'`]/.test(content)) out.push('Chrome content.js: sends the consent — no button in the bubble may, a page can hide it and get the click; only Consent in entrypoints/options/main.tsx');
  if (/\buiConsent\b/.test(content)) out.push('Chrome content.js: has the full notice (uiConsent) — it belongs on our page, next to the button that agrees to it; the bubble has uiAsk');
  if (!/type:\s*["'`]consent["'`]/.test(options) || !/\buiConsent\b/.test(options)) out.push('Chrome options page: no notice (uiConsent) with a button that sends the consent — nobody could agree');
  return out;
}

/** The consent before the first translation is in both halves of the Chrome build; Firefox asks at install and has none of it. */
export function noticeOnlyInChrome(firefox, chrome) {
  const out = [];
  for (const [n, js] of Object.entries(chrome)) if (!js.includes('needsConsent')) out.push(`Chrome ${n}: no consent code — the text would be sent without the consent that docs/chrome-listing.md promises (Consent)`);
  for (const [n, js] of Object.entries(firefox)) if (/needsConsent|uiConsent|uiAsk/.test(js)) out.push(`Firefox ${n}: has code of Chrome's data notice — put it behind import.meta.env.BROWSER !== 'firefox'`);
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
  return [...out, ...hostsDeclared(m.permissions, background, policy)];
}

/** Hosts allowed by the manifest vs the ones in the built background, and vs both languages of the privacy policy. */
export function hostsDeclared(permissions, background, policy) {
  const out = [];
  const [en, es = ''] = policy.split('\n## Español');
  const sentTo = new Set([...background.matchAll(/https:\/\/([a-z0-9.-]+)/g)].map((x) => x[1]));
  const allowed = new Set((permissions ?? []).flatMap((p) => /^https:\/\/([^/]+)\//.exec(p)?.[1] ?? []));
  for (const h of sentTo) if (!allowed.has(h)) out.push(`background: ${h} is not in host_permissions — add it in wxt.config.ts and to docs/privacy-policy.md, or remove the request`);
  for (const h of allowed) {
    if (!sentTo.has(h)) out.push(`manifest: host permission ${h} is unused — the stores want only the needed ones, drop it from wxt.config.ts`);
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

// UTF-8, SHA-256… are written like ticket numbers.
const TICKET = /\b(?!(?:UTF|SHA|ISO|RFC|MPL|CVE|WMT|BSD|NTREX|GPL|HTTP)-)[A-Z]{2,5}-\d{1,4}\b/;
const PRIVATE_URL = /:\/\/(?:[\w-]+\.)*(?:akunito\.com|[\w-]+\.(?:local|lan|ts\.net))\b|\b(?:192\.168|10\.\d+|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d+\.\d+\b|\/home\/(?!me\b)\w/;
/** The repo is public: no ticket numbers, no private addresses. Says where, not what: this output is in public CI logs. */
export function privateNames(file, text) {
  return text.split('\n').flatMap((l, i) => (TICKET.test(l) || PRIVATE_URL.test(l) ? [`${file}:${i + 1}: a ticket number or a private address — say it in words, the repo is public`] : []));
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
  for (const f of execFileSync('git', ['ls-files', '-co', '--exclude-standard'], { encoding: 'utf8' }).split('\n')) {
    if (/\.(md|m?[jt]sx?|py|css|html|json|ya?ml)$|^scripts\/\w+$/.test(f) && !/^package-lock|\/fixtures\//.test(f)) v.push(...privateNames(f, readFileSync(f, 'utf8')));
  }
  const css = readdirSync('entrypoints/content').filter((n) => n.endsWith('.css'));
  if (!css.length) v.push('no CSS in entrypoints/content — point pxOnly in scripts/checks.mjs at where the bubble CSS lives');
  for (const f of css) {
    const p = `entrypoints/content/${f}`;
    v.push(...pxOnly(p, readFileSync(p, 'utf8')));
  }
  const srcs = [...walk('src'), ...walk('entrypoints')];
  if (!srcs.some((f) => f === 'src/settings.ts')) v.push('src/settings.ts not found — point syncOnlyInSettings in scripts/checks.mjs at the settings module');
  for (const f of srcs) v.push(...syncOnlyInSettings(f, readFileSync(f, 'utf8')), ...requestsOnlyInTwo(f, readFileSync(f, 'utf8')));
  const locales = Object.fromEntries(readdirSync('public/_locales').map((l) => [l, JSON.parse(readFileSync(`public/_locales/${l}/messages.json`, 'utf8'))]));
  v.push(...texts(locales, [...srcs, 'wxt.config.ts'].map((f) => readFileSync(f, 'utf8')).join('\n')), ...noticeNames(locales));
  for (const p of ['.output/firefox-mv2/content-scripts/content.js', '.output/chrome-mv3/content-scripts/content.js']) {
    const js = readFileSync(p, 'utf8');
    v.push(...contentNoEngineHosts(p, js), ...noE2eBuild(p, js), ...hostNameRandom(p, js));
  }
  const dir = '.output/firefox-mv2';
  v.push(...noHosts(`${dir}/content-scripts/content.js`, readFileSync(`${dir}/content-scripts/content.js`, 'utf8')));
  for (const n of readdirSync(`${dir}/chunks`)) v.push(...noHosts(`${dir}/chunks/${n}`, readFileSync(`${dir}/chunks/${n}`, 'utf8')));
  const manifest = JSON.parse(readFileSync(`${dir}/manifest.json`, 'utf8'));
  const chrome = JSON.parse(readFileSync('.output/chrome-mv3/manifest.json', 'utf8'));
  v.push(...chromeManifest(chrome), ...framesInManifest('Chrome', chrome), ...framesInManifest('Firefox', manifest));
  v.push(...summaries(Object.fromEntries(Object.entries(locales).map(([l, m]) => [l, m.extDescription.message])), readFileSync('docs/chrome-listing.md', 'utf8')));
  v.push(...testInstructions(readFileSync('docs/chrome-test-steps.md', 'utf8'), JSON.parse(readFileSync('package.json', 'utf8')).version));
  const halves = (d) => ({ 'background.js': readFileSync(`.output/${d}/background.js`, 'utf8'), 'content.js': readFileSync(`.output/${d}/content-scripts/content.js`, 'utf8') });
  const options = readdirSync(`${dir}/chunks`).map((n) => readFileSync(`${dir}/chunks/${n}`, 'utf8')).join('\n');
  const own = halves('chrome-mv3');
  v.push(...noticeOnlyInChrome({ ...halves('firefox-mv2'), 'options page': options }, own));
  v.push(...consentOnOwnPage(own['content.js'], readdirSync('.output/chrome-mv3/chunks').map((n) => readFileSync(`.output/chrome-mv3/chunks/${n}`, 'utf8')).join('\n')));
  v.push(...listedManifest(manifest), ...firefoxPermissions(manifest), ...dataDeclared(manifest, readFileSync(`${dir}/background.js`, 'utf8'), options, readFileSync('docs/privacy-policy.md', 'utf8')));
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
  const ff = (over) => firefoxPermissions({ permissions: ['storage', ...HOSTS], content_scripts: [{ matches: ['<all_urls>'] }], ...over }).length;
  const cr = (over) => chromeManifest({ permissions: ['storage'], host_permissions: HOSTS, content_scripts: [{ matches: ['<all_urls>'] }], minimum_chrome_version: '140', commands: { c: { suggested_key: { default: 'Alt+Shift+Y' } } }, ...over }).length;
  const amo = (over, listing = 'N S D Burbuja 1.0.0') => amoMetadata(meta(over), listing, '1.0.0').length;
  const loc = (...keys) => Object.fromEntries(keys.map((k) => [k, { message: 'x' }]));
  const instr = (text) => testInstructions(`# Testing\n\n\`\`\`text\n${text}\n\`\`\`\n`, '1.0.0');
  const notice = (message) => Object.fromEntries(['en', 'es', 'pl'].map((l) => [l, { uiConsent: { message } }]));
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
    ['chromeManifest good', cr({}) === 0],
    ['firefoxPermissions good', ff({}) === 0],
    ['firefoxPermissions bad extra permission', ff({ permissions: ['storage', 'menus', ...HOSTS] }) === 1],
    ['firefoxPermissions bad host missing', ff({ permissions: ['storage'] }) === 1],
    ['firefoxPermissions bad optional', ff({ optional_permissions: ['file:///*'] }) === 1],
    ['chromeManifest bad extra permission', cr({ permissions: ['storage', 'tabs'] }) === 1],
    ['chromeManifest bad permission missing', cr({ permissions: undefined }) === 1],
    ['chromeManifest bad extra host', cr({ host_permissions: [...HOSTS, 'https://x.example/*'] }) === 1],
    ['chromeManifest bad optional host', cr({ optional_host_permissions: ['*://*/*'] }) === 1],
    ['chromeManifest bad old Chrome', cr({ minimum_chrome_version: undefined }) === 1 && cr({ minimum_chrome_version: '139' }) === 1],
    ['chromeManifest bad shortcut', cr({ commands: { c: { suggested_key: { default: 'Alt+Shift+T' } } } }) === 1],
    ['chromeManifest bad shortcut on one system', cr({ commands: { c: { suggested_key: { default: 'Alt+Shift+Y', linux: 'Alt+Shift+T' } } } }) === 1],
    ['chromeManifest bad no shortcut', cr({ commands: {} }) === 1],
    ['summaries good', summaries({ en: 'S'.repeat(132) }, 'S'.repeat(132)).length === 0],
    ['summaries bad long', summaries({ en: 'S'.repeat(133) }, 'S'.repeat(133)).length === 1],
    ['summaries bad not in the listing', summaries({ en: 'S' }, 'T').length === 1],
    ['privateNames good', privateNames('f', 'UTF-8, SHA-256, burbuja@akunito.com, storage.local, /home/me').length === 0],
    ['privateNames bad', ['see ' + 'AB' + '-12', 'http:/' + '/x.y.local/', '192' + '.168.1.2', '/home' + '/someone'].every((t) => privateNames('f', `a\n${t}`)[0]?.startsWith('f:2:'))],
    ['testInstructions good', instr('x tree https://h/tree/v1.0.0').length === 0],
    ['testInstructions bad another version', instr('https://h/tree/v0.9.0').length === 1 && instr('https://h/tree/v1.0.0.1').length === 1],
    ['testInstructions bad placeholder', instr('Key: <add it> https://h/tree/v1.0.0').length === 1],
    ['testInstructions bad none', testInstructions('', '1.0.0').length === 1],
    ['noticeOnlyInChrome good', noticeOnlyInChrome({ b: 'x' }, { b: 'r.needsConsent' }).length === 0],
    ['noticeOnlyInChrome bad missing', noticeOnlyInChrome({ b: 'x' }, { b: 'x' }).length === 1],
    ['noticeOnlyInChrome bad in Firefox', noticeOnlyInChrome({ b: 't("uiConsent")' }, { b: 'needsConsent' }).length === 1],
    ['consentOnOwnPage good', consentOnOwnPage('send({type:`askConsent`}),t(`uiAsk`)', 's({type:`consent`}),t(`uiConsent`),t(`uiConsentTitle`)').length === 0],
    ['consentOnOwnPage bad in the bubble', consentOnOwnPage('send({type:`consent`})', 's({type:`consent`}),t(`uiConsent`)').length === 1],
    ['consentOnOwnPage bad notice in the bubble', consentOnOwnPage('t(`uiConsent`)', 's({type:`consent`}),t(`uiConsent`)').length === 1],
    ['consentOnOwnPage bad no notice', consentOnOwnPage('', 's({type:`consent`}),t(`uiConsentTitle`)').length === 1 && consentOnOwnPage('', 't(`uiConsent`)').length === 1],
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
    ['hostNameRandom bad fixed', hostNameRandom('c.js', 'name:`burbuja-ui`,position:`inline`').length === 1],
    ['hostNameRandom bad one of two', hostNameRandom('c.js', 'x?`burbuja-ui`:`burbuja-ui-${f()}`').length === 1],
    ['hostNameRandom bad renamed', hostNameRandom('c.js', 'name:`bubble-ui`').length === 1],
    ['hostNameRandom good', hostNameRandom('c.js', 'name:`burbuja-ui-${crypto.getRandomValues(new Uint32Array(2)).join(`-`)}`').length === 0],
    ['requestsOnlyInTwo bad', requestsOnlyInTwo('src/audio.ts', 'await fetch(url)').length === 1],
    ['requestsOnlyInTwo good', requestsOnlyInTwo('src/audio.ts', 'await fetchTts(x); doFetch(y)').length + requestsOnlyInTwo('src/tts.ts', 'fetch(u)').length === 0],
    ['framesInManifest bad', framesInManifest('x', { content_scripts: [{ all_frames: true }] }).length === 1 && framesInManifest('x', { content_scripts: [{ match_about_blank: true }] }).length === 1],
    ['framesInManifest good', framesInManifest('x', { content_scripts: [{ all_frames: true, match_about_blank: true }] }).length === 0],
    ['texts good', texts({ en: loc('uiA', 'optB', 'extName'), pl: loc('uiA', 'optB', 'extName') }, `t(x ? 'uiA' : 'optB') __MSG_extName__`).length === 0],
    ['texts bad missing in one language', texts({ en: loc('uiA'), pl: {} }, `t('uiA')`).length === 1],
    ['texts bad only in one language', texts({ en: loc('uiA'), pl: loc('uiA', 'uiB') }, `t('uiA')`).length === 1],
    ['texts bad placeholder', texts({ en: loc('uiA'), pl: { uiA: { message: 'x $P1$', placeholders: { p1: {} } } } }, `t('uiA')`).length === 1],
    ['texts bad unknown key', texts({ en: loc('uiA') }, `t('uiA') t('uiNew')`).length === 1],
    ['texts bad unknown key in a table', texts({ en: loc('uiA') }, `t('uiA') { http: 'errHttp' }`).length === 1],
    ['texts bad unused', texts({ en: loc('uiA', 'uiB') }, `t('uiA')`).length === 1],
    ['noticeNames good', noticeNames(notice('Google, Microsoft Bing, DeepL')).length === 0],
    ['noticeNames bad', noticeNames({ ...notice('Google, Microsoft Bing, DeepL'), es: notice('Google, Microsoft Bing').es }).length === 1],
    ['noticeNames bad language missing', noticeNames({ en: notice('Google, Microsoft Bing, DeepL').en }).length === 6],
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

if (!import.meta.main) { /* scripts/release-chrome.mjs uses the rules on the zipped package */ }
else if (process.argv[2] === '--self-test') selfTest();
else {
  const v = run();
  for (const m of v) console.error(`RULE ${m}`);
  if (v.length) process.exit(1);
  console.log('rules: ok');
}
