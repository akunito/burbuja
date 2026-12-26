# Burbuja privacy policy

[English](#english) · [Español](#español). Applies to Burbuja 0.2.0 and later for Firefox and Zen, and 0.3.0 and later for Chrome and Brave. Last change: 2026-12-25.

## English

Burbuja translates the text you select. To do that it sends the text to a translation service. The developer of Burbuja has no server and receives nothing: no text, no statistics, no crash reports, no telemetry.

**What is sent, and when**

Nothing is sent while you browse or when you select text. A request leaves your browser only when you click the Burbuja icon next to a selection, press the keyboard shortcut, change a language, the direction or the engine in the bubble, retry, press listen, or press *Test* in the options. To show the icon and the bubble in their place, Burbuja checks on your device whether text is selected, where on the page it is, and whether the site is on your list of excluded sites.

In Chrome and Brave, the first time you ask for a translation the bubble says that your text has not been sent yet, and its button opens a notice in Burbuja's own settings page that says where the text goes. None of your text is sent until you press *Agree and translate* there; with *Not now*, or if you close it, nothing is sent. In Firefox and Zen the browser itself tells you when you install Burbuja that it shares website content, so there is no second notice.

- **Google Translate** (translate-pa.googleapis.com, translate.googleapis.com): the selected text, the source language (or "detect") and the target language, when you translate and Google is the engine.
- **Microsoft Bing Translator** (edge.microsoft.com): the same, when you translate and Bing is the engine.
- **DeepL** (api-free.deepl.com, api.deepl.com): the same, plus your DeepL API key. Only if you saved a DeepL key (in Firefox and Zen you must also allow sending it) and DeepL is the engine.
- **Google Translate text-to-speech** (translate.google.com): the translation shown in the bubble and its language, when you press listen and at least one of the two Google engines is enabled.

**Good to know**

- The engines are tried in the order set in the options (at first Google, Bing, DeepL) until one answers, or you choose one in the bubble. So one text can reach more than one of them. Engines you switch off in the options are not used for translations. If the text is already in your target language, it is sent a second time to get the translation into your second language.
- *Test* in the options sends a fixed sentence ("Good morning, how are you?"), not your text.
- Burbuja does not send the address or title of the page, the text around the selection, cookies or any identifier. As with every web request, the service also sees your IP address, your browser's version, its language preferences and whatever else the browser itself adds. In Chrome and Brave, Bing and DeepL can also see that the request comes from Burbuja: its public extension ID, the same for every user.
- If both Google engines are off, or Google's text-to-speech does not work, Burbuja uses the speech voices of your browser and operating system. Some of those can be online voices (in Chrome, Google's); with one of them, the translation is sent to its provider.
- All requests are encrypted (HTTPS).

