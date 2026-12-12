import { describe, expect, it } from "vitest";
import { feedEntries } from "./feed-tree";

describe("feedEntries", () => {
  it("puts datapackage.json first, the file being built next, then saved files newest first", () => {
    expect(feedEntries(["a.jsonl", "b.jsonl"], "c.jsonl", new Set(["b.jsonl"]))).toEqual([
      { file: "datapackage.json", kind: "package", status: "modified" },
      { file: "c.jsonl", kind: "update", status: "pending" },
      { file: "b.jsonl", kind: "update", status: "added" },
      { file: "a.jsonl", kind: "update", status: "saved" },
    ]);
  });

  it("shows no pending file when nothing is built or it is listed already", () => {
    const none = feedEntries(["a.jsonl"], null, new Set());
    expect(none.map((e) => e.status)).toEqual(["saved", "saved"]);
    expect(feedEntries(["a.jsonl"], "a.jsonl", new Set())).toEqual(none);
  });
});
