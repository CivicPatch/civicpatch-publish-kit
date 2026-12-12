/**
 * The Output step's file list, laid out like an editor's sidebar: `datapackage.json` first, then the update files
 * newest first, with the one being built on top.
 */
import { DATAPACKAGE } from "./feed";

/** pending: built, not saved yet. added: saved in this tab. saved: from before. */
export type EntryStatus = "pending" | "added" | "modified" | "saved";

export interface Entry {
  file: string;
  kind: "package" | "update";
  status: EntryStatus;
}

/**
 * `listed` is the update files `datapackage.json` lists, oldest first; `pending` the file being built, if it isn't
 * listed yet; `added` the files saved since this tab opened.
 */
export function feedEntries(listed: readonly string[], pending: string | null, added: ReadonlySet<string>): Entry[] {
  const updates = [...listed].reverse().map((file): Entry => ({ file, kind: "update", status: added.has(file) ? "added" : "saved" }));
  const fresh = pending !== null && !listed.includes(pending);
  return [
    { file: DATAPACKAGE, kind: "package", status: fresh ? "modified" : "saved" },
    ...(fresh ? [{ file: pending, kind: "update", status: "pending" } satisfies Entry] : []),
    ...updates,
  ];
}
