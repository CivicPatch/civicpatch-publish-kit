/**
 * Saves an update to the person's feed in their downloads folder, for them to serve (README, "The browser
 * extension"). An extension can't read files back from disk, so the feed's `datapackage.json` is also kept in the
 * extension's storage, and that copy is what the next save adds to.
 */
import { browser } from "wxt/browser";
import { addUpdate, DATAPACKAGE, feedPath, type Added, type FeedSettings } from "./feed";
import type { OrganizationRoster } from "./update";

const storageKey = (folder: string): string => `feed:${folder}`;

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

async function write(path: string, text: string, type: string): Promise<void> {
  const url = URL.createObjectURL(new Blob([text], { type }));
  try {
    // Never ask where to save: the file must land at this path for the feed to hold together.
    await finished(await browser.downloads.download({ url, filename: path, conflictAction: "overwrite", saveAs: false }));
  } finally {
    URL.revokeObjectURL(url);
  }
}

/**
 * Writes the update's file, then `datapackage.json`, then the stored copy: a save that fails part way leaves at
 * most a file nothing lists, never a list naming a file that isn't there.
 */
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

export async function saveToFeed(feed: FeedSettings, update: OrganizationRoster): Promise<Added> {
  const key = storageKey(feed.folder);
  const added = addUpdate(await storedPackage(feed.folder), feed, update);
  if (added.kind !== "add") return added;
  // octet-stream, so Firefox keeps the .jsonl name instead of guessing an extension from the type.
  await write(feedPath(feed.folder, added.file), added.jsonl, "application/octet-stream");
  await write(feedPath(feed.folder, DATAPACKAGE), added.datapackage, "application/json");
  await browser.storage.local.set({ [key]: added.datapackage });
  return added;
}
