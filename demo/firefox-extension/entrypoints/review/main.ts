import { followSystemTheme } from "@/lib/theme";
import { browser } from "wxt/browser";
import { cardRows } from "@/lib/cards";
import { extract, MODEL } from "@/lib/claude";
import { allowCivicpatch, mayReachCivicpatch, searchPlaces } from "@/lib/civicpatch";
import { toRecords, type UpdateRecord } from "@/lib/extract";
import { toMarkdown } from "@/lib/markdown";
import { previewDocument } from "@/lib/preview";
import { parsePick, type Pick } from "@/lib/pick";
import { searchFromAddress, searchFromOrganization, type Place } from "@/lib/places";
import { feedPath } from "@/lib/feed";
import { saveToFeed } from "@/lib/save-feed";
import { problems } from "@/lib/settings";
import { loadSettings } from "@/lib/settings-store";
import { buildRoster } from "@/lib/update";
import { checkUpdate } from "@/lib/validate";

followSystemTheme(document);

const $ = <T extends HTMLElement>(selector: string): T => document.querySelector<T>(selector)!;
const say = (selector: string, text: string, problem = false): void => {
  const node = $(selector);
  node.textContent = text;
  node.classList.toggle("problem", problem);
};

let records: UpdateRecord[] = [];
let model = MODEL;
let place: Place | null = null;

const pick = parsePick((await browser.storage.session.get("pick")).pick);
const markdown = pick ? toMarkdown(pick.html) : "";
if (pick === null) {
  $("#source").textContent = "Nothing picked yet: open a council page, click the extension, then Pick officials.";
  $<HTMLButtonElement>("#read").disabled = true;
} else {
  const link = Object.assign(document.createElement("a"), { href: pick.url, textContent: pick.title || pick.url });
  $("#source").append("From ", link, ".");
  $("#markdown").textContent = markdown;
  $("#source-url").textContent = pick.url;
  // In a frame sandboxed with nothing allowed: the page's HTML never runs with the extension's access.
  $<HTMLIFrameElement>("#rendered").srcdoc = previewDocument(pick.html, pick.url);
}

function choose(p: Place, how: string): void {
  place = p;
  say("#place-status", `${p.name}${p.within ? ` (${p.within})` : ""}, ${how}. Not right? Pick another or search again.`);
}

/** Searches civicpatch's places and lists them; one match is chosen at once, the person can still change it. */
async function findPlaces(query: string, auto: boolean): Promise<void> {
  if (query === "") return;
  place = null;
  $<HTMLInputElement>("#place-query").value = query;
  say("#place-status", `Searching for "${query}"…`);
  try {
    const found = await searchPlaces(query);
    const options = found.map((p) => {
      const label = document.createElement("label");
      const radio = Object.assign(document.createElement("input"), { type: "radio", name: "place" });
      radio.addEventListener("change", () => choose(p, "picked by you"));
      label.append(radio, ` ${p.name}`, p.within ? ` (${p.within})` : "");
      return { label, radio };
    });
    $("#place-options").replaceChildren(...options.map((o) => o.label));
    $("#places").hidden = found.length === 0;
    if (found.length === 1) {
      options[0]!.radio.checked = true;
      choose(found[0]!, auto ? "found from the page's address" : "the only match");
    } else if (found.length === 0) {
      say("#place-status", `No place matches "${query}". Search with another name.`, !auto);
    } else {
      say("#place-status", `${found.length} places match "${query}". Pick one.`);
    }
  } catch (error) {
    say("#place-status", `The search failed: ${(error as Error).message}`, true);
  }
}

// Guess the place from the page's address straight away, if Firefox already lets the extension reach civicpatch.org;
// otherwise the first search waits for a click, which is what Firefox asks permission from.
if (pick !== null) {
  const guess = searchFromAddress(pick.url);
  $<HTMLInputElement>("#place-query").value = guess;
  if (await mayReachCivicpatch()) void findPlaces(guess, true);
  else say("#place-status", "Press Search to find the place. Firefox asks once to let the extension reach civicpatch.org.");
}

