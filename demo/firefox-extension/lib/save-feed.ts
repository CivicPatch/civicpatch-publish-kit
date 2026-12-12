/**
 * Saves an update to the person's feed in their downloads folder, for them to serve (README, "The browser
 * extension"). An extension can't read files back from disk, so the feed's `datapackage.json` is also kept in the
 * extension's storage, and that copy is what the next save adds to. Each update file is kept there too, with its
 * download's id, so it can be shown again and deleted.
 */
import { browser } from "wxt/browser";
import { addUpdate, DATAPACKAGE, feedPath, listedFiles, unlistFile, type Added, type FeedSettings } from "./feed";
import type { OrganizationRoster } from "./update";

const storageKey = (folder: string): string => `feed:${folder}`;
const fileKey = (folder: string, file: string): string => `feedfile:${folder}/${file}`;

/** An update file as saved: its text, and the download that wrote it. */
export interface KeptFile {
  jsonl: string;
  downloadId: number;
}

function isKept(value: unknown): value is KeptFile {
  return typeof value === "object" && value !== null
    && typeof (value as KeptFile).jsonl === "string" && typeof (value as KeptFile).downloadId === "number";
}

/** Resolves once Firefox has finished writing download `id`; rejects if it stopped. */
async function finished(id: number): Promise<void> {
  type Delta = Parameters<Parameters<typeof browser.downloads.onChanged.addListener>[0]>[0];
  let listener: ((delta: Delta) => void) | undefined;
  const done = new Promise<void>((resolve, reject) => {
    listener = (delta) => {
      if (delta.id !== id || delta.state === undefined) return;
      if (delta.state.current === "complete") resolve();
      if (delta.state.current === "interrupted") reject(new Error(delta.error?.current ?? "the download stopped"));
    };
    browser.downloads.onChanged.addListener(listener);
  });
  try {
    // It may have finished before the listener was added.
    const [item] = await browser.downloads.search({ id });
    if (item?.state === "complete") return;
    if (item?.state === "interrupted") throw new Error(item.error ?? "the download stopped");
    await done;
  } finally {
    browser.downloads.onChanged.removeListener(listener!);
  }
}

async function write(path: string, text: string, type: string): Promise<number> {
  const url = URL.createObjectURL(new Blob([text], { type }));
  try {
    // Never ask where to save: the file must land at this path for the feed to hold together.
    const id = await browser.downloads.download({ url, filename: path, conflictAction: "overwrite", saveAs: false });
    await finished(id);
    return id;
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function storedPackage(folder: string): Promise<string | null> {
  const key = storageKey(folder);
  const stored = (await browser.storage.local.get(key))[key];
  return typeof stored === "string" ? stored : null;
}

/** What saving would write, without writing: the update's file and the feed's datapackage.json after it. */
export async function previewFeed(feed: FeedSettings, update: OrganizationRoster): Promise<{ added: Added; current: string | null }> {
  const stored = await storedPackage(feed.folder);
  return { added: addUpdate(stored, feed, update), current: stored };
}

/** The feed's stored `datapackage.json`, and the files it lists, oldest first. */
export async function readFeed(folder: string): Promise<{ text: string | null; files: string[] | { reason: string } }> {
  const text = await storedPackage(folder);
  const files = listedFiles(text);
  return { text, files: Array.isArray(files) ? files : { reason: files.reason } };
}

/** An update file's saved text, or null for one saved before the extension kept copies. */
export async function readFeedFile(folder: string, file: string): Promise<KeptFile | null> {
  const key = fileKey(folder, file);
  const kept = (await browser.storage.local.get(key))[key];
  return isKept(kept) ? kept : null;
}

/**
 * Writes the update's file, then `datapackage.json`, then the stored copies: a save that fails part way leaves at
 * most a file nothing lists, never a list naming a file that isn't there.
 */
export async function saveToFeed(feed: FeedSettings, update: OrganizationRoster): Promise<Added> {
  const key = storageKey(feed.folder);
  const added = addUpdate(await storedPackage(feed.folder), feed, update);
  if (added.kind !== "add") return added;
  // octet-stream, so Firefox keeps the .jsonl name instead of guessing an extension from the type.
  const downloadId = await write(feedPath(feed.folder, added.file), added.jsonl, "application/octet-stream");
  await write(feedPath(feed.folder, DATAPACKAGE), added.datapackage, "application/json");
  await browser.storage.local.set({ [key]: added.datapackage, [fileKey(feed.folder, added.file)]: { jsonl: added.jsonl, downloadId } satisfies KeptFile });
  return added;
}

export type Deleted =
  | { kind: "deleted" }
  | { kind: "unlisted-only" }
  | { kind: "unreadable"; reason: string };

/**
 * Takes `file` out of the feed: `datapackage.json` first, so a delete that fails part way leaves at most a file
 * nothing lists, then the file in Downloads. "unlisted-only" means the file itself couldn't be found to delete:
 * saved before the extension kept download ids, or already moved or deleted by hand.
 */
export async function deleteFromFeed(folder: string, file: string): Promise<Deleted> {
  const stored = await storedPackage(folder);
  if (stored === null) return { kind: "unreadable", reason: `there is no stored ${DATAPACKAGE}` };
  const unlisted = unlistFile(stored, file);
  if (unlisted.kind === "unreadable") return unlisted;
  if (unlisted.kind === "unlisted") {
    await write(feedPath(folder, DATAPACKAGE), unlisted.text, "application/json");
    await browser.storage.local.set({ [storageKey(folder)]: unlisted.text });
  }
  const kept = await readFeedFile(folder, file);
  await browser.storage.local.remove(fileKey(folder, file));
  if (kept === null) return { kind: "unlisted-only" };
  try {
    await browser.downloads.removeFile(kept.downloadId);
    await browser.downloads.erase({ id: kept.downloadId });
    return { kind: "deleted" };
  } catch {
    return { kind: "unlisted-only" };
  }
}
