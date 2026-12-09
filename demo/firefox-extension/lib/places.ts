/** Finding the place an update is about, through civicpatch's public jurisdiction search. */

export const SEARCH_URL = "https://civicpatch.org/api/v1/jurisdictions/search";

export interface Place {
  ocdid: string;
  name: string;
  /** Where it sits, e.g. "King County, Washington", so two Springfields can be told apart. */
  within: string;
}

/** The search's JSON as places; anything else as none. */
export function parseSearch(raw: unknown): Place[] {
  const data = typeof raw === "object" && raw !== null ? (raw as { data?: unknown }).data : undefined;
  if (!Array.isArray(data)) return [];
  return data.flatMap((item: unknown) => {
    if (typeof item !== "object" || item === null) return [];
    const { jurisdiction_ocdid, name, display_name, parent_names } = item as Record<string, unknown>;
    if (typeof jurisdiction_ocdid !== "string" || !jurisdiction_ocdid.startsWith("ocd-jurisdiction/")) return [];
    const label = typeof display_name === "string" && display_name ? display_name : typeof name === "string" ? name : jurisdiction_ocdid;
    const parents = Array.isArray(parent_names) ? parent_names.filter((p): p is string => typeof p === "string") : [];
    return [{ ocdid: jurisdiction_ocdid, name: label, within: parents.join(", ") }];
  });
}

const BODY_WORDS = /\b(city|town|village|county|council|commission|board|of|the|supervisors|commissioners|aldermen|selectboard|members?)\b/gi;

/** A starting search from the organization's name: "Yakima City Council" -> "Yakima". The person still picks the place. */
export function searchFromOrganization(label: string): string {
  return label.replace(BODY_WORDS, " ").replace(/\s+/g, " ").trim();
}

export function searchUrl(query: string): string {
  return `${SEARCH_URL}?${new URLSearchParams({ q: query, limit: "8" })}`;
}
