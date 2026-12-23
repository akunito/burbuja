import { describe, expect, it } from 'vitest';
import { clampBox, hostExcluded, place } from '../../src/selection';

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

describe('hostExcluded', () => {
  it('matches host and subdomains only', () => {
    expect(hostExcluded('docs.google.com', ['google.com'])).toBe(true);
    expect(hostExcluded('google.com', [' Google.com '])).toBe(true);
    expect(hostExcluded('notgoogle.com', ['google.com'])).toBe(false);
    expect(hostExcluded('x.com', ['', ' '])).toBe(false);
    expect(hostExcluded('docs.google.com.', ['google.com'])).toBe(true);
  });
});
