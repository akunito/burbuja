# Changelog

What changes for who uses Burbuja, newest first. Versions before 0.3.0 are in the [releases](https://github.com/akunito/burbuja/releases).

## 0.3.1

- DeepL: when your key has reached its character limit, the bubble and *Test* say so, and which engine answered instead. Before, it said "key rejected".
- DeepL then gets no new selections for an hour, or until the browser is closed. It is asked before that only if you choose it in the bubble, press *Test*, or press *Retry* and no other engine answers; if it answers, the pause is over. A new key ends it at once.
- After "rate limited", *Retry* asks the engine again when no other engine answers and the time that it asked for is over, or 5 seconds if it named none. Before, it was left alone for a minute. This wait is in memory only: Chrome forgets it when it stops Burbuja's background, after about 30 seconds without use.
- The options, the privacy policy and the store pages say what a free DeepL key means: DeepL may keep your texts permanently and train its systems with them, and does not allow personal data. With a paid key it does neither.
- The options no longer promise 500,000 characters a month: DeepL's free plans have changed.
- Ten small fixes for keyboard, frames and long texts. Among them, the keyboard shortcut no longer translates an older selection in another frame.
- *Listen* tries again when the connection to Google's voice fails for a moment. When no voice answers at all, the bubble says so. Before, the button could stay on *Stop*, for example in Zen on Linux without a speech service.
- The options show whether Burbuja may work in files on your computer (`file://`), a switch that only you can press, in the browser, and help you find it. There are no new permissions. PDF files do not work yet.
- For who builds it: `npm run build-for-amo`, and the steps for Chrome's reviewers on a page of their own.
