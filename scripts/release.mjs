// Listed AMO submission of the version in package.json. Runs inside the node container; on a workstation call scripts/release.
// Zips the package and its sources, rebuilds from the sources archive alone and compares, runs the repo rules, uploads.
// --dry-run: everything but the upload; needs no credentials.
// Credentials: WEB_EXT_API_KEY and WEB_EXT_API_SECRET from the environment, handed only to web-ext, never as arguments.
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { appendFileSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, relative } from 'node:path';
import { submit } from './ci/submit.mjs';

const args = process.argv.slice(2);
// `npm run release --dry-run` (no `--`): npm keeps the flag for itself and says so only here. Without this it would upload.
const dry = args[0] === '--dry-run' || !!process.env.npm_config_dry_run;
delete process.env.npm_config_dry_run; // or the npm ci below would install nothing
if (args.some((a) => a !== '--dry-run')) fail('usage: release [--dry-run]');
delete process.env.WXT_E2E; // an e2e build must never reach AMO

const { version } = JSON.parse(readFileSync('package.json', 'utf8'));
const DIR = '.output/firefox-mv2';
const pkg = `.output/burbuja-${version}-firefox.zip`;
const sources = `.output/burbuja-${version}-sources.zip`;
const META = 'docs/amo-metadata.json';

function fail(msg) { console.error(`release: ${msg}`); process.exit(1); }
const run = (cmd, a, cwd) => execFileSync(cmd, a, { cwd, stdio: ['ignore', 'pipe', 'inherit'], encoding: 'utf8', maxBuffer: 1 << 26 });
const files = (dir) => readdirSync(dir, { recursive: true, withFileTypes: true }).filter((e) => e.isFile()).map((e) => relative(dir, join(e.parentPath, e.name))).sort();
const sha = (f) => createHash('sha256').update(readFileSync(f)).digest('hex');

const creds = {};
for (const k of ['WEB_EXT_API_KEY', 'WEB_EXT_API_SECRET']) { creds[k] = process.env[k]; delete process.env[k]; }
if (!dry) {
  const missing = Object.keys(creds).filter((k) => !creds[k]);
  if (missing.length) fail(`set ${missing.join(' and ')} in the environment (addons.mozilla.org/developers/addon/api/key/)`);
  const dirty = run('git', ['status', '--porcelain']);
  if (dirty) fail(`the submitted code must be a public commit, but the tree is not clean:\n${dirty}`);
  if (!run('git', ['tag', '--points-at', 'HEAD']).split('\n').includes(`v${version}`)) fail(`HEAD has no tag v${version} (package.json version)`);
}

run('npx', ['wxt', 'zip', '-b', 'firefox']);

const tracked = new Set(run('git', ['ls-files']).split('\n'));
const stray = run('unzip', ['-Z1', sources]).trim().split('\n').filter((f) => !tracked.has(f));
if (stray.length) (dry ? console.warn : fail)(`release: in the sources archive but not in git: ${stray.join(', ')}`);

console.log('release: rebuilding from the sources archive alone (npm ci + wxt build)');
const tmp = mkdtempSync(join(tmpdir(), 'burbuja-src-'));
let same = 0;
try {
  run('unzip', ['-q', sources, '-d', join(tmp, 'src')]);
  run('unzip', ['-q', pkg, '-d', join(tmp, 'pkg')]);
  run('npm', ['ci', '--no-audit', '--no-fund'], join(tmp, 'src'));
  run('npm', ['run', '-s', 'build-for-amo'], join(tmp, 'src'));  // the script that AMO's own builder looks for
  const rebuilt = join(tmp, 'src', DIR);
  const list = files(rebuilt);
  for (const [name, dir] of [['package', join(tmp, 'pkg')], [DIR, DIR]]) {
    const other = files(dir);
    if (String(other) !== String(list)) fail(`${name} and the rebuild have different files:\n${other}\n${list}`);
    for (const f of list) if (!readFileSync(join(rebuilt, f)).equals(readFileSync(join(dir, f)))) fail(`${name}: ${f} differs from the rebuild — the AMO reviewer would reject this build`);
  }
  same = list.length;
} finally {
  rmSync(tmp, { recursive: true, force: true });
}
console.log(`release: reproducible, ${same} files byte for byte equal (rebuild = package = ${DIR}) on node ${process.version}`);

console.log(run('node', ['scripts/checks.mjs']).trim());
for (const f of [pkg, sources, META]) console.log(`release: ${f} ${statSync(f).size} bytes sha256 ${sha(f)}`);

const cmd = ['sign', '--channel', 'listed', '--source-dir', DIR, '--amo-metadata', META, '--upload-source-code', sources,
  '--artifacts-dir', 'web-ext-artifacts', '--approval-timeout', '900000'];
if (dry) {
  console.log(`release: dry run, nothing uploaded. Would run: web-ext ${cmd.join(' ')}`);
} else {
  const end = await submit('node_modules/.bin/web-ext', cmd, { ...process.env, ...creds });
  if (end === 'failed') fail('web-ext failed, see docs/amo-listing.md, "If something goes wrong".');
  if (end === 'pending') {
    // not a failure: release.yml leaves out the steps that need the signed file
    if (process.env.GITHUB_OUTPUT) appendFileSync(process.env.GITHUB_OUTPUT, 'pending=true\n');
    console.log(`release: ${version} IS submitted and waits for a reviewer. Do not submit it again; next: docs/amo-listing.md, "After the approval".`);
    process.exit(0);
  }
  const xpi = readdirSync('web-ext-artifacts').filter((f) => f.endsWith('.xpi') && f.includes(version))[0];
  if (xpi) renameSync(`web-ext-artifacts/${xpi}`, `web-ext-artifacts/burbuja-${version}.xpi`);
  console.log(`release: ${version} is approved and signed: web-ext-artifacts/burbuja-${version}.xpi`);
}
