import { expect, it, vi } from 'vitest';
import { speech } from '../helpers';

it('Chrome: `speaking` may be our own utterance that never begins, so it does not keep Listen waiting', async () => {
  vi.useFakeTimers();
  const b = speech(1);
  const r = b.speak();
  b.synth.speaking = true;
  await vi.advanceTimersByTimeAsync(10_000);
  expect(r.got).toBe(false);
  vi.useRealTimers();
});
