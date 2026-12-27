# Firefox Add-ons listing

Everything addons.mozilla.org (AMO) needs for the listed version, and how to submit it. [`amo-metadata.json`](amo-metadata.json) is what is sent; the texts are repeated here to be read. `scripts/checks.mjs` fails when the two differ or a text breaks an AMO limit.

## Submitting

Once per version, from a clean checkout of the public commit. That commit must already be `main` on GitHub (the listing links to the privacy policy there) and carry the tag `v<version>`, as in `package.json`; the script checks both. Pushing the tag starts `.github/workflows/release.yml`, which submits by itself with the repository's AMO credentials: push the tag only when everything below is ready, and do not also run `scripts/release`.

```bash
scripts/release --dry-run   # gate --full, package, sources, rebuild from the sources and compare, lint; uploads nothing
read -rs WEB_EXT_API_KEY; read -rs WEB_EXT_API_SECRET; export WEB_EXT_API_KEY WEB_EXT_API_SECRET
scripts/release
unset WEB_EXT_API_KEY WEB_EXT_API_SECRET
```

The key pair comes from https://addons.mozilla.org/developers/addon/api/key/. Do not type it on the command line: the shell history would keep it. Only the container that uploads gets it. The script waits up to 15 minutes for AMO's automatic approval and then saves the signed file in `web-ext-artifacts/`. If that does not come in time, the version is submitted and a person will look at it: the script says so and ends without an error (so does the workflow, without a GitHub release). Do not submit it again.

A version number can be used only once in both channels together, and a listed version must be higher than the last approved listed one.

### By hand in the Developer Hub

`web-ext` cannot send these. *My Add-ons* → Burbuja → *Edit Product Page*:

| Field | Value |
|---|---|
| Icon | `public/icon/128.png` (square PNG, 128×128) |
| Screenshots and captions | the list below |
| Privacy policy | the English part of [`privacy-policy.md`](privacy-policy.md) for English (US), the Spanish part for Spanish (Spain), without the heading |
| Support email | optional, public if set |

AMO also has API endpoints for them (`PATCH …/addons/addon/<id>/` with `icon`, `POST …/previews/`, `PATCH …/eula_policy/`).

### After the approval

1. Install from the AMO page in Firefox and Zen.
2. `git worktree add .output/gh-pages gh-pages`, `./scripts/npm run handover -- <version> .output/gh-pages/updates.json` with the version that AMO has just made public, the first listed one (the script refuses any other), commit and push `gh-pages`. Installs of the self-distributed 0.1.0 then get that version from AMO within a day and take every later version from AMO, with their settings (`./scripts/e2e migration`). Not needed again for later versions. Leave that file online.
3. Attach the signed `.xpi` to the GitHub release, and update the *Installation* section and the badge of the README.

### If something goes wrong

- **The upload of the sources failed** ("Uploading source failed"): the version exists on AMO. Do not run the script again; attach `.output/burbuja-<version>-sources.zip` by hand in *Manage Status & Versions* → the version → *Source code*.
- **Validation failed before "Submitting source"**: nothing was created if the version is not in *Manage Status & Versions*; fix it and run the script again.
- **Rejected or disabled by a reviewer**: answer in the version's page or by email, fix only what was asked, and submit under a **new version number**; a used number can never be used again, not even after deleting the version. If the disabled version was already in `updates.json`, run the handover again with the new one once it is approved: it replaces the entry.
- **The listing itself is rejected** (name, texts, images): AMO refuses every new listed version while it is ("Listed versions cannot be submitted while add-on listing is rejected"), so running the script again cannot help. Settle it with the reviewers first, then submit.

## Fields

| Field | Value | AMO limit |
|---|---|---|
| Name | Burbuja | 50 characters |
| URL (slug) | `burbuja-translate` (`burbuja` is taken by a theme) | 30 characters, unique |
| Summary | below | 250 characters, no URLs |
| Description | below | 15000 characters, Markdown (no HTML) |
| Categories | `language-support` | 3 |
| Tags | `translate` | 10, from AMO's fixed list |
| Homepage | https://github.com/akunito/burbuja | |
| Support site | https://github.com/akunito/burbuja/issues | |
| Licence | `MPL-2.0` | |
| Compatibility | Firefox for desktop 140 and newer; not Android | |
| Experimental / needs payment | no / no (DeepL is optional and has a free plan) | |
| Source code | `burbuja-<version>-sources.zip`, uploaded by the script | 200 MB |
| Notes for reviewers | below | 3000 characters |

## English (en-US)

### Summary

Select text on any page, click the small icon and read the translation in a bubble. The text you select is sent to Google Translate, with automatic fallback to Bing, or to DeepL with your own key. No account, no telemetry.

