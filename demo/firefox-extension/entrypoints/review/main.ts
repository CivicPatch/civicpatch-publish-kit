import { followSystemTheme } from "@/lib/theme";
import { browser } from "wxt/browser";
import { cardRows } from "@/lib/cards";
import { extract, MODEL } from "@/lib/claude";
import { allowCivicpatch, mayReachCivicpatch, searchPlaces } from "@/lib/civicpatch";
import { SYSTEM_PROMPT, toRecords, type UpdateRecord } from "@/lib/extract";
import { loadPrompt, savePrompt } from "@/lib/prompt-store";
import { diffRecords, type FieldLine, type Mark, type PersonDiff } from "@/lib/diff";
import { loadLast, saveLast, type LastSaved } from "@/lib/history-store";
import { toMarkdown } from "@/lib/markdown";
import { previewDocument } from "@/lib/preview";
import { parsePick, type Pick } from "@/lib/pick";
import { searchFromAddress, searchFromOrganization, type Place } from "@/lib/places";
import { stateOf, STATES } from "@/lib/states";
import { DATAPACKAGE, feedPath } from "@/lib/feed";
import { feedEntries, type Entry, type EntryStatus } from "@/lib/feed-tree";
import { jsonTokens, prettyJsonl } from "@/lib/json-view";
import { deleteFromFeed, readFeed, readFeedFile, saveToFeed } from "@/lib/save-feed";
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
/** The last update saved for this place and page, if any: what this read is compared with. */
let last: LastSaved | null = null;
/** Files saved since this tab opened: highlighted in the list. */
const addedHere = new Set<string>();
let selected: string | null = null;
/** The raw text of the file on show, for Copy. */
let shown = "";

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

/** The pick's two views, HTML and Markdown, as tabs: arrow keys move between them. */
const tabs = [...document.querySelectorAll<HTMLButtonElement>('[role="tab"]')];
function showTab(tab: HTMLButtonElement): void {
  for (const t of tabs) {
    const on = t === tab;
    t.setAttribute("aria-selected", String(on));
    t.tabIndex = on ? 0 : -1;
    $(`#${t.getAttribute("aria-controls")}`).hidden = !on;
  }
}
for (const [i, tab] of tabs.entries()) {
  tab.addEventListener("click", () => showTab(tab));
  tab.addEventListener("keydown", (event) => {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (step === 0) return;
    const next = tabs[(i + step + tabs.length) % tabs.length]!;
    showTab(next);
    next.focus();
  });
}

const placeName = (p: Place): string => `${p.name}${p.within ? ` (${p.within})` : ""}`;

/** The chosen place shows as the checked match; the status only says where an automatic choice came from. */
function choose(p: Place, note = ""): void {
  place = p;
  stale();
  void compareWithLast();
  say("#place-status", note);
}

let searching: AbortController | null = null;

const stateBox = $<HTMLSelectElement>("#place-state");
stateBox.append(...STATES.map(([code, name]) => new Option(name, code)));

/**
 * Searches civicpatch's places, in the chosen state if there is one, and lists them; one match is chosen at once,
 * and its state shown, the person can still change either.
 */
