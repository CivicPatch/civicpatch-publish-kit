import { describe, expect, it } from "vitest";
import { curlCommand, shellQuote } from "./curl";
import { parseSearch, searchFromOrganization } from "./places";
import { buildRoster, type RosterInput } from "./update";
import { checkUpdate } from "./validate";

const input: RosterInput = {
  source: "https://example.org",
  subject: "ocd-jurisdiction/country:us/state:wa/place:yakima/government",
  organizationLabel: "Yakima City Council",
  records: [{ name: "Patricia Byers", label: "Mayor", source_url: "https://www.yakimawa.gov/council/", end_date: "2027-12-31" }],
  agent: { type: "bot", model: "claude-opus-5-5" },
  time: new Date("2026-12-06T20:00:00Z"),
};

describe("buildRoster", () => {
  it("builds a roster that passes civicpatch's schema", async () => {
    expect(checkUpdate(await buildRoster(input))).toEqual([]);
  });

  it("gives the same content the same id, whenever it is built, and new content a new id", async () => {
    const a = await buildRoster(input);
    const b = await buildRoster({ ...input, time: new Date("2026-12-07T08:00:00Z") });
    const c = await buildRoster({ ...input, organizationLabel: "Yakima City Council " , records: [] });
    expect(a.id).toBe(b.id);
    expect(c.id).not.toBe(a.id);
  });
});

describe("checkUpdate", () => {
  it("says what is wrong with a bad update", async () => {
    const bad = { ...(await buildRoster(input)), subject: "seattle" };
    expect(checkUpdate(bad).join("\n")).toMatch(/subject/);
    const noName = await buildRoster({ ...input, records: [{ name: "", label: "Mayor", source_url: "u" } as never] });
    expect(checkUpdate({ ...noName, data: { ...noName.data, records: [{ label: "Mayor", source_url: "u" }] } }).join("\n")).toMatch(/name/);
  });
});

describe("curlCommand", () => {
  it("quotes the update for the shell and keeps the key out", async () => {
    const update = await buildRoster({ ...input, organizationLabel: "O'Fallon City Council" });
    const command = curlCommand("https://civicpatch.org/api/v1/updates", update);
    expect(command).toContain("$CIVICPATCH_API_KEY");
    expect(command).toContain(`O'\\''Fallon`);
    expect(shellQuote("a'b")).toBe(`'a'\\''b'`);
  });
});

describe("places", () => {
  it("reads the search's results and ignores junk", () => {
    expect(parseSearch({ data: [
      { jurisdiction_ocdid: "ocd-jurisdiction/country:us/state:wa/place:seattle/government", name: "Seattle city", display_name: null, parent_names: ["King County", "Washington"] },
      { jurisdiction_ocdid: "nope" }, "junk",
    ] })).toEqual([{ ocdid: "ocd-jurisdiction/country:us/state:wa/place:seattle/government", name: "Seattle city", within: "King County, Washington" }]);
    expect(parseSearch(null)).toEqual([]);
  });

  it("starts the search from the organization's name", () => {
    expect(searchFromOrganization("Yakima City Council")).toBe("Yakima");
    expect(searchFromOrganization("Board of County Commissioners of King County")).toBe("King");
  });
});
