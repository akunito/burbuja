// Preloaded into scripts/ci/updates-json.mjs by `scripts/e2e migration`: AMO's version API answering for the package just built.
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

globalThis.fetch = async (url) => {
  const version = /\/versions\/v([\d.]+)\/$/.exec(url)?.[1];
  const hash = `sha256:${createHash('sha256').update(readFileSync(`.output/burbuja-${version}-firefox.zip`)).digest('hex')}`;
  return Response.json({ channel: 'listed', file: { status: 'public', url: `https://addons.mozilla.org/firefox/downloads/file/1/burbuja-${version}.xpi`, hash } });
};
