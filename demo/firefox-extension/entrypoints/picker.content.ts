import { browser } from "wxt/browser";
import { startPicker } from "@/lib/picker";
import { captureArea } from "@/lib/capture";
import { snapshot } from "@/lib/snapshot";
import type { Pick } from "@/lib/pick";

// Injected only when the person clicks "Pick officials" (activeTab), never on page load.
export default defineContentScript({
  registration: "runtime",
  matches: [],
  async main() {
    const picked = await startPicker(document);
    if (picked === null) return;
    const pick: Pick = { html: snapshot(picked, location.href), url: location.href, title: document.title };
    // Two frames, so the picker's outline is off the screen before the background screenshots the element.
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
    const area = captureArea(picked.getBoundingClientRect(), { x: window.scrollX, y: window.scrollY });
    await browser.runtime.sendMessage({ type: "picked", pick, area });
  },
});
