import { followSystemTheme } from "@/lib/theme";
import { browser } from "wxt/browser";
import { extract, MODEL } from "@/lib/claude";
import { allowCivicpatch, searchPlaces } from "@/lib/civicpatch";
import { toRecords, type UpdateRecord } from "@/lib/extract";
import { githubSender } from "@/lib/github";
import { githubToken } from "@/lib/github-signin";
import { toMarkdown } from "@/lib/markdown";
import { parsePick, type Pick } from "@/lib/pick";
import { searchFromOrganization, type Place } from "@/lib/places";
import { propose } from "@/lib/propose";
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
let update: OrganizationRoster | null = null;

const pick = parsePick((await browser.storage.session.get("pick")).pick);
const markdown = pick ? toMarkdown(pick.html) : "";
if (pick === null) {
  $("#source").textContent = "Nothing picked yet: open a council page, click the extension, then Pick officials.";
  $<HTMLButtonElement>("#read").disabled = true;
} else {
  const link = Object.assign(document.createElement("a"), { href: pick.url, textContent: pick.title || pick.url });
  $("#source").append("From ", link, ".");
  $("#markdown").textContent = markdown;
}

function renderRecords(): void {
  const body = $<HTMLTableSectionElement>("#records tbody");
  body.replaceChildren(...records.map((record, index) => {
    const row = document.createElement("tr");
    const cell = (text: string) => Object.assign(document.createElement("td"), { textContent: text });
    const contact = [record.email, record.phone].filter(Boolean).join(", ");
    const term = [record.start_date, record.end_date].some(Boolean) ? `${record.start_date ?? "?"} to ${record.end_date ?? "?"}` : "";
    const remove = Object.assign(document.createElement("button"), { type: "button", textContent: "Remove" });
    remove.setAttribute("aria-label", `Remove ${record.name}, ${record.label}`);
    remove.addEventListener("click", () => {
      records = records.filter((_, i) => i !== index);
      update = null;
      renderRecords();
      $("#send-section").hidden = true;
    });
    const last = document.createElement("td");
    last.append(remove);
    // Every field is shown, links as plain text: what the person sees is all that goes into the update
    // (security review 2026-12-08, E1).
    const links = [record.url, record.image].filter(Boolean).join("\n");
    row.append(cell(record.name), cell((record.other_names ?? []).join(", ")), cell(record.label), cell(contact), cell(term), cell(links), last);
    return row;
  }));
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
  $("#records-wrap").hidden = false;
  $<HTMLInputElement>("#organization").value = outcome.extraction.organization_label;
  $<HTMLInputElement>("#place-query").value = searchFromOrganization(outcome.extraction.organization_label);
  $("#org-section").hidden = false;
  $("#build-section").hidden = false;
});

$("#place-search").addEventListener("submit", async (event) => {
  event.preventDefault();
  // The permission request must come straight from the click, before any other await.
  if (!(await allowCivicpatch())) return say("#place-status", "Searching needs permission to reach civicpatch.org.", true);
  const query = $<HTMLInputElement>("#place-query").value.trim();
  if (query === "") return;
  say("#place-status", "Searching…");
  try {
    const found = await searchPlaces(query);
    const options = found.map((p, index) => {
      const label = document.createElement("label");
      const radio = Object.assign(document.createElement("input"), { type: "radio", name: "place", value: String(index) });
      radio.addEventListener("change", () => { place = p; update = null; say("#place-status", `Place: ${p.name}.`); });
      label.append(radio, ` ${p.name}`, p.within ? ` (${p.within})` : "");
      return label;
    });
    $("#place-options").replaceChildren(...options);
    $("#places").hidden = found.length === 0;
    say("#place-status", found.length === 0 ? "No places match. Try another spelling." : `${found.length} found. Pick one.`);
  } catch (error) {
    say("#place-status", `The search failed: ${(error as Error).message}`, true);
  }
});

$("#build").addEventListener("click", async () => {
  const settings = await loadSettings();
  const organizationLabel = $<HTMLInputElement>("#organization").value.trim();
  const missing = [
    records.length === 0 && "at least one official",
    organizationLabel === "" && "the organization's name",
    place === null && "the place",
    problems(settings).website && "your website, in Settings",
  ].filter(Boolean);
  if (missing.length > 0) return say("#build-status", `Still needed: ${missing.join(", ")}.`, true);
  const human = $<HTMLInputElement>("#human").checked;
  update = await buildRoster({
    source: settings.website, subject: place!.ocdid, organizationLabel, records, time: new Date(),
    agent: human ? { type: "human" } : { type: "bot", model },
  });
  const found = checkUpdate(update);
  $("#update").textContent = JSON.stringify(update, null, 2);
  $("#update").hidden = false;
  if (found.length > 0) {
    $("#send-section").hidden = true;
    return say("#build-status", `It doesn't pass civicpatch's schema: ${found.join("; ")}`, true);
  }
  say("#build-status", "It passes civicpatch's schema.");
  $("#repo").textContent = settings.githubRepo;
  $("#folder").textContent = `data/${settings.folder}/`;
  $("#send-section").hidden = false;
});

$("#propose").addEventListener("click", async () => {
  if (update === null) return;
  const settings = await loadSettings();
  const found = problems(settings);
  const missing = (["githubRepo", "folder", "publisherName", "contactName", "contactEmail"] as const).filter((f) => found[f]);
  if (missing.length > 0) return say("#send-status", "Fill in the feed and repository settings first.", true);
  const token = await githubToken();
  if (token === null) return say("#send-status", "Sign in with GitHub in Settings first.", true);
  $<HTMLButtonElement>("#propose").disabled = true;
  say("#send-status", "Opening the pull request…");
  try {
    const outcome = await propose(githubSender(token), { repo: settings.githubRepo, feed: settings, update });
    const link = (url: string) => Object.assign(document.createElement("a"), { href: url, textContent: url, target: "_blank" });
    if (outcome.kind === "opened") {
      say("#send-status", "Opened: ");
      $("#send-status").append(link(outcome.url));
    } else if (outcome.kind === "already-proposed") {
      say("#send-status", "This same update was proposed before" + (outcome.url ? ": " : "."));
      if (outcome.url) $("#send-status").append(link(outcome.url));
    } else if (outcome.kind === "already-in-feed") {
      say("#send-status", `This update is already in the feed, as ${outcome.file}.`);
    } else {
      say("#send-status", `GitHub refused ${outcome.step}${outcome.status ? ` (${outcome.status})` : ""}: ${outcome.message}`, true);
    }
  } catch (error) {
    say("#send-status", `Couldn't reach GitHub: ${(error as Error).message}`, true);
  } finally {
    $<HTMLButtonElement>("#propose").disabled = false;
  }
});
