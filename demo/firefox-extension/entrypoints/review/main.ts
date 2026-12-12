import { followSystemTheme } from "@/lib/theme";
import { browser } from "wxt/browser";
import { cardRows } from "@/lib/cards";
import { extract, MODEL } from "@/lib/claude";
import { allowCivicpatch, mayReachCivicpatch, searchPlaces } from "@/lib/civicpatch";
import { SYSTEM_PROMPT, toRecords, type UpdateRecord } from "@/lib/extract";
import { loadPrompt, savePrompt } from "@/lib/prompt-store";
import { diffRecords, type Compared } from "@/lib/diff";
import { loadLast, saveLast, type LastSaved } from "@/lib/history-store";
import { toMarkdown } from "@/lib/markdown";
import { previewDocument } from "@/lib/preview";
import { parsePick, type Pick } from "@/lib/pick";
import { searchFromAddress, searchFromOrganization, type Place } from "@/lib/places";
import { feedPath, toJsonl, updateFileName } from "@/lib/feed";
import { previewFeed, saveToFeed } from "@/lib/save-feed";
import { problems } from "@/lib/settings";
import { loadSettings } from "@/lib/settings-store";
import { buildRoster, type OrganizationRoster } from "@/lib/update";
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
let built: OrganizationRoster | null = null;
/** The last update saved for this place and page, if any: what this read is compared with. */
let last: LastSaved | null = null;

const pick = parsePick((await browser.storage.session.get("pick")).pick);
const markdown = pick ? toMarkdown(pick.html) : "";
if (pick === null) {
  $("#source").textContent = "Nothing picked. On a council page, use the extension's Pick officials.";
  $<HTMLButtonElement>("#read").disabled = true;
} else {
  const link = Object.assign(document.createElement("a"), { href: pick.url, textContent: pick.title || pick.url });
  $("#source").append("From ", link);
  $("#markdown").textContent = markdown;
  $("#source-url").textContent = pick.url;
  // In a frame sandboxed with nothing allowed: the page's HTML never runs with the extension's access.
  $<HTMLIFrameElement>("#rendered").srcdoc = previewDocument(pick.html, pick.url);
}

const placeName = (p: Place): string => `${p.name}${p.within ? ` (${p.within})` : ""}`;

function choose(p: Place, note = ""): void {
  place = p;
  stale();
  void compareWithLast();
  say("#place-status", `${placeName(p)}${note}`);
}

let searching: AbortController | null = null;

/** Searches civicpatch's places and lists them; one match is chosen at once, the person can still change it. */
async function findPlaces(query: string, fromAddress = false): Promise<void> {
  searching?.abort();
  if (query === "") return;
  const mine = (searching = new AbortController());
  place = null;
  $("#place-spinner").hidden = false;
  $("#places").setAttribute("aria-busy", "true");
  say("#place-status", "Searching…");
  try {
    const found = await searchPlaces(query, mine.signal);
    const options = found.map((p) => {
      const label = document.createElement("label");
      const radio = Object.assign(document.createElement("input"), { type: "radio", name: "place" });
      radio.addEventListener("change", () => choose(p));
      label.append(radio, ` ${placeName(p)}`);
      return { label, radio };
    });
    $("#place-options").replaceChildren(...options.map((o) => o.label));
    $("#places").hidden = found.length === 0;
    if (found.length === 1) {
      options[0]!.radio.checked = true;
      choose(found[0]!, fromAddress ? ", from the address" : "");
    } else {
      say("#place-status", found.length === 0 ? `No match for "${query}".` : `${found.length} matches.`);
    }
  } catch (error) {
    if (mine.signal.aborted) return;
    say("#place-status", `Search failed: ${(error as Error).message}`, true);
  } finally {
    if (searching === mine) {
      $("#place-spinner").hidden = true;
      $("#places").removeAttribute("aria-busy");
    }
  }
}

// Guess the place from the page's address straight away, if Firefox already lets the extension reach civicpatch.org;
// otherwise the first search waits for a click, which is what Firefox asks permission from.
if (pick !== null) {
  const guess = searchFromAddress(pick.url);
  $<HTMLInputElement>("#place-query").value = guess;
  if (await mayReachCivicpatch()) void findPlaces(guess, true);
  else say("#place-status", "Press Search once to allow civicpatch.org.");
}

