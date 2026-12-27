/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { render } from 'preact';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { browser } from 'wxt/browser';
import type { EngineId } from '../../src/engines/types';
import { fileAccess } from '../../src/fileAccess';
import { ENGINE_LABEL, errText, t, uiLocale } from '../../src/i18n';
import { LANGS, defaultTarget, langName } from '../../src/langs';
import type { AgreedMsg, ToBackground, TranslateReply } from '../../src/messages';
import { DEEPL_KEY, type Settings, TooLong, editSettings, hasKeyConsent, loadDeepLKey, mergeHosts, normalize, requestKeyConsent, siteOf } from '../../src/settings';
import './style.css';

let show: (s: Settings) => void = () => {};
let refused: (waiting: boolean) => void = () => {};
const editor = editSettings((s) => show(s), (waiting) => refused(waiting));

type Problem = 'optNotSaved' | 'optTooLong';
const problemOf = (e: unknown): Problem => (e instanceof TooLong ? 'optTooLong' : 'optNotSaved');
type TestState = { busy: true } | { busy: false; ok: boolean; text: string };

/**
 * A text field that saves when it is left, or `delay` ms after a change event: a number field has one per step of a held arrow
 * key. While it is edited, and when what was typed cannot be stored, it shows the typed text, not the stored value: any render
 * (a change from another tab, the "Saved" note going away) would put that back in the middle of typing.
 */
function useDraft(stored: string, save: (typed: string, base: string) => Promise<void>, delay = 0) {
  const [draft, setDraft] = useState<{ text: string; base: string; problem?: Problem }>();
  const later = useRef<{ timer: number; run: () => void }>();
  const flush = () => {
    const l = later.current;
    if (!l) return;
    clearTimeout(l.timer);
    later.current = undefined;
    l.run();
  };
  useEffect(() => { addEventListener('pagehide', flush); return () => removeEventListener('pagehide', flush); }, []);
  const base = draft ? draft.base : stored;
  return {
    problem: draft?.problem,
    field: {
      value: draft ? draft.text : stored,
      onInput: (e: { currentTarget: { value: string } }) => setDraft({ text: e.currentTarget.value, base, problem: draft?.problem }),
      // comes before blur, and only if the text is another one
      onChange: (e: { currentTarget: { value: string } }) => {
        const text = e.currentTarget.value;
        const run = () => {
          setDraft(undefined);
          save(text, base).catch((e) => setDraft((newer) => newer ?? { text, base, problem: problemOf(e) }));
        };
        if (!delay) return run();
        clearTimeout(later.current?.timer);
        later.current = { timer: window.setTimeout(flush, delay), run };
      },
      onBlur: () => { flush(); setDraft((d) => (d?.problem ? d : undefined)); },
    },
  };
}

const lines = (text: string): string[] => text.split('\n').map((x) => x.trim()).filter(Boolean);

const TOO_EARLY_MS = 500;

/**
 * Chrome build: the data notice, the only place where the user can agree to it: no page can cover, frame or press this one. The bubble
 * opens it with the tab and the frame to go back to in the address (openNotice in background.ts).
 */
function Consent({ done, files }: { done: () => void; files?: boolean }) {
  const el = useRef<HTMLElement>(null);
  const [failed, setFailed] = useState(false);
  // The second click of a double click in the bubble, wherever a page had moved that, lands here.
  const since = useRef(0);
  useLayoutEffect(() => {
    const shown = () => { since.current = performance.now(); el.current!.focus(); };
    shown();
    addEventListener('hashchange', shown);  // asked again, by another bubble
    document.addEventListener('visibilitychange', shown);
    return () => { removeEventListener('hashchange', shown); document.removeEventListener('visibilitychange', shown); };
  }, []);
  const answer = async (yes: boolean) => {
    const [, tab, frameId] = location.hash.split('-').map(Number);
    if (yes) {
      try {
        if (!(await browser.runtime.sendMessage({ type: 'consent' } satisfies ToBackground))) throw 0;
      } catch {
        return setFailed(true);
      }
      if (tab) browser.tabs.sendMessage(tab, { type: 'agreed' } satisfies AgreedMsg, { frameId }).catch(() => {});  // gone meanwhile
    }
    // Not left to the opener: a tab of an incognito window cannot be that.
    const back = !!tab && (await browser.tabs.update(tab, { active: true }).then((t) => browser.windows.update(t!.windowId, { focused: true })).then(() => true, () => false));
    const me = await browser.tabs.getCurrent();
    if (!me?.id) return;
    // The web page is gone and ours is alone in its window: closing it would close the user's window, or the browser.
    if (!back && (await browser.tabs.query({ windowId: me.windowId })).length < 2) return done();
    await browser.tabs.remove(me.id);  // window.close() does nothing once the tab has a history
  };
  return (
    <section id="consent" ref={el} tabIndex={-1} aria-labelledby="consent-title" aria-describedby="consent-text">
      <h2 id="consent-title">{t('uiConsentTitle')}</h2>
      <p id="consent-text">{t('uiConsent')}</p>
      <p><a href="https://github.com/akunito/burbuja/blob/main/docs/privacy-policy.md" target="_blank" rel="noopener noreferrer">{t('uiPrivacyPolicy')}</a></p>
      <p class="key">
        <button class="agree" onClick={(e) => { if (e.isTrusted && performance.now() - since.current >= TOO_EARLY_MS) void answer(true); }}>{t('uiAgree')}</button>
        <button onClick={() => void answer(false)}>{t('uiNotNow')}</button>
      </p>
      {failed && <p class="bad" role="alert">{t('optNotSaved')}</p>}
      {files === false && <p class="help" id="consent-files">{t('optFilesNotice')}</p>}
    </section>
  );
}

