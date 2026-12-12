/**
 * The place picker the popup and the review page share: a State list and a Place search over civicpatch's places,
 * guessed first from the page's address. The pure parts are in places.ts and states.ts; this is the page side.
 */
import { allowCivicpatch, mayReachCivicpatch, searchPlaces } from "./civicpatch";
import { searchFromAddress, type Place } from "./places";
import { stateOf, STATES } from "./states";

export const placeName = (p: Place): string => `${p.name}${p.within ? ` (${p.within})` : ""}`;

export interface PlacePicker {
  /** Searches by name, in the chosen state if any; one match is chosen at once, with `note` saying why. */
  search(query: string, note?: string): Promise<void>;
  /** Searches from the page's address, once civicpatch.org may be reached without a click. */
  guess(pageUrl: string): Promise<void>;
  /** Shows a place chosen elsewhere as the choice. */
  show(place: Place, note: string): void;
  setQuery(query: string): void;
}

const MARKUP = `
  <form class="place-search inline" role="search">
    <div class="search-row">
      <div class="field">
        <label for="place-state">State</label>
        <select id="place-state"><option value="">Any state</option></select>
      </div>
      <div class="field grow">
        <label for="place-query">Place</label>
        <input id="place-query" type="search" autocomplete="off" />
      </div>
      <span class="spinner" hidden></span>
      <button type="submit">Search</button>
    </div>
  </form>
  <p class="place-status" role="status"></p>
  <fieldset class="places" hidden>
    <legend>Matches</legend>
    <div class="place-options"></div>
  </fieldset>`;

/** Fills `root` with the picker; `onChoose` hears each choice, and null when a new search clears it. */
export function placePicker(root: HTMLElement, onChoose: (place: Place | null) => void): PlacePicker {
  root.innerHTML = MARKUP;
  const find = <T extends HTMLElement>(selector: string): T => root.querySelector<T>(selector)!;
  const stateBox = find<HTMLSelectElement>("select");
  const queryBox = find<HTMLInputElement>("input");
  const spinner = find(".spinner");
  const status = find(".place-status");
  const places = find(".places");
  const optionsBox = find(".place-options");
  stateBox.append(...STATES.map(([code, name]) => new Option(name, code)));
  const say = (text: string, problem = false): void => {
    status.textContent = text;
    status.classList.toggle("problem", problem);
  };

  const list = (found: Place[], chosen: Place | null, note: string): void => {
    const options = found.map((p) => {
      const label = document.createElement("label");
      const radio = Object.assign(document.createElement("input"), { type: "radio", name: "place", checked: p === chosen });
      radio.addEventListener("change", () => {
        say("");
        onChoose(p);
      });
      label.append(radio, ` ${placeName(p)}`);
      return label;
    });
    optionsBox.replaceChildren(...options);
    places.hidden = found.length === 0;
    if (chosen !== null) {
      stateBox.value = stateOf(chosen.ocdid) ?? stateBox.value;
      say(note);
      onChoose(chosen);
    }
  };

  let searching: AbortController | null = null;
  const search = async (query: string, note = ""): Promise<void> => {
    searching?.abort();
    const state = stateBox.value;
    if (query === "" && state === "") return;
    const mine = (searching = new AbortController());
    onChoose(null);
    spinner.hidden = false;
    places.setAttribute("aria-busy", "true");
    say("Searching…");
    try {
      const found = await searchPlaces(query, state, mine.signal);
      list(found, found.length === 1 ? found[0]! : null, note);
      if (found.length !== 1) {
        const where = state ? ` in ${stateBox.selectedOptions[0]!.text}` : "";
        say(found.length === 0 ? `No match${query ? ` for "${query}"` : ""}${where}.` : `${found.length} matches${where}.`);
      }
    } catch (error) {
      if (mine.signal.aborted) return;
      say(`Search failed: ${(error as Error).message}`, true);
    } finally {
      if (searching === mine) {
        spinner.hidden = true;
        places.removeAttribute("aria-busy");
      }
    }
  };

  // Changing the state, or pressing Search, is a click: Firefox's permission prompt may come from it. Typing
  // searches only once civicpatch.org is allowed, after a pause of 250 ms.
  let typing: ReturnType<typeof setTimeout> | undefined;
  const searchNow = async (): Promise<void> => {
    if (!(await allowCivicpatch())) return say("Needs permission to reach civicpatch.org.", true);
    clearTimeout(typing);
    await search(queryBox.value.trim());
  };
  stateBox.addEventListener("change", () => void searchNow());
  find("form").addEventListener("submit", (event) => {
    event.preventDefault();
    void searchNow();
  });
  queryBox.addEventListener("input", () => {
    clearTimeout(typing);
    const query = queryBox.value.trim();
    typing = setTimeout(async () => { if (await mayReachCivicpatch()) void search(query); }, 250);
  });

  return {
    search,
    async guess(pageUrl) {
      const guessed = searchFromAddress(pageUrl);
      queryBox.value = guessed;
      if (await mayReachCivicpatch()) await search(guessed, "From the page address.");
      else say("Press Search once to allow civicpatch.org.");
    },
    show(place, note) {
      list([place], place, note);
    },
    setQuery(query) {
      queryBox.value = query;
    },
  };
}
