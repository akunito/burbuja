# Testing Burbuja in Chrome

For the reviewers of the Chrome Web Store. `scripts/gate` checks that the link at the end names the version of `package.json`.

```text
No account is needed.
1. Install, then open or reload a page with foreign text, for example https://pl.wikipedia.org/wiki/Krak%C3%B3w (tabs that were already open need a reload).
2. Select a sentence with the mouse. A small icon appears next to it for 4 seconds. Click it, or press Alt+Shift+Y. The first time, the bubble says that nothing was sent yet. Its button "Read and decide" opens our own page in a tab: at the top, what is sent and to whom, with "Agree and translate" and "Not now". Press "Agree and translate" (a click in the first half second is ignored): the tab closes and the bubble shows the translation. Nothing is sent before that. To see the notice again, remove and install the extension.
3. In the bubble: change a language, swap, the engine button (translates again with another engine), listen, copy, drag by the top bar. Esc closes it.
4. The gear opens the options: enable, order and test the engines. If one engine does not answer from your network, the next one does; the button in the bubble names it.
5. Optional, and only with a DeepL API key of your own: paste it in the options under "DeepL API key" and press Save, then press Test next to DeepL. Without a key DeepL is skipped and everything else works.
6. A text that is already in the language of your browser, for example English in an English browser, comes back as it is with a note that says so: choose another language on the right in the bubble.

Network requests are in the service worker only, after "Agree and translate" in step 2 and later when a translation or listen is asked for. Test in the options sends a fixed sentence, not the user's text, and works before that too. The AIza… key in src/engines/google.ts is Google's public web-client key, not a secret of ours. The code is minified, not obfuscated. Source of this version: https://github.com/akunito/burbuja/tree/v0.3.1
```
