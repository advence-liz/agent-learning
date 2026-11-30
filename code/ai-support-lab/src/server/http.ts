import { mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { NextRequest, NextResponse } from 'next/server';
import { SupportStore } from './storage.ts';
import { cookieName, verifySession } from './session.ts';

const scope = globalThis as typeof globalThis & { supportStore?: SupportStore };
export function store() {
  const path = resolve(process.env.SUPPORT_DB_PATH || '.data/support.db');
  if (!scope.supportStore) {
    mkdirSync(dirname(path), { recursive: true });
    scope.supportStore = new SupportStore(path);
  }
  return scope.supportStore;
}
export const actorOf = (req: NextRequest) => verifySession(req.cookies.get(cookieName)?.value);
export const problem = (error: string, status: number, headers?: HeadersInit) => NextResponse.json({ error }, { status, headers });
export function allowed(req: NextRequest) {
  const site = req.headers.get('sec-fetch-site');
  if (site === 'cross-site' || site === 'same-site') return false;
  const origin = req.headers.get('origin');
  if (!origin) return true; // non-browser clients still need a valid session
  const configured = process.env.SUPPORT_ORIGIN;
  if (configured) return origin === configured;
  // Next may construct nextUrl using the bind hostname rather than the browser URL.
  return origin === req.nextUrl.origin || (site === 'same-origin' && URL.canParse(origin)
    && new URL(origin).host === req.headers.get('host'));
}
export async function readBody(req: Request, limit = 32_768): Promise<unknown> {
  if (req.headers.get('content-type')?.split(';')[0] !== 'application/json') throw new Error('expected JSON');
  const reader = req.body?.getReader();
  if (!reader) throw new Error('missing body');
  const decoder = new TextDecoder();
  let length = 0;
  let text = '';
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      length += value.byteLength;
      if (length > limit) { void reader.cancel().catch(() => {}); throw new Error('body too large'); }
      text += decoder.decode(value, { stream: true });
    }
    return JSON.parse(text + decoder.decode()) as unknown;
  } finally { reader.releaseLock(); }
}
