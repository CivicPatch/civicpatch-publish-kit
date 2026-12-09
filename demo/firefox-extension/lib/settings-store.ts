/** Reads and writes the settings in the extension's local storage: kept on this device, never synced. */
import { browser } from "wxt/browser";
import { FIELDS, parseSettings, type Settings } from "./settings";

export async function loadSettings(): Promise<Settings> {
  return parseSettings(await browser.storage.local.get([...FIELDS]));
}

export async function saveSettings(settings: Settings): Promise<void> {
  await browser.storage.local.set({ ...settings });
}
