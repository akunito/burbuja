// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { nest } from '../../src/selection';

const get = (id: string) => document.getElementById(id)!;
let looked: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  // no layout here: what is displayed has its own e2e case, layer_nest
  Element.prototype.checkVisibility = () => true;
  looked = vi.spyOn(Element.prototype, 'closest');
  looked.mockClear();
});

describe('nest', () => {
  it('a dialog as deep as it is long, and nothing in it that fits: each element is looked at once at most, and not all of 10,000', () => {
    const level = (n: number): string => `${'<button>x</button>'.repeat(500)}${n ? `<div>${level(n - 1)}</div>` : '<p id="t">text <a href="#">link</a></p>'}`;
    document.body.innerHTML = `<dialog id="d">${level(19)}</dialog>`;
    expect(document.querySelectorAll('button').length).toBe(10_000);
    expect(nest(get('d'), get('t').firstChild!, new Set())).toBeUndefined();
    expect(looked.mock.calls.length).toBeLessThanOrEqual(1100);
  });
  it('the nearest text, after the selection rather than before it, never outside of the layer', () => {
    document.body.innerHTML = '<p>outside</p><dialog id="d"><p id="count">1</p><div><p id="before">x</p><p id="t">text <a href="#">link</a></p></div><p id="after">y</p></dialog><p>outside</p>';
    const from = get('t').firstChild!;
    expect(nest(get('d'), from, new Set())?.id).toBe('before'); // in the same part of the dialog
    get('before').remove();
    expect(nest(get('d'), from, new Set())?.id).toBe('after');
    get('after').remove();
    expect(nest(get('d'), from, new Set())?.id).toBe('count');
    expect(nest(get('d'), from, new Set([get('count')]))).toBeUndefined();
    get('count').remove();
    expect(nest(get('d'), from, new Set())).toBeUndefined();
    expect(nest(get('d'), get('d'), new Set())).toBeUndefined();
  });
});
