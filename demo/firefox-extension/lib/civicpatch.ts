/** The calls to civicpatch (or the simulator standing in for it): the place search, and sending an update. */
import { browser } from "wxt/browser";
import { parseSearch, searchUrl, type Place } from "./places";
import { updateRequest } from "./send-request";

const CIVICPATCH = "https://civicpatch.org/*";

/**
 * civicpatch's API only answers its own pages' cross-origin requests, so the extension needs host permission,
 * which Firefox asks the person for. Call this first thing in a click handler: the request needs the click.
 */
export async function allowCivicpatch(): Promise<boolean> {
  return (await browser.permissions.contains({ origins: [CIVICPATCH] })) || browser.permissions.request({ origins: [CIVICPATCH] });
}

export async function searchPlaces(query: string): Promise<Place[]> {
  const response = await fetch(searchUrl(query), { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`civicpatch's search answered ${response.status}`);
  return parseSearch(await response.json());
}

export interface SendResult {
  status: number;
  body: string;
}

export async function sendUpdate(endpoint: string, key: string, update: unknown): Promise<SendResult> {
  const response = await fetch(endpoint, updateRequest(key, update));
  return { status: response.status, body: await response.text() };
}
