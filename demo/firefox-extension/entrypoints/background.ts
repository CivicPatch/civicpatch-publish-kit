import { browser } from "wxt/browser";
import { parsePick } from "@/lib/pick";

export default defineBackground(() => {
  browser.runtime.onMessage.addListener(async (message: unknown) => {
    if (typeof message !== "object" || message === null || (message as { type?: unknown }).type !== "picked") return;
    const pick = parsePick((message as { pick?: unknown }).pick);
    if (pick === null) return;
    // Session storage: the pick lives until the browser closes, and is never written to disk.
    await browser.storage.session.set({ pick });
    await browser.tabs.create({ url: browser.runtime.getURL("/review.html") });
  });
});
