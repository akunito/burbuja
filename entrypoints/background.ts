/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { type Browser, browser } from 'wxt/browser';
import { type ChainResult, type Pause, Translator } from '../src/engines/chain';
import { bing } from '../src/engines/bing';
import { makeDeepL } from '../src/engines/deepl';
import { googleGtx, googlePa } from '../src/engines/google';
import type { Engine, EngineId } from '../src/engines/types';
import { defaultTarget } from '../src/langs';
import type { CommandMsg, CommandReply, LastMsg, NeedsConsent, ToBackground, TranslateReply, TtsReply } from '../src/messages';
import { CONSENT_KEY, CONSENT_VERSION, DEEPL_KEY, enabledEngines, hasKeyConsent, keyTag, liveSettings, loadDeepLKey, loadKeyPause, saveKeyPause } from '../src/settings';
import { fetchTts, toBase64 } from '../src/tts';

export default defineBackground(() => {
  const live = liveSettings();
  let deeplKey = '';
  let keyBlocked = false;
  let keyUnread = false;
  let tag: Promise<string> = Promise.resolve('');
  /** Done when the pause of this key, from before Chrome stopped the worker, is known. */
  let pauseRead: Promise<void> = Promise.resolve();
  let pauseChanges = 0;
  let pauseSaved: Promise<void> = Promise.resolve();
  const savePause = (p?: Pause) => {
    pauseChanges++;
    const of = tag;
    pauseSaved = pauseSaved.then(async () => saveKeyPause(p && { until: p.until, why: p.why, tag: await of })).catch(() => {});  // in order; not stored: it holds until the worker stops
  };
  const readPause = async () => {
    const mine = tag, n = pauseChanges;
    await pauseSaved;
    const p = await loadKeyPause().catch(() => undefined);
    const same = p?.tag === await mine;
    if (!p || mine !== tag || n !== pauseChanges) return;
    if (!same) return savePause();
    translator.restore('deepl', { until: p.until, why: p.why });
    translator.pauseOf('deepl');  // takes it out of the storage too when its hour is over
  };
  // No consent → no key → the chain skips DeepL. Chained: a slow read must not bring a withdrawn key back.
  let keyP: Promise<void> = Promise.resolve();
  const refreshKey = () => (keyP = keyP.then(async () => {
    const k = await loadDeepLKey().catch(() => undefined);
    keyUnread = k === undefined;
    keyBlocked = !!k && !(await hasKeyConsent());
    const key = keyBlocked ? '' : k ?? '';
    if (key === deeplKey) return;
    // no await in here: a request takes key and count of keys in one go (Translator)
    deeplKey = key;
    tag = keyTag(key);
    translator.resume('deepl');
    if (key) pauseRead = readPause();  // also for the first key after a start, which is no new one: the tag tells
  }));
  // Rejects while the settings cannot be read: then nothing is sent, because an engine the user switched off could get the
  // text. The bubble shows the failure with Retry, which reads them again.
  // A key that cannot be read is read again too, but costs DeepL only: most people have none.
  void refreshKey();
  const ready = async () => {
    await keyP;
    if (keyUnread) await refreshKey();
    const s = await live.load();
    if (deeplKey && s.engines.some((e) => e.enabled && e.id === 'deepl')) await pauseRead;
    return s;
  };
  live.load().catch(() => {});  // ahead of the first request
  browser.storage.onChanged.addListener((ch, area) => {
    if (area !== 'local' || !ch[DEEPL_KEY]) return;
    translator.resume('deepl');  // also for the same key, taken away and saved again
    savePause();
    void refreshKey();
  });
  if (import.meta.env.BROWSER === 'firefox') {
    browser.permissions.onAdded.addListener(() => void refreshKey());
    browser.permissions.onRemoved.addListener(() => void refreshKey());
  }

  // Firefox shows at install what is sent and to whom, Chrome does not. There nothing that a page asks for leaves the device
  // until the user agrees to the notice, on our own page: whatever is in the page around the bubble, that can cover, move or press.
  // Enforced here only: the content script just shows what it is told.
  let agreed: boolean | undefined;
  /** Rejects when storage cannot be read, like the settings: nothing is sent, and the next request reads again. */
  const hasAgreed = async (): Promise<boolean> => {
    if (agreed === undefined) {
      const stored = (await browser.storage.local.get(CONSENT_KEY))[CONSENT_KEY] === CONSENT_VERSION;
      agreed ??= stored;  // the user may have agreed meanwhile
    }
    return agreed;
  };
  if (import.meta.env.BROWSER !== 'firefox') {
    // Content scripts run in the page's process and can read storage.local by default: not the DeepL key.
    void browser.storage.local.setAccessLevel({ accessLevel: 'TRUSTED_CONTEXTS' });
    browser.storage.onChanged.addListener((ch, area) => { if (area === 'local' && ch[CONSENT_KEY]) agreed = ch[CONSENT_KEY].newValue === CONSENT_VERSION; });
    hasAgreed().catch(() => {});  // ahead of the first request
  }
  // By address, not by tab: the options page is a tab too, and its Test sends a fixed sentence, not the user's text.
  const isOurs = (sender: { url?: string }): boolean => !!sender.url?.startsWith(browser.runtime.getURL('/'));
  const mustAsk = async (sender: { url?: string }): Promise<boolean> => !isOurs(sender) && !(await hasAgreed());

  // Not tabs.query(): without the "tabs" permission Chrome 140 gives no addresses there, not even of our own pages; Brave 159 does (measured).
  const noticeAt = async (page: string) =>
    (await browser.runtime.getContexts({ contextTypes: ['TAB' as Browser.runtime.ContextType] })).find((c) => c.documentUrl?.startsWith(page));
  /** Our page with the notice, one for all bubbles. Its address says which frame to go back to: this worker may be stopped by then. */
  const openNotice = async (tab: { id?: number; windowId: number; incognito: boolean } | undefined, frame = 0): Promise<void> => {
    const page = `${browser.runtime.getURL('/options.html')}#consent`;
    const url = `${page}-${tab?.id}-${frame}`;
    const open = await noticeAt(page);
    if (open) await browser.tabs.update(open.tabId, { active: true, url });
    // Our pages do not open in incognito windows: the browser takes a normal one, or makes one, and refuses an opener from another window.
    const at = open ?? (await browser.tabs.create({ url, ...(tab && !tab.incognito ? { windowId: tab.windowId, openerTabId: tab.id } : {}) }).catch(() => browser.tabs.create({ url })));
    if (at.windowId !== tab?.windowId) await browser.windows.update(at.windowId!, { focused: true });
    // Found only once it has begun to load, 0.15 s after create() (measured): the second press of a double click waits for that here.
    // Not by the id of the new tab: the user may have gone on to another page in it.
    if ('id' in at) for (const end = Date.now() + 10_000; Date.now() < end && !(await noticeAt(page)); await new Promise((r) => setTimeout(r, 30))) await browser.tabs.get(at.id!);
  };
  let opening: Promise<void> = Promise.resolve();

  const engines = new Map<EngineId, Engine>([
    ['google', googlePa], ['google-gtx', googleGtx], ['bing', bing], ['deepl', makeDeepL(() => deeplKey, () => keyBlocked)],
  ]);
  const translator = new Translator(engines, () => enabledEngines(live.now!), undefined, (id, p) => {
    if (id === 'deepl' && p?.why !== 'rate_limited') savePause(p);  // that one is in memory only, up to an hour (Retry-After): a stopped worker forgets it, and the next 429 brings it back
  });
  // One in-flight translation per frame: a new request (swap, engine switch, new selection) aborts the previous one.
  const inflight = new Map<string, AbortController>();
  const voices = new Map<string, AbortController>();

  browser.runtime.onMessage.addListener((raw: unknown, sender, sendResponse: (r: unknown) => void) => {
    const msg = raw as ToBackground;
    let key = `${sender.tab?.id ?? -1}:${sender.frameId ?? 0}`;
    switch (msg.type) {
      case 'here':
      case 'left': {
        const tab = sender.tab?.id, frame = sender.frameId;
        if (tab != null && frame) browser.tabs.sendMessage(tab, { type: msg.type, frame } satisfies LastMsg, { frameId: 0 }).catch(() => {});
        return false;
      }
      case 'opened':
      case 'outside':
        if (sender.tab?.id != null) browser.tabs.sendMessage(sender.tab.id, msg).catch(() => {});
        return false;
      case 'translate': {
        // the Test buttons of the options page: each engine has its own
        if (isOurs(sender)) key += `:${msg.engine}`;
        inflight.get(key)?.abort();
        const ac = new AbortController();
        inflight.set(key, ac);
        ready().then(async (settings): Promise<ChainResult & NeedsConsent> => {
          if (import.meta.env.BROWSER !== 'firefox' && (await mustAsk(sender))) return { ok: false, aborted: false, attempts: [], needsConsent: true };
          const to = msg.to || settings.targetLang || defaultTarget(navigator.languages);
          return translator.run({ text: msg.text, from: msg.from || 'auto', to, engine: msg.engine, retry: msg.retry, secondLang: settings.secondLang, noCache: !!sender.tab?.incognito }, ac.signal);
        }).then((r) => {
          if (inflight.get(key) === ac) inflight.delete(key);
          sendResponse({ ...r, id: msg.id } satisfies TranslateReply);
        }, () => sendResponse({ ok: false, aborted: false, attempts: [], id: msg.id } satisfies TranslateReply));
        return true;
      }
      case 'cancel':
        voices.get(key)?.abort();
        voices.delete(key);
        if (msg.only) return false;
        inflight.get(key)?.abort();
        inflight.delete(key);
        return false;
      case 'tts': {
        voices.get(key)?.abort();
        const ac = new AbortController();
        voices.set(key, ac);
        // Google's voice only if Google is one of the user's engines; otherwise the content script speaks with the browser's.
        ready().then(async (settings): Promise<TtsReply> => {
          if (import.meta.env.BROWSER !== 'firefox' && (await mustAsk(sender))) return { ok: false, needsConsent: true };
          const chunks = settings.engines.some((e) => e.enabled && e.id.startsWith('google')) ? await fetchTts(msg.text, msg.lang, AbortSignal.any([ac.signal, AbortSignal.timeout(15_000)])) : null;
          if (!chunks) return { ok: false };
          return { ok: true, chunks: import.meta.env.BROWSER === 'firefox' ? chunks : chunks.map(toBase64) };
        }).catch((): TtsReply => ({ ok: false })).then((r) => {
          if (voices.get(key) === ac) voices.delete(key);
          sendResponse(r);
        });
        return true;
      }
      case 'consent':
        if (import.meta.env.BROWSER === 'firefox' || !isOurs(sender)) return false;
        agreed = true;
        // not stored (disk full): the user did agree, so it counts until this worker stops, and then the notice comes back
        browser.storage.local.set({ [CONSENT_KEY]: CONSENT_VERSION }).then(() => sendResponse(true), () => sendResponse(true));
        return true;
      case 'askConsent':
        if (import.meta.env.BROWSER === 'firefox') return false;
        hasAgreed().catch(() => false).then((yes) => {
          sendResponse(yes);
          if (!yes) opening = opening.then(() => openNotice(sender.tab, sender.frameId)).catch(() => {});  // one after another: a second press finds the page of the first
        });
        return true;
      case 'openOptions':
        browser.runtime.openOptionsPage();
        return false;
    }
    return false;
  });

  browser.commands?.onCommand.addListener(async (name) => {
    if (name !== 'translate-selection') return;
    const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
    if (tab?.id == null) return;
    const id = tab.id, msg: CommandMsg = { type: 'command', name };
    // No script of ours in the top frame: a page of another add-on, or one still loading. Then the frame with the focus knows by itself:
    // nothing is kept here, where Chrome stops the worker after 30 s.
    const next = await browser.tabs.sendMessage(id, msg, { frameId: 0 }).catch(() => ({ if: 'alone' })) as CommandReply | undefined;
    if (next) browser.tabs.sendMessage(id, { ...msg, if: next.if } satisfies CommandMsg, next.frame ? { frameId: next.frame } : {}).catch(() => {});
  });
});