// Search as the person types, once civicpatch.org is allowed; a pause of 250 ms ends a word.
// The prompt: editable, kept between pages, Default puts it back.
const promptBox = $<HTMLTextAreaElement>("#prompt");
const showPromptState = (): void => { $("#prompt-state").textContent = promptBox.value === SYSTEM_PROMPT ? "(default)" : "(edited)"; };
promptBox.value = await loadPrompt();
showPromptState();
promptBox.addEventListener("input", () => { showPromptState(); void savePrompt(promptBox.value); });
$("#prompt-default").addEventListener("click", () => {
  promptBox.value = SYSTEM_PROMPT;
  showPromptState();
  void savePrompt(SYSTEM_PROMPT);
});

let typing: ReturnType<typeof setTimeout> | undefined;
$("#place-query").addEventListener("input", () => {
  clearTimeout(typing);
  const query = $<HTMLInputElement>("#place-query").value.trim();
  typing = setTimeout(async () => { if (await mayReachCivicpatch()) void findPlaces(query); }, 250);
});

function card(record: UpdateRecord, index: number, compared: Compared | null): HTMLLIElement {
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
    const photo = Object.assign(document.createElement("img"), { src: record.image, alt: "", loading: "lazy" });
    photo.referrerPolicy = "no-referrer";
    photo.className = "photo";
    // A link that doesn't load is worth seeing: say so by the link, not with a broken picture.
    photo.addEventListener("error", () => {
      photo.remove();
      item.querySelector('[data-field="image"]')?.append(Object.assign(document.createElement("span"), { className: "problem", textContent: " (doesn't load)" }));
    });
    header.prepend(photo);
  }
  header.append(name);
  if (compared !== null && compared.status !== "same") {
    header.append(Object.assign(document.createElement("span"), { className: `badge ${compared.status}`, textContent: compared.status }));
  }
  header.append(remove);
  // Every field as plain text, links included: what the person sees is all that goes into the update
  // (security review 2026-12-08, E1).
  const fields = document.createElement("dl");
  for (const row of cardRows(record)) {
    const term = Object.assign(document.createElement("dt"), { textContent: row.field });
    const value = Object.assign(document.createElement("dd"), { textContent: row.value });
    value.dataset.field = row.field;
    const before = compared?.before[row.field];
    if (before !== undefined) {
      value.prepend(Object.assign(document.createElement("del"), { textContent: before }), " ");
      value.classList.add("changed");
    }
    fields.append(term, value);
  }
  item.append(header, fields);
  return item;
}

function renderRecords(): void {
  const diff = last === null ? null : diffRecords(last.records, records);
  $("#officials").replaceChildren(...records.map((record, i) => card(record, i, diff?.records[i] ?? null)));
  const gone = diff?.gone ?? [];
  $("#gone-list").replaceChildren(...gone.map((g) => Object.assign(document.createElement("li"), { textContent: `${g.name}, ${g.label}` })));
  $("#gone").hidden = gone.length === 0;
  $("#since").textContent = last === null ? "" : `Compared with your last save, ${last.time.slice(0, 10)}.`;
  stale();
  say("#read-status", `${records.length} officials.`);
}

/** Loads what was last saved for this place and page, and redraws the cards against it. */
async function compareWithLast(): Promise<void> {
  last = place !== null && pick !== null ? await loadLast(place.ocdid, pick.url) : null;
  if (records.length > 0) renderRecords();
}

