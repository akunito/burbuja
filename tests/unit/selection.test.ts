import { describe, expect, it } from 'vitest';
import { clampBox, hostExcluded, inBoxes, place } from '../../src/selection';

describe('place', () => {
  const r = { left: 100, top: 100, right: 300, bottom: 120 };
  it('below the selection when it fits', () => expect(place(r, 400, 200, 1280, 900)).toEqual({ left: 100, top: 128 }));
  it('above when there is no room below', () => expect(place({ ...r, top: 800, bottom: 820 }, 400, 200, 1280, 900)).toEqual({ left: 100, top: 592 }));
  it('clamped to the right edge', () => expect(place({ ...r, left: 1100 }, 400, 200, 1280, 900).left).toBe(872));
  it('clamped inside a tiny viewport', () => expect(place(r, 400, 380, 420, 300)).toEqual({ left: 12, top: 8 }));
});

describe('clampBox', () => {
  it('keeps a position that fits', () => expect(clampBox(300, 200, 400, 150, 1280, 900)).toEqual({ left: 300, top: 200 }));
  it('stops at the bottom right', () => expect(clampBox(5000, 5000, 400, 150, 1280, 900)).toEqual({ left: 872, top: 742 }));
  it('stops at the top left', () => expect(clampBox(-50, -50, 400, 150, 1280, 900)).toEqual({ left: 8, top: 8 }));
  it('box larger than the viewport: top left margin', () => expect(clampBox(100, 100, 400, 380, 300, 200)).toEqual({ left: 8, top: 8 }));
});

describe('inBoxes', () => {
  // a bubble with its engine menu, which begins above it
  const at = [{ left: 100, top: 200, right: 500, bottom: 340 }, { left: 108, top: 150, right: 268, bottom: 301 }];
  it('in one of them, and 1 px of rounding', () => {
    for (const [x, y] of [[300, 210], [120, 160], [99, 200], [501, 341]] as const) expect(inBoxes(at, x, y, 'mouse')).toBe(true);
  });
  it('not beside them, also not in the corner between bubble and menu', () => {
    for (const [x, y] of [[300, 190], [98, 210], [502, 210], [300, 342], [120, 148]] as const) expect(inBoxes(at, x, y, 'mouse')).toBe(false);
    expect(inBoxes([], 0, 0, 'mouse')).toBe(false);
  });
  it('a finger 12 px beside a control is taken for it, no more', () => {
    for (const [x, y] of [[88, 200], [512, 352], [120, 138]] as const) expect(inBoxes(at, x, y, 'touch')).toBe(true);
    for (const [x, y] of [[87, 200], [512, 353], [300, 187]] as const) expect(inBoxes(at, x, y, 'touch')).toBe(false);
    expect(inBoxes(at, 88, 200, 'pen')).toBe(false);
  });
});

describe('hostExcluded', () => {
  it('matches host and subdomains only', () => {
    expect(hostExcluded('docs.google.com', ['google.com'])).toBe(true);
    expect(hostExcluded('google.com', [' Google.com '])).toBe(true);
    expect(hostExcluded('notgoogle.com', ['google.com'])).toBe(false);
    expect(hostExcluded('x.com', ['', ' '])).toBe(false);
    expect(hostExcluded('docs.google.com.', ['google.com'])).toBe(true);
  });
});