function card(record: UpdateRecord, index: number): HTMLLIElement {
  const item = document.createElement("li");
  item.className = "card";
  const header = document.createElement("div");
  header.className = "card-head";
  const name = Object.assign(document.createElement("h4"), { textContent: record.name });
  const remove = Object.assign(document.createElement("button"), { type: "button", textContent: "Remove" });
  remove.setAttribute("aria-label", `Remove ${record.name}, ${record.label}`);
  remove.addEventListener("click", () => {
    records = records.filter((_, i) => i !== index);
    renderRecords();
  });
  // The photo itself, as well as its link below: an image is easier to check by eye. toRecords keeps only
  // http(s) links.
  if (record.image) {
    const photo = Object.assign(document.createElement("img"), { src: record.image, alt: `Photo of ${record.name}`, loading: "lazy" });
    photo.referrerPolicy = "no-referrer";
    photo.className = "photo";
    header.prepend(photo);
  }
  header.append(name, remove);
  // Every field as plain text, links included: what the person sees is all that goes into the update
  // (security review 2026-12-08, E1).
  const fields = document.createElement("dl");
  for (const row of cardRows(record)) {
    const term = Object.assign(document.createElement("dt"), { textContent: row.field });
    const value = Object.assign(document.createElement("dd"), { textContent: row.value });
    fields.append(term, value);
  }
  item.append(header, fields);
  return item;
}

function renderRecords(): void {
  $("#officials").replaceChildren(...records.map(card));
  $("#update-details").hidden = true;
  say("#read-status", `${records.length} officials.`);
}

$("#read").addEventListener("click", async () => {
  if (pick === null) return;
  const settings = await loadSettings();
  if (problems(settings).anthropicKey) return say("#read-status", "Add your Anthropic key in Settings first.", true);
  $<HTMLButtonElement>("#read").disabled = true;
  say("#read-status", "Reading with Claude. This can take a minute…");
  const outcome = await extract(settings.anthropicKey, pick as Pick, markdown);
  $<HTMLButtonElement>("#read").disabled = false;
  if (outcome.kind !== "ok") return say("#read-status", outcome.kind === "refused" ? `Claude declined: ${outcome.explanation}` : outcome.message, true);
  records = toRecords(outcome.extraction, pick.url);
  model = outcome.model;
  renderRecords();
  $<HTMLInputElement>("#organization").value = outcome.extraction.organization_label;
  // No place yet: try again with the organization's name, which is often clearer than the address.
  if (place === null && (await mayReachCivicpatch())) void findPlaces(searchFromOrganization(outcome.extraction.organization_label), false);
  $("#folder").textContent = feedPath(settings.folder, "");
  $("#check-section").hidden = false;
  $("#save-section").hidden = false;
});

$("#place-search").addEventListener("submit", async (event) => {
  event.preventDefault();
  // The permission request must come straight from the click, before any other await.
  if (!(await allowCivicpatch())) return say("#place-status", "Searching needs permission to reach civicpatch.org.", true);
  await findPlaces($<HTMLInputElement>("#place-query").value.trim(), false);
});

// Builds the update from what's on the page now, checks it, and saves it: one step for the person.
$("#save").addEventListener("click", async () => {
  const settings = await loadSettings();
  const organizationLabel = $<HTMLInputElement>("#organization").value.trim();
  const found = problems(settings);
  const missing = [
    records.length === 0 && "at least one official",
    organizationLabel === "" && "the organization_label",
    place === null && "the place",
    found.website && "your website, in Settings",
    (found.folder || found.publisherName || found.contactName || found.contactEmail) && "your feed's settings",
  ].filter(Boolean);
  if (missing.length > 0) return say("#save-status", `Still needed: ${missing.join(", ")}.`, true);
  const human = $<HTMLInputElement>("#human").checked;
  const update = await buildRoster({
    source: settings.website, subject: place!.ocdid, organizationLabel, records, time: new Date(),
    agent: human ? { type: "human" } : { type: "bot", model },
  });
  $("#update").textContent = JSON.stringify(update, null, 2);
  $("#update-details").hidden = false;
  const wrong = checkUpdate(update);
  if (wrong.length > 0) return say("#save-status", `Nothing saved: it doesn't pass civicpatch's schema: ${wrong.join("; ")}`, true);
  $<HTMLButtonElement>("#save").disabled = true;
  say("#save-status", "Saving…");
  try {
    const outcome = await saveToFeed(settings, update);
    if (outcome.kind === "add") say("#save-status", `Saved as ${feedPath(settings.folder, outcome.file)}, and listed in its datapackage.json.`);
    else if (outcome.kind === "already-listed") say("#save-status", `This update is already in your feed, as ${outcome.file}.`);
    else say("#save-status", `Nothing saved: the feed's stored datapackage.json can't be added to (${outcome.reason}).`, true);
  } catch (error) {
    say("#save-status", `Couldn't save it: ${(error as Error).message}`, true);
  } finally {
    $<HTMLButtonElement>("#save").disabled = false;
  }
});
