import { describe, expect, it } from "vitest";
import { feed, roster } from "../tests/feed-fixtures";
import { addUpdate, feedPath, listedFiles, listFile, newDataPackage, toJsonl, unlistFile, updateFileName } from "./feed";

const paths = (text: string): unknown => JSON.parse(text).resources[0].path;

describe("the update's file", () => {
  it("is named by day and id, and holds one line per update", () => {
    expect(updateFileName(roster)).toBe("2026-12-07-ext-0123456789abcdef0123456789abcdef.jsonl");
    const text = toJsonl([roster, roster]);
    expect(text.split("\n")).toHaveLength(3);
    expect(JSON.parse(text.split("\n")[0]!)).toEqual(roster);
  });
});

describe("listFile", () => {
  it("makes the first datapackage.json from the settings, listing the file", () => {
    const listed = listFile(null, feed, "a.jsonl");
    expect(listed.kind).toBe("listed");
    if (listed.kind !== "listed") return;
    expect(JSON.parse(listed.text)).toEqual({ ...newDataPackage(feed), resources: [{ name: "updates", format: "jsonl", path: ["a.jsonl"] }] });
  });

  it("appends to the end of the path and keeps everything else the publisher wrote", () => {
    const existing = JSON.stringify({
      name: "creyton", title: "Old title", licenses: [{ name: "CC0-1.0" }],
      resources: [{ name: "readme", path: "README.md" }, { name: "updates", format: "jsonl", path: "first.jsonl", mediatype: "application/jsonl" }],
    });
    const listed = listFile(existing, feed, "second.jsonl");
    if (listed.kind !== "listed") throw new Error(listed.kind);
    const pkg = JSON.parse(listed.text);
    expect(pkg.title).toBe("Old title");
    expect(pkg.licenses).toEqual([{ name: "CC0-1.0" }]);
    expect(pkg.resources[0]).toEqual({ name: "readme", path: "README.md" });
    expect(pkg.resources[1]).toEqual({ name: "updates", format: "jsonl", path: ["first.jsonl", "second.jsonl"], mediatype: "application/jsonl" });
  });

  it("says when the file is already listed", () => {
    const listed = listFile(null, feed, "a.jsonl");
    if (listed.kind !== "listed") throw new Error(listed.kind);
    expect(listFile(listed.text, feed, "a.jsonl")).toEqual({ kind: "already-listed" });
    expect(paths(listed.text)).toEqual(["a.jsonl"]);
  });

  it("refuses a file it can't safely add to", () => {
    expect(listFile("{", feed, "a.jsonl").kind).toBe("unreadable");
    expect(listFile("[]", feed, "a.jsonl").kind).toBe("unreadable");
    expect(listFile(JSON.stringify({ resources: [] }), feed, "a.jsonl").kind).toBe("unreadable");
    expect(listFile(JSON.stringify({ resources: [{ name: "updates", path: [1] }] }), feed, "a.jsonl").kind).toBe("unreadable");
  });
});

describe("addUpdate", () => {
  it("writes the update's file and a datapackage.json listing it, starting a feed when there is none", () => {
    const added = addUpdate(null, feed, roster);
    if (added.kind !== "add") throw new Error(added.kind);
    expect(added.file).toBe(updateFileName(roster));
    expect(added.jsonl).toBe(toJsonl([roster]));
    expect(paths(added.datapackage)).toEqual([added.file]);
  });

  it("lists a second update after the first, and says when an update is saved already", () => {
    const first = addUpdate(null, feed, roster);
    if (first.kind !== "add") throw new Error(first.kind);
    const later = { ...roster, id: "ext-ffffffffffffffffffffffffffffffff" };
    const second = addUpdate(first.datapackage, feed, later);
    if (second.kind !== "add") throw new Error(second.kind);
    expect(paths(second.datapackage)).toEqual([first.file, second.file]);
    expect(addUpdate(second.datapackage, feed, roster)).toEqual({ kind: "already-listed", file: first.file });
  });

  it("writes nothing over a stored datapackage.json it can't read", () => {
    expect(addUpdate("{", feed, roster).kind).toBe("unreadable");
  });

  it("puts every file in the publisher's folder under the feed folder", () => {
    expect(feedPath("creyton", "datapackage.json")).toBe("civicpatch-feed/creyton/datapackage.json");
  });
});

describe("listedFiles and unlistFile", () => {
  it("reads the listed files, and removes one keeping the rest in order", () => {
    const one = listFile(null, feed, "a.jsonl");
    if (one.kind !== "listed") throw new Error(one.kind);
    const two = listFile(one.text, feed, "b.jsonl");
    if (two.kind !== "listed") throw new Error(two.kind);
    expect(listedFiles(null)).toEqual([]);
    expect(listedFiles(two.text)).toEqual(["a.jsonl", "b.jsonl"]);
    const left = unlistFile(two.text, "a.jsonl");
    if (left.kind !== "unlisted") throw new Error(left.kind);
    expect(listedFiles(left.text)).toEqual(["b.jsonl"]);
    expect(unlistFile(left.text, "a.jsonl")).toEqual({ kind: "not-listed" });
    expect(unlistFile("{", "a.jsonl").kind).toBe("unreadable");
  });
});
