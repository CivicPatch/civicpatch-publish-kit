/**
 * What one official's card shows: every field of the record under its name in the update format, so what the
 * person checks is exactly what goes into the update (security review 2026-12-08, E1). `name` is the card's
 * heading; `source_url` is the same page for every record, so the page says it once.
 */
import type { UpdateRecord } from "./extract";

export const CARD_FIELDS = [
  "label", "other_names", "email", "phone", "url", "image", "start_date", "end_date",
] as const satisfies readonly (keyof UpdateRecord)[];

// Fails to compile when the record gains a field the cards don't show.
type Unshown = Exclude<keyof UpdateRecord, (typeof CARD_FIELDS)[number] | "name" | "source_url">;
const everyFieldShown: [Unshown] extends [never] ? true : never = true;
void everyFieldShown;

export const EMPTY = "—";

export interface CardRow {
  field: (typeof CARD_FIELDS)[number];
  value: string;
}

export function cardRows(record: UpdateRecord): CardRow[] {
  return CARD_FIELDS.map((field) => {
    const value = record[field];
    const text = Array.isArray(value) ? value.join(", ") : (value ?? "");
    return { field, value: text === "" ? EMPTY : text };
  });
}
