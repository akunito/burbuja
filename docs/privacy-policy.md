# Burbuja privacy policy

[English](#english) · [Español](#español). Applies to Burbuja 0.2.0 and later, for Firefox and Zen. Last change: 2026-12-21.

## English

Burbuja translates the text you select. To do that it sends the text to a translation service. The developer of Burbuja has no server and receives nothing: no text, no statistics, no crash reports, no telemetry.

**What is sent, and when**

Nothing is sent while you browse or when you select text. A request leaves your browser only when you click the Burbuja icon next to a selection, press the keyboard shortcut, change a language, the direction or the engine in the bubble, retry, press listen, or press *Test* in the options.

- **Google Translate** (translate-pa.googleapis.com, translate.googleapis.com): the selected text, the source language (or "detect") and the target language, when you translate and Google is the engine.
- **Microsoft Bing Translator** (edge.microsoft.com): the same, when you translate and Bing is the engine.
- **DeepL** (api-free.deepl.com, api.deepl.com): the same, plus your DeepL API key. Only if you saved a DeepL key and allowed sending it, and DeepL is the engine.
- **Google Translate text-to-speech** (translate.google.com): the translation shown in the bubble and its language, when you press listen and at least one of the two Google engines is enabled.

**Good to know**

- The engines are tried in the order set in the options (at first Google, Bing, DeepL) until one answers, or you choose one in the bubble. So one text can reach more than one of them. Engines you switch off in the options are not used for translations. If the text is already in your target language, it is sent a second time to get the translation into your second language.
- *Test* in the options sends a fixed sentence ("Good morning, how are you?"), not your text.
- Burbuja does not send the address or title of the page, the text around the selection, cookies or any identifier. As with every web request, the service also sees your IP address, your browser's version and its language preferences.
- If both Google engines are off, or Google's text-to-speech does not work, Burbuja uses the speech voices of your browser and operating system.
- All requests are encrypted (HTTPS).

What these services do with the text is governed by their own policies: [Google](https://policies.google.com/privacy), [Microsoft](https://www.microsoft.com/privacy/privacystatement), [DeepL](https://www.deepl.com/privacy). Do not translate text you would not paste into their websites.

**What is stored on your device**

- Your settings: languages, engine order, theme, behaviour and the list of excluded sites. They are kept in the browser's sync storage: if you use Firefox Sync for add-ons, your browser copies them to your other devices through your Mozilla account.
- Your DeepL API key, only on this device and never synced. Like other add-on data it is not encrypted on disk.
- The last translations (up to 200), only in memory, to avoid asking twice. They are gone when the browser closes. Translations made in a private window are never kept there. Selected text and translations are never written to disk.

**Your control**

Switch engines off, exclude sites or remove the DeepL key in the options. Firefox lists what Burbuja declares (website content; authentication information for the DeepL key, optional) under *about:addons* → Burbuja → *Permissions and data*, where you can withdraw the DeepL permission. Removing Burbuja deletes everything it stored on the device.

Questions: https://github.com/akunito/burbuja/issues

## Español

Burbuja traduce el texto que seleccionas. Para eso envía el texto a un servicio de traducción. El desarrollador de Burbuja no tiene ningún servidor y no recibe nada: ni textos, ni estadísticas, ni informes de fallos, ni telemetría.

**Qué se envía y cuándo**

No se envía nada mientras navegas ni al seleccionar texto. Solo sale una petición de tu navegador cuando pulsas el icono de Burbuja junto a la selección, usas el atajo de teclado, cambias un idioma, el sentido o el motor en la burbuja, reintentas, pulsas escuchar o pulsas *Probar* en las opciones.

- **Google Traductor** (translate-pa.googleapis.com, translate.googleapis.com): el texto seleccionado, el idioma de origen (o «detectar») y el de destino, cuando traduces y el motor es Google.
- **Traductor de Microsoft Bing** (edge.microsoft.com): lo mismo, cuando traduces y el motor es Bing.
- **DeepL** (api-free.deepl.com, api.deepl.com): lo mismo, más tu clave de la API de DeepL. Solo si guardaste una clave de DeepL y permitiste enviarla, y el motor es DeepL.
- **Voz de Google Traductor** (translate.google.com): la traducción que muestra la burbuja y su idioma, cuando pulsas escuchar y al menos uno de los dos motores de Google está activado.

**Conviene saber**

- Los motores se prueban en el orden de las opciones (al principio Google, Bing, DeepL) hasta que uno responde, o eliges uno en la burbuja. Así que un mismo texto puede llegar a más de uno. Los motores que desactivas en las opciones no se usan para traducir. Si el texto ya está en tu idioma de destino, se envía una segunda vez para traducirlo a tu segundo idioma.
- *Probar*, en las opciones, envía una frase fija («Good morning, how are you?»), no tu texto.
- Burbuja no envía la dirección ni el título de la página, ni el texto que rodea a la selección, ni cookies, ni ningún identificador. Como en cualquier petición web, el servicio ve además tu dirección IP, la versión de tu navegador y sus preferencias de idioma.
- Si los dos motores de Google están desactivados, o la voz de Google no funciona, Burbuja usa las voces de tu navegador y de tu sistema operativo.
- Todas las peticiones van cifradas (HTTPS).

Lo que esos servicios hacen con el texto depende de sus propias políticas: [Google](https://policies.google.com/privacy), [Microsoft](https://www.microsoft.com/privacy/privacystatement), [DeepL](https://www.deepl.com/privacy). No traduzcas textos que no pegarías en sus páginas web.

**Qué se guarda en tu dispositivo**

- Tus ajustes: idiomas, orden de los motores, tema, comportamiento y la lista de sitios excluidos. Están en el almacenamiento sincronizado del navegador: si usas Firefox Sync para los complementos, tu navegador los copia a tus otros dispositivos mediante tu cuenta de Mozilla.
- Tu clave de la API de DeepL, solo en este dispositivo y nunca sincronizada. Como otros datos de complementos, no está cifrada en el disco.
- Las últimas traducciones (hasta 200), solo en memoria, para no pedirlas dos veces. Desaparecen al cerrar el navegador. Las traducciones hechas en una ventana privada nunca se guardan ahí. El texto seleccionado y las traducciones nunca se escriben en el disco.

**Tu control**

Desactiva motores, excluye sitios o borra la clave de DeepL en las opciones. Firefox muestra lo que Burbuja declara (contenido de sitios web; información de autenticación para la clave de DeepL, opcional) en *about:addons* → Burbuja → *Permisos y datos*, donde puedes retirar el permiso de DeepL. Al eliminar Burbuja se borra todo lo que guardó en el dispositivo.

Preguntas: https://github.com/akunito/burbuja/issues
