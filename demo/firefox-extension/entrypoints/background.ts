import { browser } from "wxt/browser";
import { parseArea } from "@/lib/capture";
import { capturePicked } from "@/lib/firefox-capture";
import { parsePick } from "@/lib/pick";

export default defineBackground(() => {
  browser.runtime.onMessage.addListener(async (message: unknown, sender: { tab?: { id?: number } }) => {
    if (typeof message !== "object" || message === null || (message as { type?: unknown }).type !== "picked") return;
    const pick = parsePick((message as { pick?: unknown }).pick);
    if (pick === null) return;
    // A picture of what was picked, for the review page: before the review tab opens, while the page is as the
    // person saw it. Without one the review page shows no preview.
    const area = parseArea((message as { area?: unknown }).area);
    const tabId = sender.tab?.id;
    const preview = area !== null && tabId !== undefined ? await capturePicked(tabId, area) : null;
    // Session storage: the pick lives until the browser closes, and is never written to disk.
    await browser.storage.session.set({ pick, preview });
    await browser.tabs.create({ url: browser.runtime.getURL("/review.html") });
  });
});
