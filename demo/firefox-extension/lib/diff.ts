/**
 * This read against the last update saved for the same place and page, field by field: "+" a value only now, "-"
 * one only before, "~" one that changed. A person is the same person when the name is exactly the same; two records
 * with one name pair up in order.
 */
import { cardRows, EMPTY, type CardRow } from "./cards";
import type { UpdateRecord } from "./extract";

/** "+" only now, "-" only previous, "~" changed, " " the same. */
export type Mark = "+" | "-" | "~" | " ";

export interface FieldLine {
  field: CardRow["field"];
  mark: Mark;
  /** The value now; for "-", the previous one. */
  value: string;
  /** For "~", the value before. */
  previous?: string;
}

export interface PersonDiff {
  name: string;
  mark: Mark;
  lines: FieldLine[];
}

export interface Diff {
  /** One per record of this read, in its order. */
  records: PersonDiff[];
  /** Records from last time with no record of the same name now. */
  gone: PersonDiff[];
}

/** Every field marked `mark`; an empty one stays unmarked, since there's nothing on either side. */
function whole(record: UpdateRecord, mark: Mark): PersonDiff {
  return { name: record.name, mark, lines: cardRows(record).map((row) => ({ ...row, mark: row.value === EMPTY ? " " : mark })) };
}

function between(previous: UpdateRecord, now: UpdateRecord): PersonDiff {
  const was = new Map(cardRows(previous).map((row) => [row.field, row.value]));
  const lines = cardRows(now).map((row): FieldLine => {
    const old = was.get(row.field)!;
    if (old === row.value) return { ...row, mark: " " };
    if (old === EMPTY) return { ...row, mark: "+" };
    if (row.value === EMPTY) return { field: row.field, mark: "-", value: old };
    return { ...row, mark: "~", previous: old };
  });
  return { name: now.name, mark: " ", lines };
}

export function diffRecords(previous: readonly UpdateRecord[], current: readonly UpdateRecord[]): Diff {
  const unmatched = previous.map((_, i) => i);
  const records = current.map((record) => {
    const at = unmatched.findIndex((i) => previous[i]!.name === record.name);
    if (at === -1) return whole(record, "+");
    const [i] = unmatched.splice(at, 1);
    return between(previous[i!]!, record);
  });
  return { records, gone: unmatched.map((i) => whole(previous[i]!, "-")) };
}
