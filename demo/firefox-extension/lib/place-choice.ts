/**
 * The place chosen in the popup, handed to the review tab: kept in session storage with the page it was chosen
 * on, and used only for a pick from that same page.
 */
import { browser } from "wxt/browser";
import type { Place } from "./places";

const KEY = "chosenPlace";

interface Choice {
  pageUrl: string;
  place: Place;
}

export async function rememberPlace(pageUrl: string, place: Place | null): Promise<void> {
  if (place === null) await browser.storage.session.remove(KEY);
  else await browser.storage.session.set({ [KEY]: { pageUrl, place } satisfies Choice });
}

/** The place chosen on `pageUrl`, if the popup chose one there. */
export async function placeFor(pageUrl: string): Promise<Place | null> {
  const choice = (await browser.storage.session.get(KEY))[KEY] as Choice | undefined;
  const place = choice?.pageUrl === pageUrl ? choice.place : undefined;
  return place && typeof place.ocdid === "string" && typeof place.name === "string" && typeof place.within === "string" ? place : null;
}
