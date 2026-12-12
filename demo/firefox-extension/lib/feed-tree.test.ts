import { describe, expect, it } from "vitest";
import { feedEntries } from "./feed-tree";

describe("feedEntries", () => {
  it("puts datapackage.json first, then the files newest first, marking those saved in this tab", () => {
    expect(feedEntries(["a.jsonl", "b.jsonl"], new Set(["b.jsonl"]))).toEqual([
      { file: "datapackage.json", kind: "package", status: "saved" },
      { file: "b.jsonl", kind: "update", status: "added" },
      { file: "a.jsonl", kind: "update", status: "saved" },
    ]);
  });
});
