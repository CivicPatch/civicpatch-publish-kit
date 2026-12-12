import { followSystemTheme } from "@/lib/theme";
import { browser } from "wxt/browser";
import { problems } from "@/lib/settings";
import { loadSettings } from "@/lib/settings-store";
import { placePicker } from "@/lib/place-picker";
import { rememberPlace } from "@/lib/place-choice";

followSystemTheme(document);

const status = document.querySelector<HTMLParagraphElement>("#status")!;
const missing = Object.keys(problems(await loadSettings())).length;
status.textContent = missing === 0 ? "Settings are complete." : "Finish Settings before you send anything.";

// The place first, guessed from the tab's address; the review tab starts from what's chosen here.
const [active] = await browser.tabs.query({ active: true, currentWindow: true });
const pageUrl = active?.url ?? "";
const picker = placePicker(document.querySelector<HTMLElement>("#place-picker")!, (place) => void rememberPlace(pageUrl, place));
if (/^https?:/.test(pageUrl)) await picker.guess(pageUrl);

document.querySelector("#open-settings")!.addEventListener("click", () => void browser.runtime.openOptionsPage());

document.querySelector("#pick")!.addEventListener("click", async () => {
  const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
  if (tab?.id === undefined) return;
  try {
    await browser.scripting.executeScript({ target: { tabId: tab.id }, files: ["/content-scripts/picker.js"] });
    window.close();
  } catch {
    status.textContent = "This page can't be picked from (browser pages and add-on stores are off limits).";
  }
});
