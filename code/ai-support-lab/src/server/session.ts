import { createHmac, randomBytes, timingSafeEqual } from 'node:crypto';
import type { Actor } from './storage.ts';
const scope = globalThis as typeof globalThis & { supportDemoKey?: string };
const key = process.env.SUPPORT_SESSION_SECRET || (scope.supportDemoKey ??= randomBytes(32).toString('hex'));
export const cookieName = 'support_demo';
const mac = (body: string) => createHmac('sha256', key).update(body).digest('base64url');
export function signSession(actor: Actor) {
  const body = `${actor}.${Date.now() + 3_600_000}`;
  return `${body}.${mac(body)}`;
}
export function verifySession(value?: string): Actor | null {
  const [actor, expiry, signature, extra] = value?.split('.') ?? [];
  if (extra !== undefined || (actor !== 'lin' && actor !== 'qiao') || !/^\d{13}$/.test(expiry ?? '') || Number(expiry) <= Date.now() || !signature) return null;
  const expected = Buffer.from(mac(`${actor}.${expiry}`));
  const received = Buffer.from(signature);
  return received.length === expected.length && timingSafeEqual(received, expected) ? actor : null;
}
