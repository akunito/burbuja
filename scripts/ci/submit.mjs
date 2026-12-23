// Runs web-ext and tells its three ends apart. Its exit status is 1 also when all is submitted and only the approval did not come in time.
import { spawn } from 'node:child_process';

/** 'signed' | 'pending' (submitted, sources and notes included: web-ext 10.8.0 waits for the approval after all of that) | 'failed' */
export async function submit(bin, args, env) {
  const child = spawn(bin, args, { stdio: ['ignore', 'pipe', 'pipe'], env });
  let tail = '';
  for (const [from, to] of [[child.stdout, process.stdout], [child.stderr, process.stderr]]) {
    from.on('data', (d) => { to.write(d); tail = (tail + d).slice(-4000); });
  }
  const code = await new Promise((done) => { child.on('error', () => done(1)); child.on('close', done); });
  return code === 0 ? 'signed' : tail.includes('Approval: timeout exceeded') ? 'pending' : 'failed';
}
