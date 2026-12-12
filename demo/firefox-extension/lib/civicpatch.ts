/** The call to civicpatch: the place search. */
import { browser } from "wxt/browser";
import { parseSearch, searchUrl, type Place } from "./places";

const CIVICPATCH = "https://civicpatch.org/*";

/**
 * civicpatch's API only answers its own pages' cross-origin requests, so the extension needs host permission,
 * which Firefox asks the person for. Call this first thing in a click handler: the request needs the click.
 */
export async function allowCivicpatch(): Promise<boolean> {
  return (await browser.permissions.contains({ origins: [CIVICPATCH] })) || browser.permissions.request({ origins: [CIVICPATCH] });
}

/** Whether the person has already let the extension reach civicpatch.org, so a search needs no click. */
export async function mayReachCivicpatch(): Promise<boolean> {
  return browser.permissions.contains({ origins: [CIVICPATCH] });
}

export async function searchPlaces(query: string, state: string, signal?: AbortSignal): Promise<Place[]> {
  const response = await fetch(searchUrl(query, state), { headers: { Accept: "application/json" }, signal });
  if (!response.ok) throw new Error(`civicpatch's search answered ${response.status}`);
  return parseSearch(await response.json());
}
