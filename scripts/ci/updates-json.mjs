// Hands the self-distributed 0.1.0 over to AMO: adds a listed version to updates.json (branch gh-pages).
// 0.1.0 is the only release with an update_url, so it alone polls that file; the version it gets from here has none and
// asks AMO from then on (tests/e2e/migration.py). Later releases need no entry; run it again only when AMO disabled the
// version offered here, with its successor, which replaces the entry. The file must stay online.
//   npm run handover -- <version> <path to updates.json>     edits the file, the caller commits it
import { readFileSync, writeFileSync } from 'node:fs';

const [version, file] = process.argv.slice(2);
if (!/^\d+\.\d+\.\d+$/.test(version ?? '') || !file) throw new Error('usage: updates-json.mjs <version> <path to updates.json>');
const id = 'burbuja@akunito.com';
const AMO = 'https://addons.mozilla.org/';

const data = JSON.parse(readFileSync(file, 'utf8'));
const { updates } = data.addons[id];
const old = updates.findIndex((u) => u.update_link.startsWith(AMO));
if (updates[old]?.version === version) {
  console.log(`updates.json already offers ${version} from AMO, nothing to do`);
} else {
  const res = await fetch(`${AMO}api/v5/addons/addon/${id}/versions/v${version}/`);
  if (!res.ok) throw new Error(`AMO has no public version ${version} (HTTP ${res.status}): run this after the approval`);
  const v = await res.json();
  // the file must be the approved, signed, public one: an unlisted or pending version would break the update for everyone
  if (v.channel !== 'listed' || v.file.status !== 'public' || !v.file.url.startsWith(AMO)) throw new Error(`AMO version ${version}: channel ${v.channel}, status ${v.file.status}, ${v.file.url}`);
  if (old >= 0) updates.splice(old, 1);
  updates.push({ version, update_link: v.file.url, update_hash: v.file.hash });
  writeFileSync(file, JSON.stringify(data, null, 2) + '\n');
  console.log(`updates.json: ${version} → ${v.file.url}`);
}
