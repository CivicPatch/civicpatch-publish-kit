/**
 * Firefox's `tabs.captureTab`, which takes an area of the page (`rect`) even where it is scrolled out of view.
 * The browser types are Chrome's, which have neither, so its shape is declared here, once.
 */
import { browser } from "wxt/browser";
import type { Area } from "./capture";

interface FirefoxTabs {
  captureTab(tabId: number, options: { format: "jpeg"; quality: number; rect: Area }): Promise<string>;
}

/** A JPEG data URL of that area of the tab, or null when Firefox won't capture it; the preview is optional. */
export async function capturePicked(tabId: number, area: Area): Promise<string | null> {
  try {
    const url = await (browser.tabs as unknown as FirefoxTabs).captureTab(tabId, { format: "jpeg", quality: 80, rect: area });
    return url.startsWith("data:image/jpeg") ? url : null;
  } catch {
    return null;
  }
}
