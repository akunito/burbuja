# Chrome Web Store listing

Everything the Chrome Web Store needs for Burbuja, which Brave and the other Chromium browsers install from too. 0.3.0 is the first version there, public since 2026-12-25. The Firefox side is in [`amo-listing.md`](amo-listing.md); both stores link to the same [`privacy-policy.md`](privacy-policy.md). Facts about the store were read in Google's documentation on 2026-12-23 and carry their link; what could not be confirmed there is marked *(not confirmed)*.

## Before the first submission

The listing must be true for the package that is uploaded. `scripts/gate` checks the summary, the permissions, the shortcut, the minimum version and that the notice is in the build, on our own page only; `scripts/release-chrome --dry-run` checks them again, and more, in the zip itself.

- [x] **Notice before the first translation.** Firefox shows at install that the selected text is shared; Chrome does not, so Burbuja does, on a page of its own. See [Consent](#consent).
- [x] **`minimum_chrome_version`** is 140. That is the first Chrome with `storage.local.setAccessLevel`, which hides the DeepL key from content scripts; in 124 and 139 the service worker does not start and nothing is translated (measured on 2026-12-23 in Chrome 124.0.6367.118, 139.0.7258.127 and 140.0.7339.207).
- [x] **Summary.** It comes from `extDescription` in the package, not from the dashboard; the texts are below.
- [x] **Images.** In [`chrome-store/`](chrome-store/), made by `scripts/store-images`; see [Images](#images).
- [x] **Package.** `scripts/release-chrome --dry-run` makes the zip, checks it and loads it in Brave without a warning or an error (measured on Brave 159, Linux).
- [ ] **Final zip.** Run it again on the tagged commit with a clean tree, after `scripts/gate --full`: it warns when the tree is not clean, and that zip must not be uploaded.
- [ ] **Public `main`** has this version of the privacy policy.

The Chrome build uses Alt+Shift+Y, not Alt+Shift+T: that one is [Chrome's own shortcut to the toolbar](https://support.google.com/chrome/answer/157179), and an extension that suggests it is installed with no shortcut at all (measured on Brave 159, Linux). The package must say Alt+Shift+Y, or the texts below are wrong.

## By hand, by the owner

Only the owner can do these: they need the account, money or a legal statement.

1. **Choose the Google account.** Its email [cannot be changed later](https://developer.chrome.com/docs/webstore/register) and receives every warning and rejection. Google suggests an account used only for this.
2. **Turn on 2-Step Verification** in that account: [required to publish and to update](https://developer.chrome.com/docs/webstore/program-policies/two-step-verification).
3. **Register** in the [developer dashboard](https://chrome.google.com/webstore/devconsole): accept the agreement and pay the [one-time fee](https://developer.chrome.com/docs/webstore/register) ([5 US dollars in 2020](https://blog.chromium.org/2020/03/new-developer-dashboard-and.html); the current page names no amount).
4. **Account page**: publisher name (public) and contact email (public), then open the [verification link](https://developer.chrome.com/docs/webstore/set-up-account) sent to that email. A postal address is needed only for items that sell something; Burbuja does not.
5. **Trader or non-trader** ([EU rule](https://developer.chrome.com/docs/webstore/program-policies/trader-disclosure)): the owner declares it and answers for it. A trader's identity is checked and shown in the store; the page of a non-trader says that EU consumer rights do not apply to the contract.
6. **Add new item** and upload the zip. The API [cannot create an item](https://developer.chrome.com/docs/webstore/using-api), so the first upload is always by hand.
7. **Store listing**, **Privacy**, **Distribution** and **Test instructions**: paste what is below.
8. **Submit for review** with automatic publishing [unticked](https://developer.chrome.com/docs/webstore/publish). After the approval there are 30 days to press *Publish*; later it becomes a draft again and needs another review.
9. **After publishing**: install from the store page in Chrome and in Brave, and add the link to the README.

## Scriptable

- **The package**: `scripts/release-chrome --dry-run` writes `.output/burbuja-<version>-chrome.zip` and prints its size and sha256. It builds twice and compares the two file by file, then unzips the package and checks: Manifest V3 ([required for new items](https://developer.chrome.com/docs/webstore/best-practices)), the version, the minimum Chrome version, the permissions and hosts, the shortcut, the lengths of name and summary in each language, the summary against this page, the hosts against both languages of the privacy policy, that every file the manifest names is there and that nothing else is (sources, maps, tests), no `key`, `update_url` or `browser_specific_settings`, and that it is not a `WXT_E2E` build. Last, it loads the zip's files in the host's headless Brave: no manifest warning or error, the shortcut assigned, and one translation from the shortcut through the notice on our page.
- **The checks themselves**: `scripts/release-chrome --self-test` does the same and also breaks a copy of the package once per check, printing the message each one gives.
- **No upload mode**: without an option the script says that the first upload is by hand and fails.
- **The images**: `scripts/store-images`.
- **Later versions**: the [Chrome Web Store API](https://developer.chrome.com/docs/webstore/using-api) uploads a package, submits it, reads the review status and cancels a submission. It needs a Google Cloud project with the API enabled and either an OAuth client or a [service account](https://developer.chrome.com/docs/webstore/service-accounts) added in the dashboard (one per publisher).
- **Not through the API**: creating the item. The guide has no call for the listing texts, the images, the privacy answers or the visibility either; after changing the visibility in the dashboard, that version has to be published by hand once.

## Fields

| Field | Value | Limit |
|---|---|---|
| Name | Burbuja, from `extName` in the package | [75 characters](https://developer.chrome.com/docs/extensions/reference/manifest/name) |
| Summary | from `extDescription` in the package, below | [132 characters](https://developer.chrome.com/docs/extensions/reference/manifest/description), plain text |
| Description | below, once per language | plain text; 16,000 characters (the counter in the dashboard, 2026-12-23). The longest below has 2,794 |
| Category | Tools (the one Simple Translate uses) | one |
| Languages | English and Spanish; Polish is in the package too, so the dashboard will offer it: its [summary](#polski) comes from the package, for the description use the English text if it insists | [the `_locales` of the package](https://developer.chrome.com/docs/webstore/cws-dashboard-listing) |
| Homepage | https://github.com/akunito/burbuja | |
| Support URL | https://github.com/akunito/burbuja/issues | |
| Official URL | none (needs a site verified in Search Console) | |
| Mature content | no | |
| Privacy policy | https://github.com/akunito/burbuja/blob/main/docs/privacy-policy.md | must be the public `main` version before submitting |
| Visibility | Public | [the same review](https://developer.chrome.com/docs/webstore/cws-dashboard-distribution) for public, unlisted and private |
| Regions | all | |
| Payments | free, nothing to buy | |

The name and the summary are locked after the upload: a change means a new version.

## English

### Summary (`extDescription`)

```text
Select text and read its translation in a bubble. The text goes to Google, Bing or DeepL, only when you ask. No account.
```

### Description

```text
Burbuja translates the text you select, where you are reading it. A small bubble opens next to the text. It closes with Esc or with a click outside of it, but not with one in a frame of the page where extensions cannot run.

WHAT IS SENT, AND TO WHOM
When you ask for a translation, the text you selected and the two languages are sent to a translation engine: Google Translate™, Microsoft Bing or DeepL. If one fails, the text goes to the next one. When you press listen, the translation is sent to Google's text-to-speech. If that does not work, or you switch off its two translation engines, your browser's own voices read it (some of them can be online ones). Nothing is sent before you ask, and the first time a page of Burbuja explains this and waits until you agree. The address of the page is never sent. The developer receives nothing: there is no server, no account and no telemetry.

HOW TO USE
- Select text on a web page and click the small icon that appears. Reload the tabs that were already open when you installed Burbuja.
- Or press Alt+Shift+Y. You can change the shortcut in chrome://extensions/shortcuts
- The source language is detected; change it, or the target language, in the bubble.
- Swap translates the result back. Select a single word to also see its dictionary meanings.
- Listen to the translation or copy it with one click.
- Drag the bubble by its top bar or its footer if it covers something.

ENGINES
The engines are tried in order until one answers. The bubble shows which one it was, and you can translate the text again with another. In the options you can enable, reorder and test them. DeepL is optional and needs your own API key, which is kept on your device and sent only to DeepL. The other engines are free, unofficial endpoints, so one of them can stop working without notice.

OPTIONS
Target language (your browser's by default) and a second language for text that is already in it; dark, light or system theme; icon or keyboard shortcut only; excluded sites; maximum selection length; dictionary on or off. The interface is in English, Spanish and Polish.

WHY IT ASKS FOR ACCESS TO ALL SITES
You can select text on any site, so Burbuja has to be there to show its icon. It takes only the text you select. Of the rest of the page it looks only at the layout, to place the bubble. Browser pages and the Chrome Web Store do not allow extensions.

Privacy policy: https://github.com/akunito/burbuja/blob/main/docs/privacy-policy.md
Open source (MPL-2.0): https://github.com/akunito/burbuja

Burbuja is not affiliated with the companies behind these engines. Google Translate is a trademark of Google LLC. Use of this trademark is subject to Google Permissions.
```

## Español

### Resumen (`extDescription`)

```text
Selecciona texto y lee su traducción en una burbuja. El texto va a Google, Bing o DeepL, solo cuando lo pides. Sin cuenta.
```

### Descripción

```text
Burbuja traduce el texto que seleccionas, donde lo estás leyendo. Se abre una pequeña burbuja junto al texto. Se cierra con Esc o con un clic fuera de ella, pero no con uno en un marco de la página donde las extensiones no pueden funcionar.

QUÉ SE ENVÍA Y A QUIÉN
Cuando pides una traducción, el texto seleccionado y los dos idiomas se envían a un motor de traducción: Google Translate™, Microsoft Bing o DeepL. Si uno falla, el texto va al siguiente. Cuando pulsas escuchar, la traducción se envía a la voz de Google. Si no funciona, o desactivas sus dos motores de traducción, la leen las voces de tu navegador (algunas pueden ser en línea). No se envía nada antes de que lo pidas, y la primera vez una página de Burbuja lo explica y espera a que aceptes. Nunca se envía la dirección de la página. El desarrollador no recibe nada: no hay servidor, ni cuenta, ni telemetría.

CÓMO SE USA
- Selecciona texto en una página web y pulsa el pequeño icono que aparece. Recarga las pestañas que ya estaban abiertas al instalar Burbuja.
- O pulsa Alt+Mayús+Y. Puedes cambiar el atajo en chrome://extensions/shortcuts
- El idioma de origen se detecta solo; puedes cambiarlo, o el de destino, en la burbuja.
- Intercambiar traduce el resultado de vuelta. Selecciona una sola palabra para ver también sus acepciones de diccionario.
- Escucha la traducción o cópiala con un clic.
- Arrastra la burbuja por la barra de arriba o por el pie si tapa algo.

MOTORES
Los motores se prueban en orden hasta que uno responde. La burbuja muestra cuál ha sido, y puedes repetir la traducción con otro. En las opciones puedes activarlos, ordenarlos y probarlos. DeepL es opcional y necesita tu propia clave de API, que se guarda en tu dispositivo y se envía solo a DeepL. Los demás motores son servicios gratuitos y no oficiales, así que alguno puede dejar de funcionar sin aviso.

OPCIONES
Idioma de destino (por defecto el del navegador) y un segundo idioma para el texto que ya está en él; tema oscuro, claro o del sistema; icono o solo atajo de teclado; sitios excluidos; longitud máxima de la selección; diccionario sí o no. La interfaz está en inglés, español y polaco.

POR QUÉ PIDE ACCESO A TODOS LOS SITIOS
Puedes seleccionar texto en cualquier sitio, así que Burbuja tiene que estar ahí para mostrar su icono. Toma solo el texto que seleccionas. Del resto de la página solo mira la disposición, para colocar la burbuja. Las páginas del navegador y Chrome Web Store no permiten extensiones.

Política de privacidad: https://github.com/akunito/burbuja/blob/main/docs/privacy-policy.md#español
Código abierto (MPL-2.0): https://github.com/akunito/burbuja

Burbuja no está afiliada a las empresas de estos motores. Google Translate es una marca de Google LLC. El uso de esta marca está sujeto a los permisos de Google.
```

## Polski

### Podsumowanie (`extDescription`)

```text
Zaznacz tekst i przeczytaj tłumaczenie w dymku. Tekst trafia do Google, Bing lub DeepL, tylko gdy o to poprosisz. Bez konta.
```

## Images

All in [`chrome-store/`](chrome-store/), but the icon, and made by `scripts/store-images`: the Chrome build in headless Brave on the made-up articles of `tests/e2e_chrome/store`. Run it again after a change in the bubble or the options, and look at every picture; the same tree and the same Brave give the same files.

| Image | Exact size | File |
|---|---|---|
| Store icon | [128×128 PNG: artwork 96×96 and 16 transparent pixels on each side](https://developer.chrome.com/docs/webstore/images), to work on light and dark | `assets-src/store-icon-128.png`, from `assets-src/icon.svg` |
| Screenshots | [1280×800 (or 640×400), 1 to 5, square corners, no padding](https://developer.chrome.com/docs/webstore/images) | `en-1-….png` to `en-5-….png`, and `es-…` for Spanish; 24-bit PNG without alpha |
| Small promo tile | 440×280, PNG or JPEG, optional; items without it are listed after those that have it | `promo-small-440x280.png`: icon and bubble, no brand of others |
| Marquee | 1400×560, optional | not needed |

The [same page](https://developer.chrome.com/docs/webstore/images) asks for that icon in the package too: the Chrome build has this very file as `icon/128-store.png` (`wxt.config.ts`). The smaller sizes, and all icons of the Firefox package, fill the whole square.

[Screenshots can differ per language, the promo tile cannot](https://developer.chrome.com/docs/webstore/cws-dashboard-listing): choose the language at the top of the page and drop them in *Localized screenshots*. For Polish use the English ones. The promo tile is [reviewed on its own](https://developer.chrome.com/docs/webstore/images), within a week.

Upload them in this order. They are reduced to 640×400 in the store, where the bubble's text is still at its normal size.

1. `1-bubble`: the bubble over a selected sentence, dark theme — *Select text and read the translation in a bubble.* / *Selecciona texto y lee la traducción en una burbuja.*
2. `2-dictionary`: a single word with its dictionary meanings — *A single word also shows its dictionary meanings.* / *Una sola palabra muestra también sus acepciones de diccionario.*
3. `3-engines`: the engine menu open — *See which engine answered and switch to another one.* / *Mira qué motor ha respondido y cambia a otro.*
4. `4-light`: the light theme — *Dark, light or system theme.* / *Tema oscuro, claro o del sistema.*
5. `5-options`: the options page, languages and engines — *Languages and engines: enable, order and test them.* / *Idiomas y motores: actívalos, ordénalos y pruébalos.*

The dashboard documentation shows no caption field: the sentences are for the picture itself, if any text is wanted there. The pictures have none.

The translations in them are recorded replies of the engines, never written by hand. None of the recordings goes into English, so the English set shows an English interface that translates into Spanish. Pictures that translate into English need new recordings first: a case with those texts and `E2E_ENGINES=record ./scripts/e2e`.

## Privacy tab

### Single purpose

```text
Burbuja translates the text the user selects on a web page and shows the translation in a small bubble next to it. Listening to the translation, copying it, the dictionary meanings of a single word and the choice of translation engine are all parts of that one function.
```

### Justification: `storage`

```text
Keeps the user's settings (languages, engine order, theme, behaviour, excluded sites) in storage.sync, and in storage.local, only on the device, the optional DeepL API key and the fact that the user agreed to the data notice. No selected text, translation or browsing history is written to storage.
```

### Justification: host permissions

```text
Content script on all sites and frames: the user can select text on any site, also inside embedded and about:blank frames, and the icon must appear next to the selection before the user has clicked anything of ours, so activeTab is not enough. The script reads the current selection, the site's name (to skip the sites the user excluded) and the layout around the selection (scrollbars, an open dialog), shows the icon and draws the bubble. It makes no network requests.

Hosts, used only by the service worker after the user asks for a translation, presses listen or presses Test in the options:
translate-pa.googleapis.com, translate.googleapis.com: Google Translate and its fallback.
translate.google.com: text-to-speech when the user presses listen.
edge.microsoft.com: Bing, when Google fails or the user chooses it.
api-free.deepl.com, api.deepl.com: DeepL, only with the user's own API key (free and paid plans have different hosts).
```

### Remote code

The Privacy tab did not ask this for our package (2026-12-23). If it does: no, I am not using remote code. If a reason is asked for:

```text
All code is in the package. The replies of the translation services are parsed as JSON or decoded as MP3 audio, never executed.
```

### Data usage

What leaves the device counts as collected, even though the developer receives nothing. The form must match the code and the privacy policy; [a wrong declaration is a violation of its own](https://developer.chrome.com/docs/webstore/troubleshooting).

| Category | Answer | Why |
|---|---|---|
| Website content | **yes** | the selected text goes to the translation engines |
| Authentication information | **yes** | the optional DeepL API key is stored and sent to DeepL |
| Personally identifiable information, health, financial, personal communications, location | no | never looked for; they could only be inside a text that the user selects, which is website content |
| Web history | no | no address or title is stored or sent; the site's name is compared with the excluded list on the device |
| User activity | no | clicks and keys are only used, on the page, to notice a selection, to move and close the bubble and to know which frame the keyboard shortcut is meant for |

### If the DeepL key at rest is questioned

[User data FAQ](https://developer.chrome.com/docs/webstore/program-policies/user-data-faq) 9 asks for user data to be "stored at rest using a strong encryption method" (read 2026-12-23). The DeepL key is in plain storage.local, and the privacy policy says so. The dashboard has no question about it; this is the answer if a reviewer asks:

```text
The only secret that Burbuja stores is the user's own DeepL API key, which is optional. It is in chrome.storage.local, inside the user's browser profile on that device. chrome.storage.local.setAccessLevel hides it from content scripts, so no web page and no code that runs in one can read it. It is never synced, never sent to the developer, and sent only to DeepL, over HTTPS. It is deleted when the user empties the field and saves, or removes the extension. It is not encrypted a second time by the extension: there is no server and no password of the user, so the key to decrypt it would have to be in the same profile and would protect nothing. The privacy policy says that it is not encrypted on disk.
```

If that is not accepted: keep the key in storage.session, in memory only, and ask for it again each time the browser starts.

### Certifications

Tick the three certifications: the data is not sold, and goes to third parties only for the approved use (to provide the single purpose), not used for anything unrelated to the single purpose, not used for creditworthiness or lending. All three are true.

## Test instructions

The field in the dashboard (*Access* → *Test instructions*) takes 500 characters (seen 2026-12-23), so paste the short text; it links here for the rest.

```
No account needed.
1. Open or reload a page with foreign text (tabs open before the install need a reload).
2. Select a sentence. Click the small icon (shown 4 s) or press Alt+Shift+Y.
3. First time only: press "Read and decide", then "Agree and translate" in the tab that opens. Nothing is sent before that.
4. The gear opens the options. DeepL is optional and needs your own key.
All steps: https://github.com/akunito/burbuja/blob/main/docs/chrome-listing.md#test-instructions
```

All steps, for 0.3.0. `scripts/gate` checks that the link at the end names the version of `package.json`.

```text
No account is needed.
1. Install, then open or reload a page with foreign text, for example https://pl.wikipedia.org/wiki/Krak%C3%B3w (tabs that were already open need a reload).
2. Select a sentence with the mouse. A small icon appears next to it for 4 seconds. Click it, or press Alt+Shift+Y. The first time, the bubble says that nothing was sent yet. Its button "Read and decide" opens our own page in a tab: at the top, what is sent and to whom, with "Agree and translate" and "Not now". Press "Agree and translate" (a click in the first half second is ignored): the tab closes and the bubble shows the translation. Nothing is sent before that. To see the notice again, remove and install the extension.
3. In the bubble: change a language, swap, the engine button (translates again with another engine), listen, copy, drag by the top bar. Esc closes it.
4. The gear opens the options: enable, order and test the engines. If one engine does not answer from your network, the next one does; the button in the bubble names it.
5. Optional, and only with a DeepL API key of your own: paste it in the options under "DeepL API key" and press Save, then press Test next to DeepL. Without a key DeepL is skipped and everything else works.
6. A text that is already in the language of your browser, for example English in an English browser, comes back as it is with a note that says so: choose another language on the right in the bubble.

Network requests are in the service worker only, after "Agree and translate" in step 2 and later when a translation or listen is asked for. Test in the options sends a fixed sentence, not the user's text, and works before that too. The AIza… key in src/engines/google.ts is Google's public web-client key, not a secret of ours. The code is minified, not obfuscated. Source of this version: https://github.com/akunito/burbuja/tree/v0.3.0
```

## Consent

Google's own pages do not agree on where the data notice must be. The [violation guide](https://developer.chrome.com/docs/webstore/troubleshooting) (Purple Nickel) says that a prominent notice in the store listing is enough. The [user data FAQ](https://developer.chrome.com/docs/webstore/program-policies/user-data-faq), question 10, says that it is not: notice and agreement must be inside the extension. The [policy](https://developer.chrome.com/docs/webstore/program-policies/disclosure-requirements) says that a product must disclose prominently and obtain informed consent "prior to installation" (read 2026-12-23), and since [August 2026](https://developer.chrome.com/blog/cws-policy-updates-2026) every collection must be disclosed prominently, also the one the extension obviously needs.

An extension cannot ask anything before it is installed. So there are two steps. **Before the install, the listing discloses**: the summary names who gets the text, and the description opens with what is sent and to whom. **Before the first use, the notice asks**: nothing is sent until the user agrees on our own page. The icon in the page says only "Translate", so clicking it would not satisfy the strict reading. If a reviewer insists on "prior to installation", point to both.

- **In the bubble**, `uiAsk` in `public/_locales`: "This text has not been sent yet. Burbuja first needs your OK on where the text you select goes. The question opens in its own tab." *Read and decide* opens our page, *Not now* closes the bubble. Neither gives the consent.
- **On our page**, `options.html#consent`, above the settings: "Before the first translation" and `uiConsent`: "When you ask for a translation, Burbuja sends the selected text to the engines enabled in the settings: Google, Microsoft Bing and, with your own key, DeepL. Listen uses Google's voice or your browser's, which may be an online one. The developer receives nothing." Below it a link to the privacy policy, *Agree and translate* and *Not now*. English, Spanish and Polish.
- **Why not in the bubble.** The bubble is drawn inside the web page, which can cover, cut, shrink or move it and so get a click on a button that nobody saw; no check from inside found all the ways. No page can cover, frame or press our own page. The service worker takes the consent only from there, never from a content script. A click in the first half second after the page appears is ignored: it can be the second one of a double click in the bubble.
- **Before the agreement** the service worker refuses every translation and every listen that comes from a page, also by the shortcut, a language change or another tab. *Not now*, Esc, a click outside and closing our page store nothing. *Test* in the options works, because it sends a fixed sentence.
- **After it** our page closes, the browser goes back to the web page, and the bubble that asked translates by itself. If the web page was closed meanwhile and ours is the last tab of its window, it stays open as the settings page. If the user has selected another text by then, that one is not sent until the button in its own bubble is pressed. That works from an incognito window too, where our page opens in a normal window. The agreement is stored in storage.local, once per device, and holds for all tabs. A change in what is sent or to whom needs a new text and a higher `CONSENT_VERSION` in `src/settings.ts`: then everyone is asked again.
- **Firefox** asks at install and its build has none of this.

## If something goes wrong

The review takes [a few days, at times some weeks](https://developer.chrome.com/docs/webstore/review-process); after three weeks, ask developer support. New developers, new extensions and access to all sites get a closer look, and Burbuja is all three. The rejection arrives by email with the name of the violation:

| Violation | Likely reason here | Answer |
|---|---|---|
| Purple Potassium, excessive permissions | all sites, or one of the six hosts | appeal with the justification above |
| Purple Nickel, prominent disclosure | the notice on our page was not seen, or is not clear enough | point to step 2 of the test instructions; change the text where asked, new version |
| Purple Argon, privacy declarations | the data table does not match | correct the Privacy tab |
| Purple Lithium, privacy policy | the link fails or does not match | correct `main`, submit again |
| User data, storage of the DeepL key *(the guide has no name for it)* | it is not encrypted at rest | [the answer above](#if-the-deepl-key-at-rest-is-questioned) |
| Purple Copper, secure transmission | the selected text is in the address of Google's requests (HTTPS) | explain that Google's main endpoint refuses POST (measured 2026-10-24; not settled for the other two); if that is not accepted, the engine has to go |
| Yellow Magnesium, does not work | an engine blocked from the reviewer's network, a tab not reloaded | ask for the steps; point to the test instructions |
| Yellow Zinc, metadata | name or pictures say too little | improve the listing |
| Red Nickel, Red Potassium, Red Silicon, deceptive | taken for a Google product | point to the "not affiliated" line; remove the brand where asked |
| Blue Argon, remote code | a reply taken for code | explain that it is parsed as data |

- **Appeal** with the *Appeal* button on the item's page in the dashboard; everything else through the One Stop Support form. Answer once, with facts, and fix only what was asked.
- **New package**: raise the version. `package.json` has one version for both stores, so a fix only for Chrome also uses up a Firefox number; skipping one there is fine.
- **Warning on a published version**: usually 7 to 30 days to fix it, then it is taken down.
- **Google or Microsoft object to the endpoints**: there is no contract with either. Switch the engine off in a new version, or unpublish.

## Updates

1. Same commit, tag and version as Firefox, also in the link of the test instructions; the version must be [higher than the last one uploaded](https://developer.chrome.com/docs/webstore/update). Pushing the tag submits to addons.mozilla.org, never to Chrome.
2. `scripts/release-chrome --dry-run` makes the zip and loads it in Brave; load the same files in Chrome too, then upload it: dashboard → *Package* → *Upload new package*, or the API.
3. Compare the Privacy tab, the description and `privacy-policy.md` with the change. A new host or data type goes into all of them and the manifest together, and users must be [told prominently](https://developer.chrome.com/docs/webstore/program-policies/disclosure-requirements).
4. Submit. Every update is reviewed; users keep the old version meanwhile. A new permission that shows a warning [disables the extension](https://developer.chrome.com/docs/extensions/develop/concepts/permission-warnings) until the user accepts it.
5. A bad release: [roll back](https://developer.chrome.com/docs/webstore/rollback) in the dashboard. It publishes the previous version again under a new number, without a review.