/** Whether pages from the disk are open to us; looked at again when the user comes back from the browser's settings. */
function useFileAccess(): boolean | undefined {
  const [on, setOn] = useState<boolean>();
  useEffect(() => {
    const look = () => void fileAccess().then(setOn);
    look();
    addEventListener('focus', look);
    document.addEventListener('visibilitychange', look);
    return () => { removeEventListener('focus', look); document.removeEventListener('visibilitychange', look); };
  }, []);
  return on;
}

/** The switch is the browser's: here is only where to find it. Firefox lets no extension open about:addons ("Illegal URL"), Chrome opens its page of this one. */
function Files({ on }: { on: boolean }) {
  const [copied, setCopied] = useState(false);
  const firefox = import.meta.env.BROWSER === 'firefox';
  const press = () => void (firefox
    ? navigator.clipboard.writeText('about:addons').then(() => setCopied(true))
    : browser.tabs.create({ url: `chrome://extensions/?id=${browser.runtime.id}` })).catch(() => {});
  return (
    <div class="row col" id="files">
      <div class="files"><span>{t('optFiles')}</span><b role="status" class={on ? 'ok' : undefined}>{t(on ? 'optOn' : 'optOff')}</b></div>
      <p class="help">{t(on ? 'optFilesOn' : firefox ? 'optFilesHelp' : 'optFilesHelpChrome')}</p>
      {!on && <div><button onClick={press}>{t(copied ? 'uiCopied' : firefox ? 'optFilesCopy' : 'optFilesOpen')}</button></div>}
    </div>
  );
}

