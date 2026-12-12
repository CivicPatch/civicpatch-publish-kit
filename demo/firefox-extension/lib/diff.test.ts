import { describe, expect, it } from "vitest";
import { EMPTY } from "./cards";
import { diffRecords, type FieldLine } from "./diff";
import type { UpdateRecord } from "./extract";

const r = (name: string, label: string, more: Partial<UpdateRecord> = {}): UpdateRecord => ({ name, label, source_url: "u", ...more });
const marked = (lines: FieldLine[]): string[] => lines.filter((l) => l.mark !== " ").map((l) => `${l.mark}${l.field}=${l.previous ? `${l.previous}>` : ""}${l.value}`);

describe("diffRecords", () => {
  it("marks fields + added, - gone, ~ changed, and leaves the rest unmarked", () => {
    const diff = diffRecords([r("Eddie Lin", "District 2", { email: "old@x.gov", url: "https://a" })],
      [r("Eddie Lin", "District 2", { email: "new@x.gov", phone: "206" })]);
    expect(diff.records[0]!.mark).toBe(" ");
    expect(marked(diff.records[0]!.lines)).toEqual(["~email=old@x.gov>new@x.gov", "+phone=206", "-url=https://a"]);
    expect(diff.records[0]!.lines.find((l) => l.field === "label")).toEqual({ field: "label", mark: " ", value: "District 2" });
  });

  it("matches by exact name only: anyone else is + now or - previous", () => {
    const diff = diffRecords([r("Bob Ray", "District 9"), r("joy hollingsworth", "District 3")],
      [r("Joy Hollingsworth", "District 3")]);
    expect(diff.records[0]!.mark).toBe("+");
    expect(marked(diff.records[0]!.lines)).toEqual(["+label=District 3"]);
    expect(diff.gone.map((g) => [g.mark, g.name])).toEqual([["-", "Bob Ray"], ["-", "joy hollingsworth"]]);
    expect(diff.gone[0]!.lines.find((l) => l.field === "email")).toEqual({ field: "email", mark: " ", value: EMPTY });
  });

  it("pairs two records with one name in order", () => {
    const both = [r("A B", "Mayor"), r("A B", "Council Member")];
    const diff = diffRecords(both, both);
    expect(diff.records.flatMap((p) => marked(p.lines))).toEqual([]);
    expect(diff.gone).toEqual([]);
  });
});
