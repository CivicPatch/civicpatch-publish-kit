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

/**
 * The search's address: by name nationwide, or within one state, where an empty name lists the state's places
 * (more of them, since there's no name to narrow by).
 */
export function searchUrl(query: string, state = ""): string {
  const params: Record<string, string> = { q: query, limit: state && !query ? "25" : "8" };
  if (state) params.state = state;
  return `${SEARCH_URL}?${new URLSearchParams(params)}`;
}

// Words around a place's name in government web addresses: "www.ci.mukilteo.wa.us", "cityofyakima.com".
const HOST_NOISE = new Set(["www", "ci", "co", "city", "town", "gov", "us", "org", "com", "net", "info", "edu"]);
const NAME_PREFIX = /^(cityof|townof|villageof|countyof|ci-|co-)/;
const STATE_CODE = /^[a-z]{2}$/;

/**
 * A starting search from the page's address, before Claude has read anything: "https://www.seattle.gov/council"
 * -> "seattle". A guess the person can change; civicpatch-tools' domain lookup (pull-channel plan, 0d) will
 * replace it with an exact match.
 */
export function searchFromAddress(pageUrl: string): string {
  let host: string;
  try {
    host = new URL(pageUrl).hostname.toLowerCase();
  } catch {
    return "";
  }
  const parts = host.split(".").filter((part) => !HOST_NOISE.has(part));
  // A two-letter part is a state code ("wa" in ci.mukilteo.wa.us) once something longer is left.
  const named = parts.filter((part) => !STATE_CODE.test(part));
  const name = (named[0] ?? parts[0] ?? "").replace(NAME_PREFIX, "");
  return name.replace(/-/g, " ");
}
