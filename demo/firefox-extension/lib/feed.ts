/**
 * A publisher's feed, as the working document's section 3 defines it: a `datapackage.json` whose `updates`
 * resource lists JSONL files oldest first, and a new file for each new batch of updates. The extension writes
 * it into the person's downloads, under `FEED_FOLDER`, for them to serve (lib/save-feed.ts).
 */
import type { Settings } from "./settings";
import type { OrganizationRoster } from "./update";

export const DATAPACKAGE = "datapackage.json";

/** The feed's folder inside the person's downloads folder; each publisher folder sits under it. */
export const FEED_FOLDER = "civicpatch-feed";

/** Where a feed file goes, relative to the downloads folder. */
export function feedPath(folder: string, file: string): string {
  return `${FEED_FOLDER}/${folder}/${file}`;
}

export interface Contributor {
  title: string;
  email: string;
  organization: string;
}

export interface UpdatesResource {
  name: "updates";
  format: "jsonl";
  path: string[];
  [other: string]: unknown;
}

/** The fields civicpatch reads. Anything else a publisher put in their file is kept as it is. */
export interface DataPackage {
  name: string;
  title: string;
  description: string;
  homepage: string;
  contributors: Contributor[];
  resources: UpdatesResource[];
  [other: string]: unknown;
}

export type FeedSettings = Pick<Settings, "folder" | "publisherName" | "website" | "contactName" | "contactEmail">;

/** The new file's name, inside the publisher's folder: the day it was built, then the update's id, so it never collides. */
export function updateFileName(update: OrganizationRoster): string {
  return `${update.time.slice(0, 10)}-${update.id}.jsonl`;
}

/** One update on each line, and a final newline. */
export function toJsonl(updates: OrganizationRoster[]): string {
  return updates.map((update) => JSON.stringify(update) + "\n").join("");
}

/** The publisher's first `datapackage.json`, listing no files yet. */
export function newDataPackage(feed: FeedSettings): DataPackage {
  return {
    name: feed.folder,
    title: feed.publisherName,
    description: `Roster updates from ${feed.publisherName}, for civicpatch.`,
    homepage: feed.website,
    contributors: [{ title: feed.contactName, email: feed.contactEmail, organization: feed.publisherName }],
    resources: [{ name: "updates", format: "jsonl", path: [] }],
  };
}

export type Listed =
  | { kind: "listed"; text: string }
  | { kind: "already-listed" }
  | { kind: "unreadable"; reason: string };

/**
 * The feed's `datapackage.json` text with `file` added to the end of the `updates` path: rule 2 of the feed.
 * `existing` is the file's current text, or null when the publisher has none yet.
 */
export function listFile(existing: string | null, feed: FeedSettings, file: string): Listed {
  let parsed: unknown = newDataPackage(feed);
  if (existing !== null) {
    try {
      parsed = JSON.parse(existing);
    } catch {
      return { kind: "unreadable", reason: `${DATAPACKAGE} isn't valid JSON` };
    }
  }
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    return { kind: "unreadable", reason: `${DATAPACKAGE} isn't a JSON object` };
  }
  const pkg = parsed as Record<string, unknown>;
  const resources = Array.isArray(pkg.resources) ? (pkg.resources as unknown[]) : [];
  const index = resources.findIndex((r) => typeof r === "object" && r !== null && (r as { name?: unknown }).name === "updates");
  if (index === -1) return { kind: "unreadable", reason: `${DATAPACKAGE} has no resource named "updates"` };
  const resource = resources[index] as Record<string, unknown>;
  // A Data Package path is one string or a list of them.
  const path = typeof resource.path === "string" ? [resource.path] : Array.isArray(resource.path) ? resource.path : [];
  if (!path.every((p): p is string => typeof p === "string")) {
    return { kind: "unreadable", reason: `the "updates" path in ${DATAPACKAGE} lists something that isn't a file name` };
  }
  if (path.includes(file)) return { kind: "already-listed" };
  const next = { ...pkg, resources: resources.map((r, i) => (i === index ? { ...resource, path: [...path, file] } : r)) };
  return { kind: "listed", text: JSON.stringify(next, null, 2) + "\n" };
}

export type Added =
  | { kind: "add"; file: string; jsonl: string; datapackage: string }
  | { kind: "already-listed"; file: string }
  | { kind: "unreadable"; reason: string };

/**
 * What saving `update` to the feed writes: its JSONL file, and `datapackage.json` listing it last. `stored` is the
 * feed's current `datapackage.json` text, or null before the first save.
 */
export function addUpdate(stored: string | null, feed: FeedSettings, update: OrganizationRoster): Added {
  const file = updateFileName(update);
  const listed = listFile(stored, feed, file);
  if (listed.kind === "already-listed") return { kind: "already-listed", file };
  if (listed.kind === "unreadable") return listed;
  return { kind: "add", file, jsonl: toJsonl([update]), datapackage: listed.text };
}
