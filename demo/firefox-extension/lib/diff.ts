/**
 * This read against the last update saved for the same place and page: who is new, which fields changed (with the
 * old value), and who is gone. A roster update removes whoever it leaves out, so "gone" is what this update ends.
 */
import { cardRows, type CardRow } from "./cards";
import type { UpdateRecord } from "./extract";

export type Status = "new" | "changed" | "same";

export interface Compared {
  status: Status;
  /** Field to its value last time, for each field that changed. */
  before: Partial<Record<CardRow["field"], string>>;
}

export interface Diff {
  /** One per record of this read, in its order. */
  records: Compared[];
  gone: UpdateRecord[];
}

const fold = (text: string): string => text.trim().toLowerCase().replace(/\s+/g, " ");

/** Matches each record to one from last time: same name and office first, then the same name alone. */
export function diffRecords(previous: readonly UpdateRecord[], current: readonly UpdateRecord[]): Diff {
  const unmatched = new Set(previous.map((_, i) => i));
  const take = (test: (p: UpdateRecord) => boolean): UpdateRecord | undefined => {
    for (const i of unmatched) {
      if (test(previous[i]!)) {
        unmatched.delete(i);
        return previous[i];
      }
    }
    return undefined;
  };
  const exact = current.map((r) => take((p) => fold(p.name) === fold(r.name) && fold(p.label) === fold(r.label)));
  const matched = current.map((r, i) => exact[i] ?? take((p) => fold(p.name) === fold(r.name)));
  const records = current.map((record, i): Compared => {
    const last = matched[i];
    if (last === undefined) return { status: "new", before: {} };
    const was = new Map(cardRows(last).map((row) => [row.field, row.value]));
    const before: Compared["before"] = {};
    for (const row of cardRows(record)) {
      const old = was.get(row.field)!;
      if (old !== row.value) before[row.field] = old;
    }
    return { status: Object.keys(before).length > 0 ? "changed" : "same", before };
  });
  return { records, gone: [...unmatched].sort((a, b) => a - b).map((i) => previous[i]!) };
}
