/**
 * The Output step's file list, laid out like an editor's sidebar: `datapackage.json` first, then the update files
 * newest first.
 */
import { DATAPACKAGE } from "./feed";

/** added: saved in this tab. saved: from before. */
export type EntryStatus = "added" | "saved";

export interface Entry {
  file: string;
  kind: "package" | "update";
  status: EntryStatus;
}

/** `listed` is the update files `datapackage.json` lists, oldest first; `added` the files saved since this tab opened. */
export function feedEntries(listed: readonly string[], added: ReadonlySet<string>): Entry[] {
  return [
    { file: DATAPACKAGE, kind: "package", status: "saved" },
    ...[...listed].reverse().map((file): Entry => ({ file, kind: "update", status: added.has(file) ? "added" : "saved" })),
  ];
}
