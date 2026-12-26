/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { browser } from 'wxt/browser';
import type { Pause } from './engines/chain';
import { ENGINE_IDS, type EngineId } from './engines/types';

export type Theme = 'dark' | 'light' | 'system';
export type Trigger = 'icon' | 'shortcut';

export interface Settings {
  v: 1;
  /** '' = follow the browser's preferred language. */
  targetLang: string;
  /** Target used when the text is already in targetLang. '' = off. */
  secondLang: string;
  engines: { id: EngineId; enabled: boolean }[];
  theme: Theme;
  trigger: Trigger;
  maxChars: number;
  ignoreEditable: boolean;
  showDict: boolean;
  excludedHosts: string[];
}

export const DEFAULTS: Settings = {
  v: 1,
  targetLang: '',
  secondLang: 'en',
  engines: ENGINE_IDS.map((id) => ({ id, enabled: true })),
  theme: 'dark',
  trigger: 'icon',
  maxChars: 5000,
  ignoreEditable: true,
  showDict: true,
  excludedHosts: [],
};

const SYNC_KEY = 'settings';
// The DeepL key never goes to storage.sync (it would leave the device with the Firefox account).
export const DEEPL_KEY = 'deeplKey';

/**
 * Chrome build: the user agreed to the data notice. A number, so that a notice with new contents can ask again. Not one of
 * the settings: those are saved as a whole, also by an options tab that is older than the consent, and they are synced.
 */
export const CONSENT_KEY = 'consent';
export const CONSENT_VERSION = 1;

const PLAIN_HOST = /^[a-z0-9_-]+(\.[a-z0-9_-]+)*$/;
/** What `https//example.com`, `http:/example.com` and the like leave as the name: it would exclude nothing, and nobody would know. */
const SLIP = /^https?$/;
/**
 * The host that a line of the list of excluded sites means, written as location.hostname has it: also for a whole address, a port, a
 * path, `*.host` and a name with other letters than ASCII. undefined: not a site.
 */