async function findPlaces(query: string, fromAddress = false): Promise<void> {
  searching?.abort();
  const state = stateBox.value;
  if (query === "" && state === "") return;
  const mine = (searching = new AbortController());
  place = null;
  $("#place-spinner").hidden = false;
  $("#places").setAttribute("aria-busy", "true");
  say("#place-status", "Searching…");
  try {
    const found = await searchPlaces(query, state, mine.signal);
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
      choose(found[0]!, fromAddress ? "From the page address." : "");
      stateBox.value = stateOf(found[0]!.ocdid) ?? stateBox.value;
    } else {
      const where = state ? ` in ${stateBox.selectedOptions[0]!.text}` : "";
      say("#place-status", found.length === 0 ? `No match${query ? ` for "${query}"` : ""}${where}.` : `${found.length} matches${where}.`);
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
stateBox.addEventListener("change", async () => {
  if (!(await allowCivicpatch())) return say("#place-status", "Needs permission to reach civicpatch.org.", true);
  clearTimeout(typing);
  await findPlaces($<HTMLInputElement>("#place-query").value.trim());
});
$("#place-query").addEventListener("input", () => {
  clearTimeout(typing);
  const query = $<HTMLInputElement>("#place-query").value.trim();
  typing = setTimeout(async () => { if (await mayReachCivicpatch()) void findPlaces(query); }, 250);
});

const MARK_CLASS: Record<Mark, string> = { "+": "plus", "-": "minus", "~": "tilde", " ": "" };
const MARK_WORD: Record<Mark, string> = { "+": "now only", "-": "previous only", "~": "changed", " ": "" };

/** The diff mark, shown as a sign and read out as a word. */
function markOf(mark: Mark): Node[] {
  if (mark === " ") return [];
  return [Object.assign(document.createElement("span"), { className: "mark", textContent: mark, ariaHidden: "true" }),
    Object.assign(document.createElement("span"), { className: "visually-hidden", textContent: `${MARK_WORD[mark]}: ` })];
}

/**
 * One card: the person's fields under their names in the update format, each marked against the last save when
 * there is one. `record` is null for someone only the last save had: no photo, nothing to remove.
 */
function card(person: PersonDiff, record: UpdateRecord | null, index: number): HTMLLIElement {
  const item = Object.assign(document.createElement("li"), { className: `card ${MARK_CLASS[person.mark]}` });
  const header = Object.assign(document.createElement("div"), { className: "card-head" });
  const name = document.createElement("h4");
  name.append(...markOf(person.mark), person.name);
  // The photo itself, as well as its link below: an image is easier to check by eye. toRecords keeps only
  // http(s) links.
  if (record?.image) {
    const photo = Object.assign(document.createElement("img"), { src: record.image, alt: "", loading: "lazy" });
    photo.referrerPolicy = "no-referrer";
    photo.className = "photo";
    // A link that doesn't load is worth seeing: say so by the link, not with a broken picture.
    photo.addEventListener("error", () => {
      photo.remove();
      item.querySelector('[data-field="image"]')?.append(Object.assign(document.createElement("span"), { className: "problem", textContent: " (doesn't load)" }));
    });
    header.append(photo);
  }
  header.append(name);
  if (record !== null) {
    const remove = Object.assign(document.createElement("button"), { type: "button", textContent: "Remove" });
    remove.setAttribute("aria-label", `Remove ${record.name}, ${record.label}`);
    remove.addEventListener("click", () => {
      records = records.filter((_, i) => i !== index);
      renderRecords();
    });
    header.append(remove);
  }
  // Every field as plain text, links included: what the person sees is all that goes into the update
  // (security review 2026-12-08, E1).
  const fields = document.createElement("dl");
  for (const line of person.lines) fields.append(...fieldRow(line));
  item.append(header, fields);
  return item;
}

function fieldRow(line: FieldLine): HTMLElement[] {
  const cls = MARK_CLASS[line.mark];
  const term = Object.assign(document.createElement("dt"), { className: cls });
  term.append(...markOf(line.mark), line.field);
  const value = Object.assign(document.createElement("dd"), { className: cls });
  value.dataset.field = line.field;
  if (line.previous !== undefined) value.append(Object.assign(document.createElement("del"), { textContent: line.previous }), " → ");
  value.append(line.value);
  return [term, value];
}

const unmarked = (record: UpdateRecord): PersonDiff =>
  ({ name: record.name, mark: " ", lines: cardRows(record).map((row) => ({ ...row, mark: " " })) });

function renderRecords(): void {
  const diff = last === null ? null : diffRecords(last.records, records);
  $("#officials").replaceChildren(
    ...records.map((record, i) => card(diff?.records[i] ?? unmarked(record), record, i)),
    ...(diff?.gone ?? []).map((person) => card(person, null, -1)),
  );
  $("#officials").classList.toggle("compared", diff !== null);
  $("#since").textContent = last === null ? "" : `Against your save of ${last.time.slice(0, 10)}: + now only, − previous only, ~ changed.`;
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
  await showFeed();
});

$("#place-search").addEventListener("submit", async (event) => {
  event.preventDefault();
  // The permission request must come straight from the click, before any other await.
  if (!(await allowCivicpatch())) return say("#place-status", "Needs permission to reach civicpatch.org.", true);
  clearTimeout(typing);
  await findPlaces($<HTMLInputElement>("#place-query").value.trim());
});

/** Anything the update is made from changed: what's on show can be saved again. */
function stale(): void {
  $<HTMLButtonElement>("#save").disabled = false;
  say("#save-status", "");
}

const MARK: Record<EntryStatus, string> = { added: "A", saved: "" };
const MARK_NAME: Record<EntryStatus, string> = { added: "added", saved: "" };

function treeRow(entry: Entry): HTMLLIElement {
  const row = document.createElement("li");
  const button = Object.assign(document.createElement("button"), { type: "button", className: `file ${entry.status} ${entry.kind}` });
  button.append(Object.assign(document.createElement("span"), { className: "icon", textContent: "{}", ariaHidden: "true" }),
    Object.assign(document.createElement("span"), { className: "name", textContent: entry.file }));
  if (MARK[entry.status]) {
    const mark = Object.assign(document.createElement("span"), { className: "mark", textContent: MARK[entry.status], title: MARK_NAME[entry.status] });
    mark.setAttribute("aria-label", MARK_NAME[entry.status]);
    button.append(mark);
  }
  if (entry.file === selected) button.setAttribute("aria-current", "true");
  button.addEventListener("click", () => void select(entry.file));
  row.append(button);
  return row;
}

/** Redraws the file list from the stored datapackage.json, and the file on show. */
async function showFeed(): Promise<void> {
  const { folder } = await loadSettings();
  const feed = await readFeed(folder);
  $("#folder").textContent = feedPath(folder, "");
  if (!Array.isArray(feed.files)) say("#viewer-status", `Stored datapackage.json is unusable (${feed.files.reason}).`, true);
  const entries = feedEntries(Array.isArray(feed.files) ? feed.files : [], addedHere);
  if (selected === null || !entries.some((e) => e.file === selected)) selected = entries[1]?.file ?? DATAPACKAGE;
  $("#tree").replaceChildren(...entries.map(treeRow));
  await select(selected);
}

/** Shows `file` in the viewer: JSON indented and coloured; Copy still copies the file as it is. */
async function select(file: string): Promise<void> {
  selected = file;
  for (const b of document.querySelectorAll<HTMLButtonElement>("#tree .file")) {
    b.toggleAttribute("aria-current", b.querySelector(".name")?.textContent === file);
  }
  const { folder } = await loadSettings();
  const text = file === DATAPACKAGE ? (await readFeed(folder)).text : (await readFeedFile(folder, file))?.jsonl ?? null;
  shown = text ?? "";
  $("#viewer-name").textContent = file;
  $("#viewer-note").textContent = file === DATAPACKAGE ? "lists every file, oldest first" : "one CloudEvent per line";
  const view = text === null ? [] : jsonTokens(file === DATAPACKAGE ? text.trimEnd() : prettyJsonl(text));
  $("#viewer").replaceChildren(...(text === null
    ? [file === DATAPACKAGE ? "Nothing saved yet." : "Not kept: saved before the extension kept copies."]
    : view.map((t) => t.kind === "space" || t.kind === "punctuation" ? t.text : Object.assign(document.createElement("span"), { className: `j-${t.kind}`, textContent: t.text }))));
  $<HTMLButtonElement>("#copy").disabled = text === null;
  $("#delete").hidden = file === DATAPACKAGE;
  say("#viewer-status", "");
}
$("#organization").addEventListener("input", stale);
$("#human").addEventListener("change", stale);

$("#copy").addEventListener("click", async () => {
  await navigator.clipboard.writeText(shown);
  say("#viewer-status", "Copied.");
  setTimeout(() => say("#viewer-status", ""), 2000);
});

$("#delete").addEventListener("click", async () => {
  const file = selected;
  if (file === null || file === DATAPACKAGE) return;
  if (!confirm(`Delete ${file} from your feed and from Downloads?`)) return;
  const { folder } = await loadSettings();
  const outcome = await deleteFromFeed(folder, file);
  if (outcome.kind === "unreadable") return say("#viewer-status", `Not deleted: ${outcome.reason}.`, true);
  addedHere.delete(file);
  selected = null;
  await showFeed();
  say("#viewer-status", outcome.kind === "deleted" ? `Deleted ${file}.` : `Unlisted ${file}; delete the file in Downloads yourself.`);
});

/** Accepting the cards: builds the update from them, checks it against the schema, and adds it to the feed. */
$("#save").addEventListener("click", async () => {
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
  if (missing.length > 0) return say("#save-status", `Missing: ${missing.join(", ")}.`, true);
  const human = $<HTMLInputElement>("#human").checked;
  const update = await buildRoster({
    source: settings.website, subject: place!.ocdid, organizationLabel, records, time: new Date(),
    agent: human ? { type: "human" } : { type: "bot", model },
  });
  const wrong = checkUpdate(update);
  if (wrong.length > 0) return say("#save-status", `Fails the schema: ${wrong.join("; ")}`, true);
  $<HTMLButtonElement>("#save").disabled = true;
  $("#save-spinner").hidden = false;
  say("#save-status", "Saving…");
  try {
    const outcome = await saveToFeed(settings, update);
    if (outcome.kind === "add") {
      addedHere.add(outcome.file);
      selected = outcome.file;
      await showFeed();
      say("#save-status", `Saved: ${feedPath(settings.folder, outcome.file)}`);
      if (pick !== null) await saveLast(update.subject, pick.url, { time: update.time, records: update.data.records });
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
