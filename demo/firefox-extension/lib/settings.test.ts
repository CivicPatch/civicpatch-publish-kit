import { describe, expect, it } from "vitest";
import { EMPTY, FIELDS, parseSettings, problems, type Settings } from "./settings";

const good: Settings = {
  anthropicKey: "sk-ant-api03-abc",
  website: "https://example.org",
  publisherName: "City of Creyton",
  contactName: "Ada Clerk",
  contactEmail: "clerk@example.org",
  folder: "creyton",
};

describe("parseSettings", () => {
  it("reads nothing stored as empty", () => {
    expect(parseSettings(undefined)).toEqual(EMPTY);
    expect(parseSettings({})).toEqual(EMPTY);
  });

  it("drops fields of the wrong type, trims the rest, and ignores settings it no longer has", () => {
    expect(parseSettings({ anthropicKey: 42, folder: "  creyton \n", endpoint: "http://old" })).toEqual({ ...EMPTY, folder: "creyton" });
  });
});

describe("problems", () => {
  it("names every missing setting", () => {
    expect(Object.keys(problems(EMPTY))).toEqual([...FIELDS]);
  });

  it("flags values of the wrong shape", () => {
    expect(problems({
      ...good, anthropicKey: "sk-proj-abc", website: "example.org", contactEmail: "clerk",
      folder: "Creyton City",
    })).toEqual({
      anthropicKey: "not-an-anthropic-key", website: "not-a-web-address", contactEmail: "not-an-email",
      folder: "not-a-folder-name",
    });
  });

  it("refuses folder names that would leave the feed folder", () => {
    expect(problems({ ...good, folder: ".." }).folder).toBe("not-a-folder-name");
    expect(problems({ ...good, folder: "a/b" }).folder).toBe("not-a-folder-name");
  });

  it("finds nothing wrong with plausible settings", () => {
    expect(problems(good)).toEqual({});
  });
});
