import { NextResponse, type NextRequest } from 'next/server';
import { z } from 'zod';
import { allowed, problem, readBody } from '../../../server/http.ts';
import { cookieName, signSession } from '../../../server/session.ts';
export const runtime = 'nodejs';
const schema = z.object({ actor: z.enum(['lin', 'qiao']) });
export async function POST(req: NextRequest) {
  if (!allowed(req)) return problem('来源不允许', 403);
  const parsed = schema.safeParse(await readBody(req, 1024).catch(() => null));
  if (!parsed.success) return problem('演示账号无效', 400);
  const response = NextResponse.json({ actor: parsed.data.actor }, { headers: { 'Cache-Control': 'no-store' } });
  response.cookies.set(cookieName, signSession(parsed.data.actor), { httpOnly: true, sameSite: 'strict', secure: req.nextUrl.protocol === 'https:' || process.env.SUPPORT_ORIGIN?.startsWith('https:') === true, path: '/', maxAge: 3600 });
  return response;
}
