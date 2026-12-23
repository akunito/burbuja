// @vitest-environment happy-dom
import { beforeEach, describe, expect, it } from 'vitest';
import { focusInFrame, focused } from '../../src/selection';

/** What the browser says: happy-dom moves no focus into a frame. */
const active = (root: Document | ShadowRoot, e: Element | null) => Object.defineProperty(root, 'activeElement', { value: e, configurable: true });
const add = (to: ParentNode, name: string) => { const e = document.createElement(name); to.append(e); return e; };

beforeEach(() => { document.body.innerHTML = ''; active(document, document.body); });

describe('focusInFrame', () => {
  it('names the frame with the focus, of any kind', () => {
    for (const name of ['iframe', 'frame', 'object', 'embed']) {
      const f = add(document.body, name);
      active(document, f);
      expect(focusInFrame()).toBe(f);
    }
  });
  it('no frame: nothing, the page itself, a field, an element of the page whose name begins like one', () => {
    for (const e of [null, document.body, add(document.body, 'input'), add(document.body, 'iframe-box')]) {
      active(document, e);
      expect(focusInFrame()).toBeUndefined();
    }
  });
  it('a frame in a shadow root in a shadow root, open or closed: Firefox shows both to an extension', () => {
    for (const mode of ['open', 'closed'] as const) {
      const outer = add(document.body, 'div'), root = outer.attachShadow({ mode });
      const inner = add(root, 'div'), deep = inner.attachShadow({ mode });
      const f = add(deep, 'iframe');
      for (const [e, r] of [[outer, root], [inner, deep]] as const) Object.defineProperty(e, 'openOrClosedShadowRoot', { value: r });
      active(document, outer);
      active(root, inner);
      active(deep, f);
      expect(focusInFrame()).toBe(f);
      active(deep, add(deep, 'input'));
      expect(focusInFrame()).toBeUndefined();
    }
  });
});

describe('focused', () => {
  it('the element itself, not the host of the open shadow root around it', () => {
    const host = add(document.body, 'div'), root = host.attachShadow({ mode: 'open' }), field = add(root, 'input');
    active(document, host);
    active(root, field);
    expect(focused()).toBe(field);
    active(document, null);
    expect(focused()).toBeNull();
  });
});
