// Builds, zips and checks the Chrome package. Runs inside the node container; on a workstation call scripts/release-chrome.
// The rules look at the files unzipped from the package, not at .output/chrome-mv3. Nothing is uploaded.
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { appendFileSync, cpSync, existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, relative } from 'node:path';
import { chromeManifest, consentOnOwnPage, contentNoEngineHosts, hostsDeclared, noE2eBuild, noticeOnlyInChrome, summaries } from './checks.mjs';

const { version } = JSON.parse(readFileSync('package.json', 'utf8'));
const zip = `.output/burbuja-${version}-chrome.zip`;
const text = (f) => readFileSync(f, 'utf8');
const files = (dir) => readdirSync(dir, { recursive: true, withFileTypes: true }).filter((e) => e.isFile()).map((e) => relative(dir, join(e.parentPath, e.name))).sort();

// Everything a build makes today. A list of what may ship, not of what may not: a new kind of file has to be added here.
const SHIPS = [/^manifest\.json$/, /^background\.js$/, /^options\.html$/, /^content-scripts\/content\.js$/, /^chunks\/[\w-]+\.js$/, /^assets\/[\w-]+\.css$/, /^icon\/(\d+|128-store)\.png$/, /^_locales\/\w+\/messages\.json$/];
const NAME = 75; // developer.chrome.com/docs/extensions/reference/manifest/name, read 2026-12-23. The summary's 132 is in summaries().

