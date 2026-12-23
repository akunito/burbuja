"""Pages for scripts/sites. A page that shows a bot check, a login wall or an error is "not testable"; the next URL of its
row is another site of the same type. live: translated by the real engines (at most 6), all others by a canned local reply."""

LOCAL = 'http://127.0.0.1:8766'

# (name, type, [url, alternatives…], live)
SITES = [
    ('github-image', 'code: image view', ['https://github.com/noctalia-dev/luciole/blob/main/assets/screenshots/columns-text-preview.png'], False),
    ('github-source', 'code: source file', ['https://github.com/python/cpython/blob/main/Lib/this.py'], False),
    ('github-readme', 'code: README', ['https://github.com/preactjs/preact'], True),
    ('github-issue', 'code: issue', ['https://github.com/wxt-dev/wxt/issues/357'], False),
    ('wikipedia-en', 'encyclopedia', ['https://en.wikipedia.org/wiki/Translation'], True),
    ('wikipedia-es', 'encyclopedia', ['https://es.wikipedia.org/wiki/Traducci%C3%B3n'], False),
    ('wikipedia-ar', 'right to left', ['https://ar.wikipedia.org/wiki/%D8%AA%D8%B1%D8%AC%D9%85%D8%A9'], True),
    ('wikipedia-ja', 'CJK', ['https://ja.wikipedia.org/wiki/%E7%BF%BB%E8%A8%B3'], True),
    ('wikipedia-long', 'very long page', ['https://en.wikipedia.org/wiki/List_of_chemical_elements'], False),
    ('news-guardian', 'news, sticky header, consent', ['https://www.theguardian.com/about', 'https://www.theguardian.com/international'], False),
    ('news-elpais', 'news, sticky header, consent', ['https://elpais.com/', 'https://www.elmundo.es/'], False),
    ('news-spiegel', 'news, sticky header, consent', ['https://www.spiegel.de/', 'https://www.tagesschau.de/'], True),
    ('news-onet', 'news, sticky header, consent', ['https://www.onet.pl/', 'https://www.polsatnews.pl/'], False),
    ('docs-mdn', 'technical docs', ['https://developer.mozilla.org/en-US/docs/Web/CSS/z-index'], False),
    ('docs-react', 'technical docs, SPA', ['https://react.dev/learn'], False),
    ('docs-python', 'technical docs', ['https://docs.python.org/3/tutorial/introduction.html'], False),
    ('forum-discourse', 'forum', ['https://meta.discourse.org/t/welcome-to-meta-discourse-org/1', 'https://discourse.nixos.org/'], False),
    ('reddit', 'forum', ['https://www.reddit.com/r/firefox/', 'https://old.reddit.com/r/firefox/'], False),
    ('hacker-news', 'forum', ['https://news.ycombinator.com/'], True),
    ('stack-overflow', 'questions and answers', ['https://stackoverflow.com/questions/11227809/why-is-processing-a-sorted-array-faster-than-processing-an-unsorted-array',
                                              'https://superuser.com/questions/1137', 'https://askubuntu.com/questions/1'], False),
    ('shop-ikea', 'shop', ['https://www.ikea.com/us/en/cat/chairs-fu002/', 'https://www.lego.com/en-us/themes/city'], False),
    ('shop-books', 'shop', ['https://books.toscrape.com/', 'https://www.gog.com/en/'], False),
    ('app-regex101', 'web app', ['https://regex101.com/', 'https://squoosh.app/'], False),
    ('landing-stripe', 'landing page with popovers', ['https://stripe.com/', 'https://linear.app/'], False),
    ('iframes-w3schools', 'iframes', ['https://www.w3schools.com/html/html_iframe.asp'], False),
    ('video-youtube', 'video', ['https://www.youtube.com/watch?v=jNQXAC9IVRw', 'https://vimeo.com/76979871'], False),
    ('map-osm', 'map', ['https://www.openstreetmap.org/#map=12/50.06/19.94'], False),
    ('csp-strict', 'strict CSP', ['https://content-security-policy.com/', 'https://securityheaders.com/'], False),
    ('plain-text', 'plain text', ['https://www.rfc-editor.org/rfc/rfc2324.txt'], False),
    ('pdf', 'PDF', ['https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf'], False),
    ('transform-root', 'transform on <html> (local page)', [f'{LOCAL}/transform.html'], False),
    ('zoom-root', 'zoom on <html> (local page)', [f'{LOCAL}/zoom.html'], False),
    ('bot-check', 'a bot check that passes by itself (local page): must be "not testable: bot check"', [f'{LOCAL}/bot-check'], False),
]
