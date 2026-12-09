import { describe, expect, it } from "vitest";
import { feed, roster } from "../tests/feed-fixtures";
import { listFile, newDataPackage, toJsonl, updateFileName } from "./feed";
import { fromBase64, toBase64 } from "./github-request";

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

describe("base64 for GitHub's contents API", () => {
  it("round-trips text that isn't ASCII, and reads GitHub's wrapped lines", () => {
    const text = toJsonl([roster]);
    expect(fromBase64(toBase64(text))).toBe(text);
    expect(fromBase64(toBase64(text).replace(/(.{60})/g, "$1\n"))).toBe(text);
  });
});
