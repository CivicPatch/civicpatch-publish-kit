/** What the person picked on a page: the element's HTML, made safe to carry, and where it came from. */

export interface Pick {
  /** The picked element's HTML, links absolute, scripts and styles removed. */
  html: string;
  url: string;
  title: string;
}

/** A Pick from storage or a message, or null when it isn't one. */
export function parsePick(raw: unknown): Pick | null {
  if (typeof raw !== "object" || raw === null) return null;
  const { html, url, title } = raw as Record<string, unknown>;
  if (typeof html !== "string" || typeof url !== "string" || typeof title !== "string" || html === "") return null;
  return { html, url, title };
}
