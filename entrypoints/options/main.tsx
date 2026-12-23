/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import { render } from 'preact';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { browser } from 'wxt/browser';
import type { EngineId } from '../../src/engines/types';
import { ENGINE_LABEL, errText, t, uiLocale } from '../../src/i18n';
import { LANGS, defaultTarget, langName } from '../../src/langs';
import type { TranslateReply } from '../../src/messages';
import { DEEPL_KEY, type Settings, editSettings, hasKeyConsent, loadDeepLKey, mergeHosts, normalize, requestKeyConsent } from '../../src/settings';
import './style.css';

let show: (s: Settings) => void = () => {};
const editor = editSettings((s) => show(s));

type TestState = { busy: true } | { busy: false; ok: boolean; text: string };

/**
 * A text field that saves when it is left. While it is edited it shows the typed text, not the stored value: any render
 * (a change from another tab, the "Saved" note going away) would put that back in the middle of typing.
 */
function useDraft(stored: string, save: (typed: string, base: string) => void) {
  const [draft, setDraft] = useState<{ text: string; base: string }>();
  return {
    value: draft ? draft.text : stored,
    onInput: (e: { currentTarget: { value: string } }) => setDraft({ text: e.currentTarget.value, base: draft ? draft.base : stored }),
    // comes before blur, and only if the text is another one
    onChange: (e: { currentTarget: { value: string } }) => { setDraft(undefined); save(e.currentTarget.value, draft ? draft.base : stored); },
    onBlur: () => setDraft(undefined),
  };
}

const lines = (text: string): string[] => text.split('\n').map((x) => x.trim()).filter(Boolean);

function Options({ initial, initialKey, initialConsent }: { initial: Settings; initialKey: string; initialConsent: boolean }) {
  const [s, setS] = useState(initial);
  const [key, setKey] = useState(initialKey);
  const [savedKey, setSavedKey] = useState(initialKey);
  const [consent, setConsent] = useState(initialConsent);
  const [showKey, setShowKey] = useState(false);
  const [saved, setSaved] = useState(false);
  const [tests, setTests] = useState<Partial<Record<EngineId, TestState>>>({});
  const savedTimer = useRef(0);
  const loc = uiLocale();
  const langs = useMemo(() => LANGS.map((code) => ({ code, name: langName(code, loc) })).sort((a, b) => a.name.localeCompare(b.name, loc)), [loc]);
  const browserLang = defaultTarget(navigator.languages);

  useEffect(() => {
    const theme = s.theme === 'system' ? (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark') : s.theme;
    document.documentElement.dataset.theme = theme;
  }, [s.theme]);

  const flash = () => {
    setSaved(true);
    clearTimeout(savedTimer.current);
    savedTimer.current = window.setTimeout(() => setSaved(false), 1200);
  };
  /** change: from the settings it is given, never from `s`, which is as old as the last render. */
  const update = (change: (newest: Settings) => Partial<Settings>) => { editor.save(change).then(flash, () => {}); };
  const savedKeyRef = useRef(savedKey);
  savedKeyRef.current = savedKey;
  useLayoutEffect(() => {  // not passive: that one runs after the paint, and a change could come before it
    show = setS;
    editor.load().then(setS, () => {});  // the newest known: a change may have come between the first load and this
    const onKey = (ch: Record<string, { newValue?: unknown }>, area: string) => {
      if (area !== 'local' || !ch[DEEPL_KEY]) return;
      const v = typeof ch[DEEPL_KEY].newValue === 'string' ? ch[DEEPL_KEY].newValue : '';
      setKey((k) => (k === savedKeyRef.current ? v : k));  // typed and not saved yet: stays
      setSavedKey(v);
      void hasKeyConsent().then(setConsent);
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
    });
  };
  const move = (id: EngineId, d: -1 | 1) => update((x) => {
    const engines = x.engines.slice();
    const i = engines.findIndex((e) => e.id === id);
    const j = i + d;
    if (j >= 0 && j < engines.length) [engines[i], engines[j]] = [engines[j]!, engines[i]!];
    return { engines };
  });
  const max = useDraft(String(s.maxChars), (text) => update(() => ({ maxChars: Number(text) })));
  const excluded = useDraft(s.excludedHosts.join('\n'), (text, base) => update((x) => ({ excludedHosts: mergeHosts(lines(base), lines(text), x.excludedHosts) })));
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
          <input id="max" type="number" min={1} max={50000} step={100} {...max} />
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
          <textarea id="excl" spellcheck={false} placeholder="example.com" {...excluded} />
        </div>
      </section>

      <p class="privacy">{t('optPrivacy')}</p>
      {saved && <div class="toast" role="status">{t('optSaved')}</div>}
    </main>
  );
}

document.title = t('optTitle');
document.documentElement.lang = uiLocale();
// unreadable settings: the defaults on screen, but editor.save() writes nothing over what it has not read
void Promise.all([editor.load().catch(() => normalize(undefined)), loadDeepLKey(), hasKeyConsent()]).then(([s, k, c]) => render(<Options initial={s} initialKey={k} initialConsent={c} />, document.getElementById('app')!));
