import { afterEach, expect, it, vi } from 'vitest';
import { oncePerFrame } from '../../src/frames';

afterEach(() => vi.unstubAllGlobals());

it('runs once for each frame, however often it is asked, and not after cancel', () => {
  const frames = new Map<number, () => void>();
  let id = 0;
  vi.stubGlobal('requestAnimationFrame', (f: () => void) => { frames.set(++id, f); return id; });
  vi.stubGlobal('cancelAnimationFrame', (n: number) => { frames.delete(n); });
  const next = () => { const all = [...frames.values()]; frames.clear(); for (const f of all) f(); };
  const run = vi.fn(), { ask, cancel } = oncePerFrame(run);
  for (let i = 0; i < 5; i++) ask();
  expect(run).toHaveBeenCalledTimes(0);
  next();
  expect(run).toHaveBeenCalledTimes(1);
  next();
  expect(run).toHaveBeenCalledTimes(1);
  ask();
  cancel();
  next();
  expect(run).toHaveBeenCalledTimes(1);
  ask();
  next();
  expect(run).toHaveBeenCalledTimes(2);
});