What these services do with the text is governed by their own policies: [Google](https://policies.google.com/privacy), [Microsoft](https://www.microsoft.com/privacy/privacystatement), [DeepL](https://www.deepl.com/privacy). Do not translate text you would not paste into their websites. With a free DeepL API key, DeepL may keep your texts permanently and use them to train its systems, and its [terms](https://www.deepl.com/pro-license) do not allow personal data: do not use it for personal or confidential text. With a paid key DeepL does neither.

**What is stored on your device**

- Your settings: languages, engine order, theme, behaviour and the list of excluded sites. They are kept in the browser's sync storage: if you let your browser sync its extensions (Firefox Sync, Chrome sync), it copies them to your other devices through that service.
- Your DeepL API key, only on this device and never synced. Like other add-on data it is not encrypted on disk.
- In Chrome and Brave, the fact that you agreed to the notice, only on this device and never synced, so that it is shown once.
- When your DeepL key has reached its character limit, until when Burbuja leaves DeepL alone (an hour at most) and a short checksum that tells this key from another, only in memory.
- The last translations (up to 200), only in memory, to avoid asking twice. They are gone when the browser closes, or earlier. Translations made in a private or incognito window are never kept there. Selected text and translations are never written to disk.

**Your control**

Switch engines off, exclude sites or remove the DeepL key in the options. In Chrome and Brave you can also limit the sites where Burbuja runs, under *chrome://extensions* → Burbuja → *Details* → *Site access*. Firefox lists what Burbuja declares (website content; authentication information for the DeepL key, optional) under *about:addons* → Burbuja → *Permissions and data*, where you can withdraw the DeepL permission. Removing Burbuja deletes everything it stored on the device.

**Limited use**

Burbuja uses the text you select only to translate it and, if you press listen, to read the translation aloud; the DeepL key only to call DeepL. What the translation services may do with the text they receive is said above, also for a free DeepL key. The developer does not receive it, sell it or use it for advertising. Burbuja's use of this data complies with the [Chrome Web Store User Data Policy](https://developer.chrome.com/docs/webstore/program-policies/limited-use), including the Limited Use requirements.

Questions: https://github.com/akunito/burbuja/issues

## Español

Burbuja traduce el texto que seleccionas. Para eso envía el texto a un servicio de traducción. El desarrollador de Burbuja no tiene ningún servidor y no recibe nada: ni textos, ni estadísticas, ni informes de fallos, ni telemetría.

**Qué se envía y cuándo**

No se envía nada mientras navegas ni al seleccionar texto. Solo sale una petición de tu navegador cuando pulsas el icono de Burbuja junto a la selección, usas el atajo de teclado, cambias un idioma, el sentido o el motor en la burbuja, reintentas, pulsas escuchar o pulsas *Probar* en las opciones. Para mostrar el icono y la burbuja en su sitio, Burbuja comprueba en tu dispositivo si hay texto seleccionado, en qué parte de la página está y si el sitio está en tu lista de sitios excluidos.

En Chrome y Brave, la primera vez que pides una traducción la burbuja te dice que tu texto aún no se ha enviado, y su botón abre un aviso en la propia página de ajustes de Burbuja que dice adónde va el texto. No se envía ningún texto tuyo hasta que pulsas ahí *Aceptar y traducir*; con *Ahora no*, o si lo cierras, no se envía nada. En Firefox y Zen es el propio navegador el que te dice, al instalar Burbuja, que comparte contenido de sitios web, así que no hay un segundo aviso.

- **Google Traductor** (translate-pa.googleapis.com, translate.googleapis.com): el texto seleccionado, el idioma de origen (o «detectar») y el de destino, cuando traduces y el motor es Google.
- **Traductor de Microsoft Bing** (edge.microsoft.com): lo mismo, cuando traduces y el motor es Bing.
- **DeepL** (api-free.deepl.com, api.deepl.com): lo mismo, más tu clave de la API de DeepL. Solo si guardaste una clave de DeepL (en Firefox y Zen, además, tienes que permitir enviarla) y el motor es DeepL.
- **Voz de Google Traductor** (translate.google.com): la traducción que muestra la burbuja y su idioma, cuando pulsas escuchar y al menos uno de los dos motores de Google está activado.

**Conviene saber**

- Los motores se prueban en el orden de las opciones (al principio Google, Bing, DeepL) hasta que uno responde, o eliges uno en la burbuja. Así que un mismo texto puede llegar a más de uno. Los motores que desactivas en las opciones no se usan para traducir. Si el texto ya está en tu idioma de destino, se envía una segunda vez para traducirlo a tu segundo idioma.
- *Probar*, en las opciones, envía una frase fija («Good morning, how are you?»), no tu texto.
- Burbuja no envía la dirección ni el título de la página, ni el texto que rodea a la selección, ni cookies, ni ningún identificador. Como en cualquier petición web, el servicio ve además tu dirección IP, la versión de tu navegador, sus preferencias de idioma y lo que el propio navegador añada. En Chrome y Brave, Bing y DeepL pueden ver también que la petición viene de Burbuja: su identificador público de extensión, igual para todos los usuarios.
- Si los dos motores de Google están desactivados, o la voz de Google no funciona, Burbuja usa las voces de tu navegador y de tu sistema operativo. Algunas pueden ser voces en línea (en Chrome, las de Google); con una de ellas, la traducción se envía a su proveedor.
- Todas las peticiones van cifradas (HTTPS).

Lo que esos servicios hacen con el texto depende de sus propias políticas: [Google](https://policies.google.com/privacy), [Microsoft](https://www.microsoft.com/privacy/privacystatement), [DeepL](https://www.deepl.com/privacy). No traduzcas textos que no pegarías en sus páginas web. Con una clave gratuita de la API de DeepL, DeepL puede guardar tus textos para siempre y usarlos para entrenar sus sistemas, y sus [condiciones](https://www.deepl.com/pro-license) no admiten datos personales: no la uses con textos personales o confidenciales. Con una clave de pago, DeepL no hace ninguna de las dos cosas.

**Qué se guarda en tu dispositivo**

- Tus ajustes: idiomas, orden de los motores, tema, comportamiento y la lista de sitios excluidos. Están en el almacenamiento sincronizado del navegador: si dejas que tu navegador sincronice sus extensiones (Firefox Sync, sincronización de Chrome), los copia a tus otros dispositivos mediante ese servicio.
- Tu clave de la API de DeepL, solo en este dispositivo y nunca sincronizada. Como otros datos de complementos, no está cifrada en el disco.
- En Chrome y Brave, el hecho de que aceptaste el aviso, solo en este dispositivo y nunca sincronizado, para mostrarlo una sola vez.
- Cuando tu clave de DeepL ha llegado a su límite de caracteres, hasta cuándo Burbuja deja en paz a DeepL (una hora como mucho) y una breve suma de comprobación que distingue esa clave de otra, solo en memoria.
- Las últimas traducciones (hasta 200), solo en memoria, para no pedirlas dos veces. Desaparecen al cerrar el navegador, o antes. Las traducciones hechas en una ventana privada o de incógnito nunca se guardan ahí. El texto seleccionado y las traducciones nunca se escriben en el disco.

**Tu control**

Desactiva motores, excluye sitios o borra la clave de DeepL en las opciones. En Chrome y Brave también puedes limitar los sitios donde funciona Burbuja, en *chrome://extensions* → Burbuja → *Detalles* → *Acceso al sitio*. Firefox muestra lo que Burbuja declara (contenido de sitios web; información de autenticación para la clave de DeepL, opcional) en *about:addons* → Burbuja → *Permisos y datos*, donde puedes retirar el permiso de DeepL. Al eliminar Burbuja se borra todo lo que guardó en el dispositivo.

**Uso limitado**

Burbuja usa el texto que seleccionas solo para traducirlo y, si pulsas escuchar, para leer la traducción en voz alta; la clave de DeepL, solo para llamar a DeepL. Lo que los servicios de traducción pueden hacer con el texto que reciben está dicho más arriba, también para una clave gratuita de DeepL. El desarrollador no recibe esos datos, no los vende y no los usa para publicidad. El uso que hace Burbuja de estos datos cumple la [política de datos de usuario de Chrome Web Store](https://developer.chrome.com/docs/webstore/program-policies/limited-use), incluidos los requisitos de uso limitado.

Preguntas: https://github.com/akunito/burbuja/issues