function Options({ initial, initialKey, initialConsent }: { initial: Settings; initialKey: string; initialConsent: boolean }) {
  const [s, setS] = useState(initial);
  const [key, setKey] = useState(initialKey);
  const [savedKey, setSavedKey] = useState(initialKey);
  const [consent, setConsent] = useState(initialConsent);
  const [showKey, setShowKey] = useState(false);
  const [saved, setSaved] = useState(false);
  const [problem, setProblem] = useState<Problem>();
  /** Settings that the browser refuses to store for now. Apart from `problem`: a key or a list saved meanwhile says nothing about them. */
  const [waiting, setWaiting] = useState(false);
  const [tests, setTests] = useState<Partial<Record<EngineId, TestState>>>({});
  const [asking, setAsking] = useState(import.meta.env.BROWSER !== 'firefox' && location.hash.startsWith('#consent'));
  const savedTimer = useRef(0);
  const files = useFileAccess();
  const loc = uiLocale();
  const langs = useMemo(() => LANGS.map((code) => ({ code, name: langName(code, loc) })).sort((a, b) => a.name.localeCompare(b.name, loc)), [loc]);
  const browserLang = defaultTarget(navigator.languages);

  useEffect(() => {
    const theme = s.theme === 'system' ? (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark') : s.theme;
    document.documentElement.dataset.theme = theme;
  }, [s.theme]);

  const flash = () => {
    setProblem(undefined);
    setSaved(true);
    clearTimeout(savedTimer.current);
    savedTimer.current = window.setTimeout(() => setSaved(false), 1200);
  };
  /** change: from the settings it is given, never from `s`, which is as old as the last render. */
  const save = (change: (newest: Settings) => Partial<Settings>) => editor.save(change).then(flash, (e) => {
    setProblem(problemOf(e));
    throw e;
  });
  const update = (change: (newest: Settings) => Partial<Settings>) => { save(change).catch(() => {}); };
  const savedKeyRef = useRef(savedKey);
  savedKeyRef.current = savedKey;
  useLayoutEffect(() => {  // not passive: that one runs after the paint, and a change could come before it
    show = setS;
    refused = setWaiting;
    editor.load().then(setS, () => {});  // the newest known: a change may have come between the first load and this
    const takeKey = (v: string) => {
      setKey((k) => (k === savedKeyRef.current ? v : k));  // typed and not saved yet: stays
      setSavedKey(v);
      void hasKeyConsent().then(setConsent);
    };
    loadDeepLKey().then(takeKey, () => {});  // the same for the key, and its first read may have failed
    const onKey = (ch: Record<string, { newValue?: unknown }>, area: string) => {
      if (area === 'local' && ch[DEEPL_KEY]) takeKey(typeof ch[DEEPL_KEY].newValue === 'string' ? ch[DEEPL_KEY].newValue : '');
    };
    browser.storage.onChanged.addListener(onKey);
    return () => browser.storage.onChanged.removeListener(onKey);
  }, []);
  const saveKey = () => {
    const v = key.trim();
    void (v ? requestKeyConsent() : Promise.resolve(consent)).then(async (ok) => {
      setConsent(ok);
      if (v && !ok) return;
      await browser.storage.local.set({ [DEEPL_KEY]: v });
      setKey(v);
      setSavedKey(v);
      flash();
    }).catch(() => setProblem('optNotSaved'));
  };
  const move = (id: EngineId, d: -1 | 1) => update((x) => {
    const engines = x.engines.slice();
    const i = engines.findIndex((e) => e.id === id);
    const j = i + d;
    if (j >= 0 && j < engines.length) [engines[i], engines[j]] = [engines[j]!, engines[i]!];
    return { engines };
  });
  const max = useDraft(String(s.maxChars), (text) => save(() => ({ maxChars: Number(text) })), 400);
  const excluded = useDraft(s.excludedHosts.join('\n'), (text, base) => save((x) => ({ excludedHosts: mergeHosts(lines(base), lines(text), x.excludedHosts) })));
  // after the two fields, whose own pagehide listeners save what is typed there
  useEffect(() => { addEventListener('pagehide', editor.flush); return () => removeEventListener('pagehide', editor.flush); }, []);
  const noSites = s.excludedHosts.filter((h) => !siteOf(h));
  const alert = problem ?? excluded.problem ?? max.problem;
  const test = async (id: EngineId) => {
    setTests((x) => ({ ...x, [id]: { busy: true } }));
    const to = s.targetLang || browserLang;
    const r = (await browser.runtime.sendMessage({ type: 'translate', id: Date.now(), text: 'Good morning, how are you?', from: 'en', to: to === 'en' ? 'es' : to, engine: id })) as TranslateReply;
    const err = !r.ok ? r.attempts.find((a) => a.error)?.error : undefined;
    setTests((x) => ({ ...x, [id]: { busy: false, ok: r.ok, text: r.ok ? t('optTestOk', r.text) : err ? errText(err) : t('uiFailed') } }));
  };

  return (
    <main>
      <header><img src="/icon/128.png" alt="" /><h1>{t('optTitle')}</h1></header>
      {import.meta.env.BROWSER !== 'firefox' && asking && <Consent files={files} done={() => { history.replaceState(null, '', location.pathname); setAsking(false); }} />}

      <section>
        <h2>{t('optLanguages')}</h2>
        <div class="row">
          <label for="target">{t('optTarget')}</label>
          <select id="target" value={s.targetLang} onChange={(e) => { const targetLang = e.currentTarget.value; update(() => ({ targetLang })); }}>
            <option value="">{t('optBrowserLang', langName(browserLang, loc))}</option>
            {langs.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
          </select>
        </div>
        <div class="row">
          <label for="second">{t('optSecond')}</label>
          <select id="second" value={s.secondLang} onChange={(e) => { const secondLang = e.currentTarget.value; update(() => ({ secondLang })); }}>
            <option value="">{t('optOff')}</option>
            {langs.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
          </select>
        </div>
      </section>

      <section>
        <h2>{t('optEngines')}</h2>
        <p class="help" style={{ marginTop: 0 }}>{t('optEnginesHelp')}</p>
        <ul class="engines">
          {s.engines.map((e, i) => {
            const ts = tests[e.id];
            return (
              <li class="engine" key={e.id}>
                <input type="checkbox" id={`en-${e.id}`} checked={e.enabled} title={t('optEnabled')}
                  onChange={(ev) => { const enabled = ev.currentTarget.checked; update((x) => ({ engines: x.engines.map((y) => (y.id === e.id ? { ...y, enabled } : y)) })); }} />
                <label class="name" for={`en-${e.id}`}>{ENGINE_LABEL[e.id]}</label>
                <button class="icon-btn" aria-label={t('optUp')} title={t('optUp')} disabled={i === 0} onClick={() => move(e.id, -1)}>↑</button>
                <button class="icon-btn" aria-label={t('optDown')} title={t('optDown')} disabled={i === s.engines.length - 1} onClick={() => move(e.id, 1)}>↓</button>
                <button disabled={ts?.busy} onClick={() => void test(e.id)}>{t('optTest')}</button>
                {ts && !ts.busy && <div class={`result ${ts.ok ? 'ok' : 'bad'}`} role="status">{ts.text}</div>}
              </li>
            );
          })}
        </ul>
        <div class="row col">
          <label for="deepl">{t('optDeepLKey')}</label>
          <div class="key">
            <input id="deepl" type={showKey ? 'text' : 'password'} autocomplete="off" spellcheck={false} value={key}
              onInput={(e) => setKey(e.currentTarget.value)} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx:fx" />
            <button onClick={() => setShowKey(!showKey)}>{showKey ? t('optHide') : t('optShow')}</button>
            <button id="deepl-save" disabled={key.trim() === savedKey && (!savedKey || consent)} onClick={saveKey}>{t('optSave')}</button>
          </div>
          {key.trim() && !consent && <p class="help" id="deepl-consent">{t('optDeepLConsent')}</p>}
          <p class="help">{t('optDeepLHelp')}</p>
          <p class="help" id="deepl-privacy">{t('optDeepLPrivacy')}</p>
        </div>
      </section>

      <section>
        <h2>{t('optAppearance')}</h2>
        <div class="row">
          <span>{t('optTheme')}</span>
          <div class="radios" role="radiogroup" aria-label={t('optTheme')}>
            {(['dark', 'light', 'system'] as const).map((th) => (
              <label key={th}><input type="radio" name="theme" checked={s.theme === th} onChange={() => update(() => ({ theme: th }))} /> {t(th === 'dark' ? 'optDark' : th === 'light' ? 'optLight' : 'optSystem')}</label>
            ))}
          </div>
        </div>
      </section>

      <section>
        <h2>{t('optBehaviour')}</h2>
        <div class="row col">
          <span>{t('optTrigger')}</span>
          <div class="radios stack" role="radiogroup" aria-label={t('optTrigger')}>
            <label><input type="radio" name="trigger" checked={s.trigger === 'icon'} onChange={() => update(() => ({ trigger: 'icon' }))} /> {t('optTriggerIcon')}</label>
            <label><input type="radio" name="trigger" checked={s.trigger === 'shortcut'} onChange={() => update(() => ({ trigger: 'shortcut' }))} /> {t('optTriggerShortcut')}</label>
          </div>
          <p class="help">{t(import.meta.env.BROWSER === 'firefox' ? 'optShortcutHelp' : 'optShortcutHelpChrome')}</p>
        </div>
        <div class="row">
          <label for="max">{t('optMaxChars')}</label>
          <input id="max" type="number" min={1} max={50000} step={100} {...max.field} />
        </div>
        <div class="row">
          <label for="ign">{t('optIgnoreEditable')}</label>
          <input id="ign" type="checkbox" checked={s.ignoreEditable} onChange={(e) => { const ignoreEditable = e.currentTarget.checked; update(() => ({ ignoreEditable })); }} />
        </div>
        <div class="row">
          <label for="dict">{t('optShowDict')}</label>
          <input id="dict" type="checkbox" checked={s.showDict} onChange={(e) => { const showDict = e.currentTarget.checked; update(() => ({ showDict })); }} />
        </div>
        <div class="row col">
          <label for="excl">{t('optExcluded')}</label>
          <textarea id="excl" spellcheck={false} placeholder="example.com" aria-invalid={!!excluded.problem || noSites.length > 0} {...excluded.field} />
          {noSites.length > 0 && <p class="help bad" id="excl-bad" role="alert">{t('optNoSites', noSites.join(' · '))}</p>}
        </div>
        {files !== undefined && <Files on={files} />}
      </section>

      <p class="privacy">{t('optPrivacy')}</p>
      <div class="notes">
        {saved && <div class="toast" role="status">{t('optSaved')}</div>}
        {waiting && <div class="alert" role="alert">{t('optNotSavedYet')}</div>}
        {alert && <div class="alert" role="alert">{t(alert)}</div>}
      </div>
    </main>
  );
}

document.title = t('optTitle');
document.documentElement.lang = uiLocale();
// unreadable settings: the defaults on screen, but editor.save() writes nothing over what it has not read
void Promise.all([editor.load().catch(() => normalize(undefined)), loadDeepLKey().catch(() => ''), hasKeyConsent()]).then(([s, k, c]) => render(<Options initial={s} initialKey={k} initialConsent={c} />, document.getElementById('app')!));
