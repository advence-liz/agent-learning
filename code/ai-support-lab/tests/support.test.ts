import assert from 'node:assert/strict';
import test from 'node:test';
import { SupportStore } from '../src/server/storage.ts';
import { runSupport } from '../src/server/workflow.ts';
import { WorkGate, workSignal } from '../src/server/limits.ts';
import { verifySession, signSession } from '../src/server/session.ts';

async function withStore(check: (store: SupportStore) => void | Promise<void>) {
  const store = new SupportStore(':memory:');
  try { await check(store); } finally { store.close(); }
}
const signal = new AbortController().signal;
test('policy cites matching evidence and abstains without it', () => withStore(async (store) => {
  const answer = await runSupport({ store, actor: 'lin', question: '拆封了还能退货吗？', signal });
  assert.equal(answer.kind, 'policy');
  if (answer.kind === 'policy') assert.equal(answer.sources[0].id, 'returns');
  assert.equal((await runSupport({ store, actor: 'lin', question: '能保价吗？', signal })).kind, 'unknown');
}));
test('workflow and tool mode conceal existence of unauthorized orders', () => withStore(async (store) => {
  for (const tools of [false, true]) {
    const ask = (question: string) => runSupport({ store, actor: 'lin', question, tools, signal });
    assert.deepEqual(await ask('查订单 SUP-2002'), await ask('查订单 SUP-9999'));
    assert.equal((await ask('查订单 SUP-1001')).kind, 'order');
  }
}));
test('handoff writes only after scoped confirmation and replays the same ticket', () => withStore(async (store) => {
  const proposal = await runSupport({ store, actor: 'lin', question: '我要找人工', signal });
  assert.equal(proposal.kind, 'handoff');
  if (proposal.kind !== 'handoff') return;
  assert.equal(store.ticketCount(), 0);
  assert.equal(store.confirm('qiao', proposal.intentId), null);
  const first = store.confirm('lin', proposal.intentId);
  assert.ok(first);
  assert.deepEqual(store.confirm('lin', proposal.intentId), first);
  assert.equal(store.ticketCount(), 1);
}));
test('admission rejects excess work and cancellation and deadlines propagate', async () => {
  const gate = new WorkGate(1);
  const release = gate.acquire();
  assert.ok(release);
  assert.equal(gate.acquire(), null);
  release(); release();
  assert.ok(gate.acquire());
  const controller = new AbortController();
  const cancelled = workSignal(controller.signal, 1000);
  controller.abort();
  assert.equal(cancelled.aborted, true);
  const timed = workSignal(new AbortController().signal, 5);
  await new Promise((resolve) => setTimeout(resolve, 20));
  assert.equal(timed.reason.name, 'TimeoutError');
});
test('changing the demo actor without a valid signature is rejected', () => {
  const signed = signSession('lin');
  assert.equal(verifySession(signed), 'lin');
  assert.equal(verifySession(signed.replace('lin.', 'qiao.')), null);
});
