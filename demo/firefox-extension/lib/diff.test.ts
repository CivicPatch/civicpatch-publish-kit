import { describe, expect, it } from "vitest";
import { EMPTY } from "./cards";
import { diffRecords } from "./diff";
import type { UpdateRecord } from "./extract";

const r = (name: string, label: string, more: Partial<UpdateRecord> = {}): UpdateRecord => ({ name, label, source_url: "u", ...more });

describe("diffRecords", () => {
  it("marks new, changed and unchanged officials, and lists who is gone", () => {
    const previous = [r("Rob Saka", "District 1"), r("Eddie Lin", "District 2", { email: "old@x.gov" }), r("Bob Ray", "District 9")];
    const current = [r("Rob Saka", "District 1"), r("Eddie Lin", "District 2", { email: "new@x.gov" }), r("Mia Lee", "Mayor")];
    const diff = diffRecords(previous, current);
    expect(diff.records).toEqual([
      { status: "same", before: {} },
      { status: "changed", before: { email: "old@x.gov" } },
      { status: "new", before: {} },
    ]);
    expect(diff.gone.map((g) => g.name)).toEqual(["Bob Ray"]);
  });

  it("follows a person to a new office, and an added field shows as empty before", () => {
    const diff = diffRecords([r("Joy Hollingsworth", "District 3")], [r("joy  hollingsworth", "Council President, District 3", { phone: "206" })]);
    expect(diff.records[0]).toEqual({ status: "changed", before: { label: "District 3", phone: EMPTY } });
    expect(diff.gone).toEqual([]);
  });

  it("keeps a person with two offices as two records", () => {
    const both = [r("A B", "Mayor"), r("A B", "Council Member")];
    const diff = diffRecords(both, [...both].reverse());
    expect(diff.records.map((c) => c.status)).toEqual(["same", "same"]);
  });

  it("with nothing saved before, everyone is new", () => {
    expect(diffRecords([], [r("A", "B")]).records[0]!.status).toBe("new");
  });
});
