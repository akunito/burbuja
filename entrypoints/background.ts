/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { browser } from 'wxt/browser';
import { type ChainResult, Translator } from '../src/engines/chain';
import { bing } from '../src/engines/bing';
import { makeDeepL } from '../src/engines/deepl';
import { googleGtx, googlePa } from '../src/engines/google';
import type { Engine, EngineId } from '../src/engines/types';
import { defaultTarget } from '../src/langs';
import type { CommandMsg, NeedsConsent, ToBackground, TranslateReply, TtsReply } from '../src/messages';
import { CONSENT_KEY, CONSENT_VERSION, DEEPL_KEY, enabledEngines, hasKeyConsent, liveSettings, loadDeepLKey } from '../src/settings';
import { fetchTts, toBase64 } from '../src/tts';

export default defineBackground(() => {
  const live = liveSettings();
  let deeplKey = '';
  let keyBlocked = false;
  let keyUnread = false;
  // No consent → no key → the chain skips DeepL. Chained: a slow read must not bring a withdrawn key back.
  let keyP: Promise<void> = Promise.resolve();
  const refreshKey = () => (keyP = keyP.then(async () => {
    const k = await loadDeepLKey().catch(() => undefined);
    keyUnread = k === undefined;
    keyBlocked = !!k && !(await hasKeyConsent());
    deeplKey = keyBlocked ? '' : k ?? '';
  }));
  // Rejects while the settings cannot be read: then nothing is sent, because an engine the user switched off could get the
  // text. The bubble shows the failure with Retry, which reads them again.
  // A key that cannot be read is read again too, but costs DeepL only: most people have none.
  void refreshKey();
  const ready = async () => {
    await keyP;
    if (keyUnread) await refreshKey();
    return live.load();
  };
  live.load().catch(() => {});  // ahead of the first request
  browser.storage.onChanged.addListener((ch, area) => { if (area === 'local' && ch[DEEPL_KEY]) void refreshKey(); });
  if (import.meta.env.BROWSER === 'firefox') {
    browser.permissions.onAdded.addListener(() => void refreshKey());
    browser.permissions.onRemoved.addListener(() => void refreshKey());
  }

  // Firefox shows at install what is sent and to whom, Chrome does not. There nothing that a page asks for leaves the device
  // until the user agrees to the notice in the bubble. Enforced here only: the content script just shows what it is told.
  let agreed: boolean | undefined;
  /** Rejects when storage cannot be read, like the settings: nothing is sent, and the next request reads again. */
  const hasAgreed = async (): Promise<boolean> => {
    if (agreed === undefined) {
      const stored = (await browser.storage.local.get(CONSENT_KEY))[CONSENT_KEY] === CONSENT_VERSION;
      agreed ??= stored;  // the button may have been pressed meanwhile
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
  const mustAsk = async (sender: { url?: string }): Promise<boolean> => !sender.url?.startsWith(browser.runtime.getURL('/')) && !(await hasAgreed());

  const engines = new Map<EngineId, Engine>([
    ['google', googlePa], ['google-gtx', googleGtx], ['bing', bing], ['deepl', makeDeepL(() => deeplKey, () => keyBlocked)],
  ]);
  const translator = new Translator(engines, () => enabledEngines(live.now!));
  // One in-flight translation per frame: a new request (swap, engine switch, new selection) aborts the previous one.
  const inflight = new Map<string, AbortController>();

  browser.runtime.onMessage.addListener((raw: unknown, sender, sendResponse: (r: unknown) => void) => {
    const msg = raw as ToBackground;
    const key = `${sender.tab?.id ?? -1}:${sender.frameId ?? 0}`;
    switch (msg.type) {
      case 'translate': {
        inflight.get(key)?.abort();
        const ac = new AbortController();
        inflight.set(key, ac);
        ready().then(async (settings): Promise<ChainResult & NeedsConsent> => {
          if (import.meta.env.BROWSER !== 'firefox' && (await mustAsk(sender))) return { ok: false, aborted: false, attempts: [], needsConsent: true };
          const to = msg.to || settings.targetLang || defaultTarget(navigator.languages);
          return translator.run({ text: msg.text, from: msg.from || 'auto', to, engine: msg.engine, secondLang: settings.secondLang, noCache: !!sender.tab?.incognito }, ac.signal);
        }).then((r) => {
          if (inflight.get(key) === ac) inflight.delete(key);
          sendResponse({ ...r, id: msg.id } satisfies TranslateReply);
        }, () => sendResponse({ ok: false, aborted: false, attempts: [], id: msg.id } satisfies TranslateReply));
        return true;
      }
      case 'cancel':
        inflight.get(key)?.abort();
        inflight.delete(key);
        return false;
      case 'tts': {
        // Google's voice only if Google is one of the user's engines; otherwise the content script speaks with the browser's.
        ready().then(async (settings): Promise<TtsReply> => {
          if (import.meta.env.BROWSER !== 'firefox' && (await mustAsk(sender))) return { ok: false, needsConsent: true };
          const chunks = settings.engines.some((e) => e.enabled && e.id.startsWith('google')) ? await fetchTts(msg.text, msg.lang, AbortSignal.timeout(15_000)) : null;
          if (!chunks) return { ok: false };
          return { ok: true, chunks: import.meta.env.BROWSER === 'firefox' ? chunks : chunks.map(toBase64) };
        }).then(sendResponse, () => sendResponse({ ok: false } satisfies TtsReply));
        return true;
      }
      case 'consent':
        if (import.meta.env.BROWSER === 'firefox') return false;
        agreed = true;
        // not stored (disk full): the user did agree, so it counts until this worker stops, and then the notice comes back
        browser.storage.local.set({ [CONSENT_KEY]: CONSENT_VERSION }).then(() => sendResponse(true), () => sendResponse(true));
        return true;
      case 'askConsent':
        if (import.meta.env.BROWSER === 'firefox') return false;
        hasAgreed().catch(() => false).then((yes) => {
          sendResponse(yes);
          if (!yes) void browser.tabs.create({ url: browser.runtime.getURL('/options.html#consent' as '/options.html'), openerTabId: sender.tab?.id });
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
    if (tab?.id != null) browser.tabs.sendMessage(tab.id, { type: 'command', name } satisfies CommandMsg).catch(() => {});
  });
});
