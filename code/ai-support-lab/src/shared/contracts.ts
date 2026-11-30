import type { UIMessage } from 'ai';
import type { Order } from '../server/storage.ts';

export type Source = { id: string; title: string; version: string; text: string };
export type SupportResult =
  | { kind: 'policy'; sources: Source[] }
  | { kind: 'order'; order: Order }
  | { kind: 'handoff'; intentId: string }
  | { kind: 'unknown' | 'order-unavailable' | 'order-required' };
export type SupportMessage = UIMessage<unknown, { result: SupportResult }>;
