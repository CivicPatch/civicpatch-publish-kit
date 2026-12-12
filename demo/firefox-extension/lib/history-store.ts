/** The records last added to the feed for a place and page, kept on this device, to show what a new read changes. */
import { browser } from "wxt/browser";
import type { UpdateRecord } from "./extract";

export interface LastSaved {
  /** The saved update's time. */
  time: string;
  records: UpdateRecord[];
}

const key = (subject: string, pageUrl: string): string => `last:${subject} ${pageUrl}`;

export async function loadLast(subject: string, pageUrl: string): Promise<LastSaved | null> {
  const raw = (await browser.storage.local.get(key(subject, pageUrl)))[key(subject, pageUrl)];
  if (typeof raw !== "object" || raw === null) return null;
  const { time, records } = raw as Record<string, unknown>;
  // Written only by saveLast below, so a shape check is enough.
  return typeof time === "string" && Array.isArray(records) ? { time, records: records as UpdateRecord[] } : null;
}

export async function saveLast(subject: string, pageUrl: string, last: LastSaved): Promise<void> {
  await browser.storage.local.set({ [key(subject, pageUrl)]: last });
}