/** Files that the manifest and the package's own pages name. */
function named(dir, m) {
  const out = new Set();
  const walk = (v) => {
    if (typeof v === 'string') { if (/^[^*:]+\.(js|css|html|png|svg|json)$/.test(v)) out.add(v.replace(/^\//, '')); }
    else if (v && typeof v === 'object') Object.values(v).forEach(walk);
  };
  walk(m);
  for (const page of [...out].filter((f) => f.endsWith('.html') && existsSync(join(dir, f)))) {
    for (const x of text(join(dir, page)).matchAll(/(?:src|href)="\/?([^":]+)"/g)) out.add(x[1]);
  }
  return [...out];
}

/** The hosts in the brackets after each service, one list per language. */
const policyHosts = (policy) => policy.split('\n## Español').map((t) => [...t.matchAll(/^- \*\*[^*]+\*\* \(([a-z0-9.,\s-]+)\)/gm)].flatMap((x) => x[1].split(/,\s*/)).sort());

function check(dir) {
  const has = (f) => existsSync(join(dir, f));
  if (!has('manifest.json')) return ['package: no manifest.json in the root of the zip — the store refuses it'];
  const out = [];
  const m = JSON.parse(text(join(dir, 'manifest.json')));
  if (m.manifest_version !== 3) out.push(`manifest_version is ${m.manifest_version} — the store takes only 3`);
  if (m.version !== version) out.push(`version is ${m.version}, package.json says ${version}`);
  for (const k of ['key', 'update_url', 'browser_specific_settings']) if (k in m) out.push(`${k} is set — it is not for a store package: remove it in wxt.config.ts`);
  out.push(...chromeManifest(m));

  const list = files(dir);
  for (const f of list) if (!SHIPS.some((r) => r.test(f))) out.push(`${f} is in the package — remove it, or add it to SHIPS in scripts/release-chrome.mjs if it belongs there`);
  for (const f of list) if (/\.(js|css)$/.test(f) && /sourceMappingURL=/.test(text(join(dir, f)))) out.push(`${f} points to a source map — build without them`);
  for (const f of named(dir, m)) if (!has(f)) out.push(`${f} is named in the package but not in it`);

  const locales = {};
  for (const l of readdirSync('public/_locales')) {
    if (has(`_locales/${l}/messages.json`)) locales[l] = JSON.parse(text(join(dir, `_locales/${l}/messages.json`)));
    else out.push(`_locales/${l} is not in the package — the store takes the listing's languages from there`);
  }
  if (!locales[m.default_locale]) out.push(`default_locale ${m.default_locale} is not in the package`);
  for (const [field, id] of [['name', 'extName'], ['description', 'extDescription']]) if (m[field] !== `__MSG_${id}__`) out.push(`${field} is not __MSG_${id}__ — the checks of the texts below look at that message`);
  for (const [l, msg] of Object.entries(locales)) {
    const name = msg.extName?.message ?? '';
    if (!name || name.length > NAME) out.push(`_locales/${l}: extName is ${name.length} characters, Chrome allows 1-${NAME}`);
  }
  out.push(...summaries(Object.fromEntries(Object.entries(locales).map(([l, msg]) => [l, msg.extDescription?.message])), text('docs/chrome-listing.md')));

  const js = (f) => (has(f) ? text(join(dir, f)) : '');
  const background = js('background.js');
  const content = js('content-scripts/content.js');
  const policy = text('docs/privacy-policy.md');
  out.push(...noE2eBuild('content.js', content), ...contentNoEngineHosts('content.js', content), ...noticeOnlyInChrome({}, { 'background.js': background, 'content.js': content }));
  out.push(...consentOnOwnPage(content, list.filter((f) => f.startsWith('chunks/')).map(js).join('\n')));
  out.push(...hostsDeclared(m.host_permissions, background, policy));
  const hosts = (m.host_permissions ?? []).map((h) => h.replace(/^https:\/\/|\/\*$/g, ''));
  policyHosts(policy).forEach((want, i) => {
    if (!want.length) out.push('docs/privacy-policy.md: no list of hosts found — adapt policyHosts in scripts/release-chrome.mjs to its new form');
    for (const h of want) if (!hosts.includes(h)) out.push(`docs/privacy-policy.md: the ${['English', 'Spanish'][i]} text names ${h}, the package has no permission for it`);
  });
  return out;
}

function differences(a, b) {
  const [x, y] = [files(a), files(b)];
  if (String(x) !== String(y)) return [`two builds have different files: ${x.filter((f) => !y.includes(f))} | ${y.filter((f) => !x.includes(f))}`];
  return x.filter((f) => !readFileSync(join(a, f)).equals(readFileSync(join(b, f)))).map((f) => `${f} differs between two builds of the same tree — the build is not reproducible`);
}

function build(dir) {
  execFileSync('npx', ['wxt', 'zip', '-b', 'chrome'], { stdio: ['ignore', 'pipe', 'inherit'] });
  execFileSync('unzip', ['-q', zip, '-d', dir]);
}

/** One broken copy per check. A copy that passes, or fails for another reason, is an error. */
function selfTest(good, tmp) {
  const manifest = (change) => (d) => { const f = join(d, 'manifest.json'); const m = JSON.parse(text(f)); change(m); writeFileSync(f, JSON.stringify(m)); };
  const message = (l, id, value) => (d) => { const f = join(d, `_locales/${l}/messages.json`); const m = JSON.parse(text(f)); m[id].message = value; writeFileSync(f, JSON.stringify(m)); };
  const add = (f, s) => (d) => appendFileSync(join(d, f), s);
  const drop = (f) => (d) => rmSync(join(d, f));
  const setKey = (k, v) => manifest((m) => { m[k] = v; });
  const cases = [
    ['Manifest V2', setKey('manifest_version', 2), /manifest_version is 2/],
    ['another version', setKey('version', '9.9.9'), /version is 9\.9\.9/],
    ['minimum_chrome_version', setKey('minimum_chrome_version', '100'), /minimum_chrome_version is 100/],
    ['extra permission', setKey('permissions', ['storage', 'tabs']), /permissions is \[storage,tabs\]/],
    ['permission missing', setKey('permissions', undefined), /permissions is \[\]/],
    ['optional host', setKey('optional_host_permissions', ['*://*/*']), /optional_host_permissions is set/],
    ['extra host', manifest((m) => m.host_permissions.push('https://x.example/*')), /host_permissions is/],
    ['host missing', manifest((m) => m.host_permissions.pop()), /host_permissions is/, /names api\.deepl\.com, the package has no permission/],
    ['key', setKey('key', 'AAAA'), /key is set/],
    ['update_url', setKey('update_url', 'https://x.example/u.xml'), /update_url is set/],
    ['browser_specific_settings', setKey('browser_specific_settings', { gecko: {} }), /browser_specific_settings is set/],
    ['shortcut', manifest((m) => { m.commands['translate-selection'].suggested_key.default = 'Alt+Shift+T'; }), /Alt\+Shift\+T is Chrome's own/],
    ['name too long', message('es', 'extName', 'N'.repeat(76)), /_locales\/es: extName is 76/],
    ['summary too long', message('en', 'extDescription', 'D'.repeat(133)), /extDescription is 133/],
    ['summary not in the listing', message('pl', 'extDescription', 'Inny tekst.'), /does not quote extDescription of pl/],
    ['name fixed in the manifest', setKey('name', 'Burbuja'), /name is not __MSG_extName__/],
    ['file of the manifest missing', drop('content-scripts/content.js'), /content-scripts\/content\.js is named/],
    ['icon missing', drop('icon/128-store.png'), /icon\/128-store\.png is named/],
    ['file of the options page missing', (d) => rmSync(join(d, files(d).find((f) => f.startsWith('chunks/')))), /chunks\/.* is named/],
    ['language missing', drop('_locales/es/messages.json'), /_locales\/es is not in the package/],
    ['source file', add('content.tsx', 'x'), /content\.tsx is in the package/],
    ['source map', add('background.js.map', '{}'), /background\.js\.map is in the package/],
    ['test file', add('background.test.js', 'x'), /background\.test\.js is in the package/],
    ['link to a source map', add('background.js', '\n//# sourceMappingURL=background.js.map'), /points to a source map/],
    ['WXT_E2E build', add('content-scripts/content.js', ';document.documentElement.dataset.burbuja="loaded"'), /is a WXT_E2E build/],
    ['engine host in the page', add('content-scripts/content.js', ';fetch("https://edge.microsoft.com/x")'), /engine code got bundled/],
    ['undeclared request', add('background.js', ';fetch("https://stats.example.com/")'), /stats\.example\.com is not in host_permissions/],
    ['no data notice', (d) => { const f = join(d, 'background.js'); writeFileSync(f, text(f).replaceAll('needsConsent', 'x')); }, /no consent code/],
    ['consent in the bubble', add('content-scripts/content.js', ';chrome.runtime.sendMessage({type:"consent"})'), /no button in the bubble may/],
    ['no notice on our page', (d) => { for (const n of files(d).filter((x) => x.startsWith('chunks/'))) writeFileSync(join(d, n), text(join(d, n)).replaceAll('uiConsent', 'x')); }, /nobody could agree/],
    ['no manifest in the root', drop('manifest.json'), /no manifest\.json in the root/],
    ['second build differs', add('background.js', ' '), /background\.js differs between two builds/],
    ['second build has another file', add('icon/200.png', 'x'), /two builds have different files/],
  ];
  let bad = 0;
  cases.forEach(([what, breakIt, ...want], i) => {
    const d = join(tmp, `broken-${i}`);
    cpSync(good, d, { recursive: true });
    breakIt(d);
    const got = what.startsWith('second build') ? differences(good, d) : check(d);
    const ok = want.every((r) => got.some((x) => r.test(x)));
    if (!ok) bad++;
    console.log(`${ok ? 'refused' : 'NOT REFUSED'}  ${what}\n${got.map((x) => `           ${x}`).join('\n')}`);
  });
  if (bad) { console.error(`release-chrome: ${bad} broken copies were not refused for their reason`); process.exitCode = 1; }
  else console.log(`release-chrome: self-test, ${cases.length} broken copies refused`);
}

const tmp = mkdtempSync(join(tmpdir(), 'burbuja-chrome-'));
try {
  const [a, b] = [join(tmp, 'a'), join(tmp, 'b')];
  build(a);
  build(b); // its zip is the one that stays in .output
  const v = [...check(b), ...differences(a, b)];
  for (const x of v) console.error(`RULE ${x}`);
  if (v.length) process.exitCode = 1;
  else {
    console.log(`release-chrome: ${files(b).length} files, all checks passed, two builds equal byte for byte`);
    if (process.argv[2] === '--self-test') selfTest(b, tmp);
    console.log(`release-chrome: ${zip} ${statSync(zip).size} bytes sha256 ${createHash('sha256').update(readFileSync(zip)).digest('hex')}`);
  }
} finally {
  rmSync(tmp, { recursive: true, force: true });
}
