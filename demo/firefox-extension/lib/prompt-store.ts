/** The person's own version of the prompt Claude reads pages with, kept on this device; none means the default. */
import { browser } from "wxt/browser";
import { SYSTEM_PROMPT } from "./extract";

const KEY = "prompt";

export async function loadPrompt(): Promise<string> {
  const stored = (await browser.storage.local.get(KEY))[KEY];
  return typeof stored === "string" && stored.trim() !== "" ? stored : SYSTEM_PROMPT;
}

/** Stores it, or forgets it when it is the default again, so a later change to the default reaches the person. */
export async function savePrompt(prompt: string): Promise<void> {
  if (prompt.trim() === "" || prompt === SYSTEM_PROMPT) await browser.storage.local.remove(KEY);
  else await browser.storage.local.set({ [KEY]: prompt });
}