### Description

Burbuja translates what you select, where you are reading it. A small bubble opens next to the text. It closes with Esc or with a click outside of it, but not with one in a frame of the page where add-ons cannot run.

**How to use**

- Select text on any page and click the small icon that appears, or press Alt+Shift+T.
- The source language is detected; change it, or the target language, in the bubble.
- Swap translates the result back. Select a single word to also see its dictionary meanings, from Google.
- Listen to the translation or copy it with one click.
- Drag the bubble by its top bar or its footer if it covers something.
- For files on your computer, turn on "Access local files on your computer" in about:addons → Burbuja → Permissions and data (Firefox 153 and newer), then reload the file. PDF files do not work yet.

**Engines and fallback**

Google Translate answers first. If it fails, Burbuja tries Google's second endpoint, then Bing, then DeepL if you add your own DeepL API key. The bubble shows which engine answered, and you can translate the text again with another one. In the options you can enable, reorder and test each engine. The Google and Bing endpoints are free and unofficial, so one of them can stop working without notice.

**Options**

Target language (your browser's language by default) and a second language for text that is already in it; dark, light or system theme; icon or keyboard shortcut only; excluded sites; maximum selection length; dictionary on or off. The interface is in English, Spanish and Polish.

**What is sent, and to whom**

When you ask for a translation, the selected text and the two languages go to the engine that translates it: Google, Microsoft (Bing) or DeepL. If one fails, the text goes to the next one. When you press listen, the translation goes to Google's text-to-speech. If that does not work, or you switch both Google engines off, your browser's own voices read it (some of them can be online ones). Nothing is sent before you ask, and the page's address is never sent. If you save a DeepL key, Firefox asks for your permission and the key goes only to DeepL. With a free DeepL key, DeepL may keep your texts permanently and use them to train its systems, and its terms do not allow personal data: do not use such a key for personal or confidential text. The developer receives nothing: Burbuja has no server, no account and no telemetry.

[Privacy policy](https://github.com/akunito/burbuja/blob/main/docs/privacy-policy.md)

Open source (MPL-2.0): [source code](https://github.com/akunito/burbuja). Burbuja is not affiliated with Google, Microsoft or DeepL.

### Screenshots

From `docs/screenshots/`, in this order (PNG, under 4 MB; AMO shows at most 1280×800 and stores at most 2400×1800):

1. `panel-dark.png` — Select text and read the translation in a bubble.
2. `dictionary.png` — A single word also shows its dictionary meanings.
3. `engine-menu.png` — See which engine answered and switch to another one.
4. `panel-light.png` — Dark, light or system theme.
5. `options-engines.png` — Languages and engines: enable, order and test them.

## Español (es-ES)

### Resumen

Selecciona texto en cualquier página, pulsa el icono y lee la traducción en una burbuja. El texto se envía a Google Traductor, con respaldo automático en Bing, o a DeepL con tu propia clave. Sin cuenta ni telemetría.

### Descripción

Burbuja traduce lo que seleccionas, donde lo estás leyendo. Se abre una pequeña burbuja junto al texto. Se cierra con Esc o con un clic fuera de ella, pero no con uno en un marco de la página donde los complementos no pueden funcionar.

**Cómo se usa**

- Selecciona texto en cualquier página y pulsa el pequeño icono que aparece, o pulsa Alt+Mayús+T.
- El idioma de origen se detecta solo; puedes cambiarlo, o el de destino, en la burbuja.
- Intercambiar traduce el resultado de vuelta. Selecciona una sola palabra para ver también sus acepciones de diccionario, de Google.
- Escucha la traducción o cópiala con un clic.
- Arrastra la burbuja por la barra de arriba o por el pie si tapa algo.
- Para los archivos de tu ordenador, activa «Acceder a archivos locales en su ordenador» en about:addons → Burbuja → Permisos y datos (Firefox 153 y posteriores) y recarga el archivo. Los PDF aún no funcionan.

**Motores y respaldo**

Primero responde Google Traductor. Si falla, Burbuja prueba el segundo servicio de Google, después Bing y después DeepL si añades tu propia clave de la API de DeepL. La burbuja muestra qué motor ha respondido y puedes repetir la traducción con otro. En las opciones puedes activar, ordenar y probar cada motor. Los servicios de Google y Bing que usa son gratuitos y no oficiales, así que alguno puede dejar de funcionar sin aviso.

**Opciones**

Idioma de destino (por defecto el del navegador) y un segundo idioma para el texto que ya está en él; tema oscuro, claro o del sistema; icono o solo atajo de teclado; sitios excluidos; longitud máxima de la selección; diccionario sí o no. La interfaz está en inglés, español y polaco.

**Qué se envía y a quién**

Cuando pides una traducción, el texto seleccionado y los dos idiomas van al motor que lo traduce: Google, Microsoft (Bing) o DeepL. Si uno falla, el texto va al siguiente. Cuando pulsas escuchar, la traducción va a la voz de Google. Si no funciona, o desactivas los dos motores de Google, la leen las voces de tu navegador (algunas pueden ser en línea). No se envía nada antes de que lo pidas, y nunca se envía la dirección de la página. Si guardas una clave de DeepL, Firefox te pide permiso y la clave va solo a DeepL. Con una clave gratuita de DeepL, DeepL puede guardar tus textos para siempre y usarlos para entrenar sus sistemas, y sus condiciones no admiten datos personales: no uses una clave así con textos personales o confidenciales. El desarrollador no recibe nada: Burbuja no tiene servidor, ni cuenta, ni telemetría.

[Política de privacidad](https://github.com/akunito/burbuja/blob/main/docs/privacy-policy.md#español)

Código abierto (MPL-2.0): [código fuente](https://github.com/akunito/burbuja). Burbuja no está afiliada a Google, Microsoft ni DeepL.

### Capturas

Las mismas cinco y en el mismo orden. Textos:

1. `panel-dark.png` — Selecciona texto y lee la traducción en una burbuja.
2. `dictionary.png` — Una sola palabra muestra también sus acepciones de diccionario.
3. `engine-menu.png` — Mira qué motor ha respondido y cambia a otro.
4. `panel-light.png` — Tema oscuro, claro o del sistema.
5. `options-engines.png` — Idiomas y motores: actívalos, ordénalos y pruébalos.

## Notes for reviewers

Update the version in the first line for every submission.

````text
Burbuja 0.3.1. 0.3.0 is the first listed version: if it has not been reviewed yet, please read this one as a new add-on. Permissions, hosts and data types are the same in both.

SINCE 0.3.0
- DeepL's status 456 (character limit) has its own message and pauses DeepL for an hour; storage.session keeps that time and 4 bytes of a hash of the key.
- Retry waits for a 429's Retry-After, kept in memory only.
- Options say what a free DeepL key means for privacy, and how to allow file: pages (extension.isAllowedFileSchemeAccess()).
- Keyboard: Tab into the bubble, arrow keys in the engine menu.
- Listen reads long texts in parts, same host.
- Fixes for frames, scrolling and excluded addresses.

TEST (no account needed)
1. Open a page with foreign text, for example https://pl.wikipedia.org/wiki/Krak%C3%B3w
2. Select a sentence with the mouse and click the small icon next to it: the bubble shows the translation. Alt+Shift+T does the same.
3. In the bubble: change a language, swap, the engine chip, listen, copy, drag by the top bar. Esc closes it.
4. Options: enable, order and test the engines. DeepL is optional and needs your own API key: paste it, press Save and allow it.

NETWORK (src/engines/, src/tts.ts; only after a click or the shortcut)
- translate-pa.googleapis.com, translate.googleapis.com: Google Translate
- edge.microsoft.com/translate: Bing
- api-free.deepl.com, api.deepl.com: only with the user's key
- translate.google.com/translate_tts: on listen, unless both Google engines are off
The Google and Bing endpoints are those of their own web and browser clients, not a contracted API. The key in src/engines/google.ts is Google's public web-client key. Replies are parsed as JSON or decoded as audio; no remote code.

DATA CONSENT
Required websiteContent: the selected text. Optional authenticationInfo: the DeepL key, requested with permissions.request() on Save; without it DeepL is skipped. No page URL, cookies or identifiers are sent.

WHY <all_urls>
The user can select text on any site and in any frame. The content script watches for selections and shows icon and bubble. Without a press of the user it sends no text.

CLOSED SHADOW ROOT: NO SECURITY BOUNDARY
In Firefox a page can reach its nodes through event.originalTarget, and read or restyle the bubble. So our controls take only real clicks and keys of the user, where we placed them (meant() in entrypoints/content/index.tsx). The DeepL key is never in the page.

BUILD
WXT (Vite), minified. Default environment (Node 24.14.0, npm 11.9.0), from the source archive:
npm ci
npx wxt build -b firefox
.output/firefox-mv2 is then byte for byte the package (x86-64; ARM64 not checked). Docker: README.md, "AMO reviewers".

LINTER WARNINGS
- innerHTML (2): Preact's own code for dangerouslySetInnerHTML, never used here.
- Android 140/142: not offered for Android.
````
