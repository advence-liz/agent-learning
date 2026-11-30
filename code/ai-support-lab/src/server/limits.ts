export class WorkGate {
  private active = 0;
  private readonly capacity: number;
  constructor(capacity: number) { this.capacity = capacity; }
  acquire() {
    if (this.active >= this.capacity) return null;
    this.active++;
    let released = false;
    return () => { if (!released) { released = true; this.active--; } };
  }
}
export const workSignal = (signal: AbortSignal, ms: number) => AbortSignal.any([signal, AbortSignal.timeout(ms)]);
