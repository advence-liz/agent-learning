import { createUIMessageStream, createUIMessageStreamResponse } from 'ai';
import type { NextRequest } from 'next/server';
import { randomUUID } from 'node:crypto';
import { setTimeout as delay } from 'node:timers/promises';
import { z } from 'zod';
import { actorOf, allowed, problem, readBody, store } from '../../../server/http.ts';
import { WorkGate, workSignal } from '../../../server/limits.ts';
import { reply, runSupport } from '../../../server/workflow.ts';
import type { SupportMessage } from '../../../shared/contracts.ts';

export const runtime = 'nodejs';
const gate = new WorkGate(4);
const bodySchema = z.object({
  messages: z.array(z.object({ role: z.enum(['user', 'assistant', 'system']), parts: z.array(z.object({ type: z.string(), text: z.string().optional() })).max(24) })).min(1).max(16),
  mode: z.enum(['workflow', 'tools']).default('workflow'),
  fault: z.enum(['none', 'timeout', 'model-error']).default('none'),
});

export async function POST(req: NextRequest) {
  if (!allowed(req)) return problem('来源不允许', 403);
  const actor = actorOf(req);
  if (!actor) return problem('请先选择演示账号', 401);
  const parsed = bodySchema.safeParse(await readBody(req).catch(() => null));
  if (!parsed.success) return problem('消息格式不正确或过长', 400);
  const { messages, mode, fault } = parsed.data;
  const text = (msg: typeof messages[number]) => msg.parts.filter((p) => p.type === 'text').map((p) => p.text ?? '').join('').trim().slice(0, 1000);
  const last = messages.at(-1);
  const question = last?.role === 'user' ? text(last) : '';
  if (!question) return problem('请输入问题', 400);
  const previous = messages.slice(0, -1).filter((m) => m.role === 'user').map(text).at(-1);
  const release = gate.acquire();
  if (!release) return problem('客服正在忙，请稍后重试', 429, { 'Retry-After': '2' });

  const traceId = randomUUID();
  const signal = workSignal(req.signal, fault === 'timeout' ? 250 : 12_000);
  const stream = createUIMessageStream<SupportMessage>({
    async execute({ writer }) {
      const started = performance.now();
      let routeMs: number | undefined;
      let firstTextMs: number | undefined;
      let outcome = 'ok';
      let kind: string | undefined;
      const id = randomUUID();
      let open = false;
      const delta = (value: string) => {
        firstTextMs ??= Math.round(performance.now() - started);
        writer.write({ type: 'text-delta', id, delta: value });
      };
      try {
        writer.write({ type: 'start' });
        if (fault === 'timeout') await delay(3000, undefined, { signal });
        if (fault === 'model-error') throw new Error('simulated model failure');
        const result = await runSupport({ store: store(), actor, question, previous, signal, tools: mode === 'tools' });
        kind = result.kind;
        routeMs = Math.round(performance.now() - started);
        writer.write({ type: 'text-start', id });
        open = true;
        for await (const chunk of reply(result, question, signal)) {
          signal.throwIfAborted();
          delta(chunk);
          if (!process.env.SUPPORT_OPENAI_MODEL) await delay(25, undefined, { signal });
        }
        writer.write({ type: 'text-end', id });
        open = false;
        writer.write({ type: 'data-result', data: result });
      } catch {
        outcome = req.signal.aborted ? 'cancelled' : signal.aborted ? 'deadline' : 'failed';
        if (!req.signal.aborted) {
          if (!open) writer.write({ type: 'text-start', id });
          delta(`${open ? '\n\n上面的回答未完成。' : ''}${signal.aborted ? '本次处理超时。' : '本次处理失败。'}请重试或申请转人工。`);
          writer.write({ type: 'text-end', id });
        }
      } finally {
        release();
        console.info(JSON.stringify({ event: 'support.chat', traceId, mode, kind, outcome, routeMs, firstTextMs, durationMs: Math.round(performance.now() - started) }));
      }
    },
    onError: () => '客服暂不可用，请重试',
  });
  return createUIMessageStreamResponse({ stream, headers: { 'Cache-Control': 'no-store', 'X-Request-Id': traceId } });
}