export function siteOf(line: string): string | undefined {
  const x = line.trim().toLowerCase();
  if (PLAIN_HOST.test(x)) return SLIP.test(x) ? undefined : x;  // nearly always, and in every page: new URL() only for the others
  const rest = x.replace(/^[a-z*][a-z0-9*.+-]*:\/\//, '').replace(/^\*?\./, '');
  if (!rest || /^[/\\]/.test(rest)) return;  // file:///home would become the host `home`
  try {
    const u = new URL(`http://${rest}`), h = u.hostname.replace(/\.$/, '');
    return !u.username && !SLIP.test(h) && (PLAIN_HOST.test(h) || h.startsWith('[')) ? h : undefined;
  } catch { /* spaces, an impossible port… */ }
}
/** What cannot be read stays as it is: it excludes nothing, and the options page says so. */
const toSites = (hosts: readonly unknown[]): string[] =>
  [...new Set(hosts.filter((h): h is string => typeof h === 'string' && !!h.trim()).map((h) => siteOf(h) ?? h.trim()))];

/** Merge stored data over defaults; unknown engines dropped, new engines appended enabled. */
export function normalize(raw: unknown): Settings {
  const s = { ...DEFAULTS, ...(raw && typeof raw === 'object' ? (raw as Partial<Settings>) : {}) } as Settings;
  const seen = new Set<EngineId>();
  const engines: Settings['engines'] = [];
  for (const e of Array.isArray(s.engines) ? s.engines : []) {
    if (e && ENGINE_IDS.includes(e.id) && !seen.has(e.id)) { seen.add(e.id); engines.push({ id: e.id, enabled: !!e.enabled }); }
  }
  for (const id of ENGINE_IDS) if (!seen.has(id)) engines.push({ id, enabled: true });
  s.engines = engines;
  if (!Number.isFinite(s.maxChars) || s.maxChars < 1) s.maxChars = DEFAULTS.maxChars;
  s.excludedHosts = Array.isArray(s.excludedHosts) ? toSites(s.excludedHosts) : [];
  s.v = 1;
  return s;
}

const readSettings = async (): Promise<Settings> => normalize((await browser.storage.sync.get(SYNC_KEY))[SYNC_KEY]);

export async function saveSettings(s: Settings): Promise<void> {
  await browser.storage.sync.set({ [SYNC_KEY]: normalize(s) });
}

/** The edited list of excluded sites as typed, plus what was added and minus what was removed elsewhere since the editing began at `base`. */
export const mergeHosts = (base: readonly string[], mine: readonly string[], newest: readonly string[]): string[] => {
  const sites = toSites(mine);
  return [
    ...sites.filter((h) => newest.includes(h) || !base.includes(h)),
    ...newest.filter((h) => !base.includes(h) && !sites.includes(h)),
  ];
};

function onSettingsChanged(cb: (s: Settings) => void): () => void {
  const l = (changes: Record<string, { newValue?: unknown }>, area: string) => {
    if (area === 'sync' && changes[SYNC_KEY]) cb(normalize(changes[SYNC_KEY].newValue));
  };
  browser.storage.onChanged.addListener(l);
  return () => browser.storage.onChanged.removeListener(l);
}

export interface LiveSettings {
  /** The newest value known, undefined until there is one. */
  readonly now: Settings | undefined;
  /** Rejects when storage cannot be read, and the next call reads again: defaults here would ignore the user's exclusions
   *  and switched off engines, for as long as the page or the background lives. */
  load(): Promise<Settings>;
  /** The next load() reads storage again, also for who is waiting for a read that started before. */
  forget(): void;
}

/**
 * Settings read from storage on the first load(), then kept current by storage events. A change that arrives during a read
 * wins over it: that read may be older.
 */
export function liveSettings(onChange?: (s: Settings) => void): LiveSettings {
  let now: Settings | undefined;
  let reading: Promise<Settings> | undefined;
  onSettingsChanged((s) => { now = s; onChange?.(s); });
  const load = (): Promise<Settings> => {
    if (now) return Promise.resolve(now);
    if (reading) return reading;
    const p: Promise<Settings> = readSettings().then(
      (s) => {
        if (reading !== p) return load();
        reading = undefined;
        return (now ??= s);
      },
      (e) => {
        if (reading !== p) return load();
        reading = undefined;
        if (now) return now;
        throw e;
      },
    );
    return (reading = p);
  };
  return {
    get now() { return now; },
    load,
    forget() { now = reading = undefined; },
  };
}

export interface SettingsEditor {
  /** Rejects when storage cannot be read. */
  load(): Promise<Settings>;
  /** Resolves once the change is stored, which can take a minute (editSettings). Rejects when it never will be: TooLong, or
   *  the settings cannot be read. Then what is stored stays on screen. */
  save(change: (newest: Settings) => Partial<Settings>): Promise<void>;
  /** The page goes away: writes at once what waits for the write under way. */
  flush(): void;
}

/** storage.sync takes 8192 bytes per item, name included, and all settings are one item. That is a list of about 350 sites. */
const MAX_ITEM_BYTES = 8192;
export class TooLong extends Error {}
const tooLong = (s: Settings) => new TextEncoder().encode(SYNC_KEY + JSON.stringify(s)).length > MAX_ITEM_BYTES;
const RETRY_MS = 5000;

/**
 * For the options page: follows changes made elsewhere (another tab, sync) and applies each own change to the newest value,
 * never to what was on screen. The write starts in the task of the click, without a read before it: a page left right after
 * the click would lose the change (measured in Brave with a lock and a read first: 16-50 ms). Two tabs changed within the
 * time that an event takes can still overwrite each other: a few ms, but on a loaded machine once more than 0.2 s (Zen 1.27). `show` gets every value to put on screen after load().
 *
 * One write at a time. Firefox can store overlapping writes in another order: of three set() without a wait the last one was
 * lost in 2 to 5 of 600 (storage.sync in Zen 1.22; storage.local 0). Changes during a write go together in the next one.
 *
 * Chrome refuses writes after 120 in a minute. From the first refusal on the changes stay on screen and are collected, and one
 * write for all of them is tried every 5 s, on what is stored by then. `refused` is told when that begins (true) and ends. Any other
 * error is taken for the same: what was changed stays on screen with the warning, for as long as it lasts.
 */
export function editSettings(show: (s: Settings) => void, refused: (waiting: boolean) => void = () => {}): SettingsEditor {
  type Change = (newest: Settings) => Partial<Settings>;
  /** tooLong: by now, with what was stored elsewhere since. */
  interface Waiting { n: number; change: Change; tooLong?: true }
  let now: Settings | undefined;
  let saving = 0;
  let last = 0;
  let waiting: Waiting[] = [];
  let retrying: Promise<void> | undefined;
  const take = (s: Settings) => { if (!saving) show((now = s)); };  // while saving, events tell of the steps before the last one
  const live = liveSettings(take);
  const apply = (s: Settings, change: Change) => normalize({ ...s, ...change(s) });
  /** Every direct write holds all changes before it: a refused one that is older must not be applied over it. */
  let writing: Promise<void> | undefined;
  let next: Promise<void> | undefined;
  const put = (): Promise<void> => {
    if (writing) return (next ??= writing.catch(() => {}).then(() => { next = undefined; return put(); }));
    return (writing = saveSettings(now!).finally(() => { writing = undefined; }));
  };
  const write = (w: Waiting) => put().then(
    () => { waiting = waiting.filter((x) => x.n > w.n); },
    () => { waiting.push(w); retrying ??= retry(); },
  );
  const retry = async () => {
    refused(true);
    for (;;) {
      await new Promise((r) => setTimeout(r, RETRY_MS));
      if (!waiting.length) break;  // a later write had them: writing now could only undo a change made elsewhere
      const changes = waiting;
      waiting = [];
      try {
        let s = await readSettings();
        let any = false;
        for (const w of changes) {
          const next = apply(s, w.change);
          if ((w.tooLong = tooLong(next) || undefined)) continue;
          s = next;
          any = true;
        }
        if (any) await saveSettings(s);
      } catch {
        waiting = changes.concat(waiting);
      }
      if (!waiting.length) break;
    }
    retrying = undefined;
    refused(false);
  };
  return {
    load: async () => {
      const s = await live.load();
      return (now ??= s);
    },
    async save(change) {
      if (!now) take(await live.load());  // never defaults over settings nobody could read
      const next = apply(now!, change);
      if (tooLong(next)) throw new TooLong();
      saving++;
      show((now = next));
      const w: Waiting = { n: ++last, change };
      try {
        if (retrying) waiting.push(w);
        else await write(w);
        await retrying;
        if (w.tooLong) throw new TooLong();
      } finally {
        if (!--saving) {
          live.forget();
          live.load().then(take, () => {});
        }
      }
    },
    flush() { if (next) void saveSettings(now!).catch(() => {}); },
  };
}

export const enabledEngines = (s: Settings): EngineId[] => s.engines.filter((e) => e.enabled).map((e) => e.id);

// Firefox: sending the key needs the optional "authenticationInfo" data permission (wxt.config.ts), which the user can
// also withdraw in about:addons. The type is missing in chrome-shaped typings; Chrome has no such permission.
const KEY_CONSENT = { data_collection: ['authenticationInfo'] } as { permissions?: never };

/**
 * False unless the browser says the consent was given. getAll(), not contains(): where the built-in consent is switched
 * off (extensions.dataCollectionPermissions.enabled) contains() ignores data_collection and answers true, and request()
 * grants without asking. Nobody was asked there, so DeepL stays off. Never throws: Google and Bing must not depend on it.
 */
export async function hasKeyConsent(): Promise<boolean> {
  if (import.meta.env.BROWSER !== 'firefox') return true;
  try {
    const p = (await browser.permissions.getAll()) as { data_collection?: string[] };
    return !!p.data_collection?.includes('authenticationInfo');
  } catch {
    return false;
  }
}

/** Call it directly in the click handler, before any await: Firefox refuses permissions.request() otherwise. */
export const requestKeyConsent = (): Promise<boolean> =>
  import.meta.env.BROWSER === 'firefox' ? browser.permissions.request(KEY_CONSENT).then(hasKeyConsent, () => false) : Promise.resolve(true);

/** Rejects when storage cannot be read: '' would mean that there is no key. */
export async function loadDeepLKey(): Promise<string> {
  const k = (await browser.storage.local.get(DEEPL_KEY))[DEEPL_KEY];
  return typeof k === 'string' ? k.trim() : '';
}

/** In memory only, but there when Chrome starts the worker again: until when DeepL is left alone, its quota being used up. */
const PAUSE_KEY = 'deeplPause';
export interface KeyPause extends Pause { tag: string }
/** Tells one key from another without being the key. */
export async function keyTag(key: string): Promise<string> {
  const h = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(key)));
  return [...h.subarray(0, 4)].map((b) => b.toString(16).padStart(2, '0')).join('');
}
export async function loadKeyPause(): Promise<KeyPause | undefined> {
  const p = (await browser.storage.session.get(PAUSE_KEY))[PAUSE_KEY] as KeyPause | undefined;
  return p && p.why === 'quota' && Number.isFinite(p.until) ? p : undefined;
}
export const saveKeyPause = (p?: KeyPause): Promise<void> => (p ? browser.storage.session.set({ [PAUSE_KEY]: p }) : browser.storage.session.remove(PAUSE_KEY));
