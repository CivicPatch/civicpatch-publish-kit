import { describe, expect, it } from "vitest";
import { EMPTY, FIELDS, parseSettings, problems, type Settings } from "./settings";

const good: Settings = {
  anthropicKey: "sk-ant-api03-abc",
  website: "https://example.org",
  publisherName: "City of Creyton",
  contactName: "Ada Clerk",
  contactEmail: "clerk@example.org",
  githubRepo: "CivicPatch/civicpatch-publish-kit",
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
      githubRepo: "civicpatch-publish-kit", folder: "Creyton City",
    })).toEqual({
      anthropicKey: "not-an-anthropic-key", website: "not-a-web-address", contactEmail: "not-an-email",
      githubRepo: "not-a-repo", folder: "not-a-folder-name",
    });
  });

  it("refuses . and .. as a repo's owner or name", () => {
    expect(problems({ ...good, githubRepo: "CivicPatch/.." }).githubRepo).toBe("not-a-repo");
    expect(problems({ ...good, githubRepo: "../x" }).githubRepo).toBe("not-a-repo");
  });

  it("finds nothing wrong with plausible settings", () => {
    expect(problems(good)).toEqual({});
  });
});