$("#read").addEventListener("click", async () => {
  if (pick === null) return;
  const settings = await loadSettings();
  if (problems(settings).anthropicKey) return say("#read-status", "Add your Anthropic key in Settings first.", true);
  $<HTMLButtonElement>("#read").disabled = true;
  $("#read-spinner").hidden = false;
  say("#read-status", "Reading…");
  const outcome = await extract(settings.anthropicKey, pick as Pick, markdown, promptBox.value.trim() || SYSTEM_PROMPT);
  $<HTMLButtonElement>("#read").disabled = false;
  $("#read-spinner").hidden = true;
  if (outcome.kind !== "ok") return say("#read-status", outcome.kind === "refused" ? `Claude declined: ${outcome.explanation}` : outcome.message, true);
  records = toRecords(outcome.extraction, pick.url);
  model = outcome.model;
  renderRecords();
  $<HTMLInputElement>("#organization").value = outcome.extraction.organization_label;
  // No place yet: try again with the organization's name, which is often clearer than the address.
  if (place === null && (await mayReachCivicpatch())) {
    const query = searchFromOrganization(outcome.extraction.organization_label);
    $<HTMLInputElement>("#place-query").value = query;
    void findPlaces(query);
  }
  $("#check-section").hidden = false;
  $("#save-section").hidden = false;
});

$("#place-search").addEventListener("submit", async (event) => {
  event.preventDefault();
  // The permission request must come straight from the click, before any other await.
  if (!(await allowCivicpatch())) return say("#place-status", "Needs permission to reach civicpatch.org.", true);
  clearTimeout(typing);
  await findPlaces($<HTMLInputElement>("#place-query").value.trim());
});

/** Anything the update is made from changed: the built output no longer matches it. */
function stale(): void {
  built = null;
  $("#output").hidden = true;
  say("#build-status", "");
}
$("#organization").addEventListener("input", stale);
$("#human").addEventListener("change", stale);

$("#build").addEventListener("click", async () => {
  const settings = await loadSettings();
  const organizationLabel = $<HTMLInputElement>("#organization").value.trim();
  const found = problems(settings);
  const missing = [
    records.length === 0 && "at least one official",
    organizationLabel === "" && "organization_label",
    place === null && "the place",
    found.website && "website (Settings)",
    (found.folder || found.publisherName || found.contactName || found.contactEmail) && "feed settings",
  ].filter(Boolean);
  if (missing.length > 0) return say("#build-status", `Missing: ${missing.join(", ")}.`, true);
  const human = $<HTMLInputElement>("#human").checked;
  const update = await buildRoster({
    source: settings.website, subject: place!.ocdid, organizationLabel, records, time: new Date(),
    agent: human ? { type: "human" } : { type: "bot", model },
  });
  const wrong = checkUpdate(update);
  if (wrong.length > 0) return say("#build-status", `Fails the schema: ${wrong.join("; ")}`, true);
  const { added, current } = await previewFeed(settings, update);
  $("#jsonl").textContent = toJsonl([update]);
  $("#jsonl-name").textContent = updateFileName(update);
  $("#datapackage").textContent = added.kind === "add" ? added.datapackage : (current ?? "");
  $("#folder").textContent = feedPath(settings.folder, "");
  built = update;
  $("#output").hidden = false;
  say("#build-status", added.kind === "already-listed" ? `Already in your feed as ${added.file}.`
    : added.kind === "unreadable" ? `Stored datapackage.json is unusable (${added.reason}).` : "");
  $<HTMLButtonElement>("#save").disabled = added.kind !== "add";
  say("#save-status", "");
});

$("#copy").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("#jsonl").textContent ?? "");
  say("#copy-status", "Copied.");
  setTimeout(() => say("#copy-status", ""), 2000);
});

$("#save").addEventListener("click", async () => {
  if (built === null) return;
  const settings = await loadSettings();
  $<HTMLButtonElement>("#save").disabled = true;
  $("#save-spinner").hidden = false;
  say("#save-status", "Saving…");
  try {
    const outcome = await saveToFeed(settings, built);
    if (outcome.kind === "add") {
      say("#save-status", `Added: ${feedPath(settings.folder, outcome.file)}`);
      if (pick !== null) await saveLast(built.subject, pick.url, { time: built.time, records: built.data.records });
    }
    else if (outcome.kind === "already-listed") say("#save-status", `Already in your feed as ${outcome.file}.`);
    else say("#save-status", `Not saved: stored datapackage.json is unusable (${outcome.reason}).`, true);
  } catch (error) {
    $<HTMLButtonElement>("#save").disabled = false;
    say("#save-status", `Not saved: ${(error as Error).message}`, true);
  } finally {
    $("#save-spinner").hidden = true;
  }
});
