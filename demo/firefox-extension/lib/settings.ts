/** The person's settings: their Anthropic key and their feed. Kept in this browser's extension storage, never synced. */

export interface Settings {
  /** An Anthropic API key, for the LLM call that reads the page. */
  anthropicKey: string;
  /** The publisher's own website: each update's `source`, and the feed's `homepage`. */
  website: string;
  /** The publisher's name, as the feed's `title`. */
  publisherName: string;
  /** Who to ask about the feed: its one contributor. */
  contactName: string;
  contactEmail: string;
  /** The feed's folder in the downloads folder's `civicpatch-feed/`, and the feed's `name`. */
  folder: string;
}

export const FIELDS = [
  "anthropicKey", "website", "publisherName", "contactName", "contactEmail", "folder",
] as const satisfies readonly (keyof Settings)[];

export const EMPTY: Settings = Object.fromEntries(FIELDS.map((field) => [field, ""])) as unknown as Settings;

/** Settings from whatever storage holds: missing or wrong-typed fields read as empty. */
export function parseSettings(raw: unknown): Settings {
  const record = typeof raw === "object" && raw !== null ? (raw as Record<string, unknown>) : {};
  const text = (value: unknown): string => (typeof value === "string" ? value.trim() : "");
  return Object.fromEntries(FIELDS.map((field) => [field, text(record[field])])) as unknown as Settings;
}

export type SettingProblem =
  | "missing"
  | "not-an-anthropic-key"
  | "not-a-web-address"
  | "not-an-email"
  | "not-a-folder-name";

function isWebAddress(value: string): boolean {
  try {
    return ["http:", "https:"].includes(new URL(value).protocol);
  } catch {
    return false;
  }
}

// The folder is also the Data Package `name`, which the standard limits to these characters; starting with a letter
// or digit also keeps `.` and `..` out of the download path.
const FOLDER = /^[a-z0-9][a-z0-9._-]*$/;

/** What is wrong with each setting, if anything. Every setting is needed. */
export function problems(settings: Settings): Partial<Record<keyof Settings, SettingProblem>> {
  const checks: Record<keyof Settings, [ok: (value: string) => boolean, problem: SettingProblem] | null> = {
    anthropicKey: [(v) => v.startsWith("sk-ant-"), "not-an-anthropic-key"],
    website: [isWebAddress, "not-a-web-address"],
    publisherName: null,
    contactName: null,
    contactEmail: [(v) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v), "not-an-email"],
    folder: [(v) => FOLDER.test(v), "not-a-folder-name"],
  };
  const found: Partial<Record<keyof Settings, SettingProblem>> = {};
  for (const field of FIELDS) {
    const value = settings[field];
    const check = checks[field];
    if (value === "") found[field] = "missing";
    else if (check && !check[0](value)) found[field] = check[1];
  }
  return found;
}
