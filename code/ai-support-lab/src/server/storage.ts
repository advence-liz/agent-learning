import { randomUUID } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';

export type Actor = 'lin' | 'qiao';
export type Order = { id: string; status: string; item: string };
export type Ticket = { id: string };

export class SupportStore {
  private readonly db: DatabaseSync;
  constructor(path: string) {
    this.db = new DatabaseSync(path);
    this.db.exec(`PRAGMA busy_timeout = 1000; PRAGMA journal_mode = WAL;
      CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, actor TEXT NOT NULL, status TEXT NOT NULL, item TEXT NOT NULL);
      INSERT OR IGNORE INTO orders VALUES ('SUP-1001','lin','已发货','旅行水杯'), ('SUP-2002','qiao','待发货','折叠收纳盒');
      CREATE TABLE IF NOT EXISTS handoffs (id TEXT PRIMARY KEY, actor TEXT NOT NULL, expires INTEGER NOT NULL, ticket TEXT UNIQUE);`);
  }
  order(actor: Actor, id: string) {
    return this.db.prepare('SELECT id, status, item FROM orders WHERE actor = ? AND id = ?').get(actor, id) as Order | undefined;
  }
  propose(actor: Actor) {
    const id = randomUUID();
    this.db.prepare('INSERT INTO handoffs (id, actor, expires) VALUES (?, ?, ?)').run(id, actor, Date.now() + 10 * 60_000);
    return id;
  }
  confirm(actor: Actor, id: string) {
    // A single atomic statement also returns the original ticket on retry.
    const row = this.db.prepare(`UPDATE handoffs SET ticket = COALESCE(ticket, ?)
      WHERE id = ? AND actor = ? AND (ticket IS NOT NULL OR expires > ?) RETURNING ticket AS id`)
      .get(`TK-${randomUUID()}`, id, actor, Date.now());
    return row ? row as Ticket : null;
  }
  ticketCount() { return Number(this.db.prepare('SELECT count(ticket) AS n FROM handoffs').get()?.n); }
  close() { this.db.close(); }
}
