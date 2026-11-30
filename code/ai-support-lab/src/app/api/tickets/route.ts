import { NextResponse, type NextRequest } from 'next/server';
import { z } from 'zod';
import { actorOf, allowed, problem, readBody, store } from '../../../server/http.ts';
export const runtime = 'nodejs';
const schema = z.object({ intentId: z.uuid() });
export async function POST(req: NextRequest) {
  if (!allowed(req)) return problem('来源不允许', 403);
  const actor = actorOf(req);
  if (!actor) return problem('请先选择演示账号', 401);
  const parsed = schema.safeParse(await readBody(req, 1024).catch(() => null));
  if (!parsed.success) return problem('工单确认参数无效', 400);
  try {
    const ticket = store().confirm(actor, parsed.data.intentId);
    if (!ticket) return problem('找不到可确认的申请，或申请已过期', 404);
    return NextResponse.json(ticket, { headers: { 'Cache-Control': 'no-store' } });
  } catch {
    return problem('暂不能确认结果，请重试同一次确认', 503, { 'Retry-After': '2' });
  }
}
