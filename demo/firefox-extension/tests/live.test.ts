// Live checks, run only when ANTHROPIC_API_KEY is set: `mise run live`.
// @vitest-environment happy-dom
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { extract } from "../lib/claude";
import { toRecords } from "../lib/extract";
import { toMarkdown } from "../lib/markdown";
import { snapshot } from "../lib/snapshot";
import { buildRoster } from "../lib/update";
import { checkUpdate } from "../lib/validate";

const ANTHROPIC = process.env.ANTHROPIC_API_KEY;

const yakima = {
  source: "https://example.org",
  subject: "ocd-jurisdiction/country:us/state:wa/place:yakima/government",
  organizationLabel: "council",
  records: [
    { name: "Patricia Byers", label: "Mayor", source_url: "https://www.yakimawa.gov/council/", end_date: "2027-12-31" },
    { name: "Matt Brown", label: "Assistant Mayor", source_url: "https://www.yakimawa.gov/council/" },
  ],
  agent: { type: "bot" as const, model: "claude-opus-5-5" },
  time: new Date(),
};

function smallestHolding(doc: Document, names: string[]): Element {
  let best: Element | null = null;
  for (const element of doc.body.querySelectorAll("*")) {
    if (element.closest("nav, header, footer, [role=navigation]")) continue;
    const text = element.textContent ?? "";
    if (names.every((n) => text.includes(n)) && (!best || best.contains(element))) best = element;
  }
  return best!;
}

describe.skipIf(!ANTHROPIC)("reading two councils' pages with Claude", () => {
  const pages = [
    { file: "seattle-council.html", url: "https://www.seattle.gov/council/members", names: ["Sara Nelson", "Rob Saka", "Debora Juarez"], subject: "ocd-jurisdiction/country:us/state:wa/place:seattle/government" },
    { file: "yakima-council.html", url: "https://www.yakimawa.gov/council/", names: ["Patricia Byers", "Matt Brown"], subject: yakima.subject },
  ];
  for (const page of pages) {
    it(`${page.file}: records that pass the schema`, async () => {
      const doc = new DOMParser().parseFromString(readFileSync(`tests/fixtures/${page.file}`, "utf8"), "text/html");
      const pick = { html: snapshot(smallestHolding(doc, page.names), page.url), url: page.url, title: doc.title };
      const outcome = await extract(ANTHROPIC!, pick, toMarkdown(pick.html));
      expect(outcome.kind, JSON.stringify(outcome)).toBe("ok");
      if (outcome.kind !== "ok") return;
      const records = toRecords(outcome.extraction, page.url);
      for (const name of page.names) expect(records.map((r) => r.name)).toContain(name);
      const update = await buildRoster({ ...yakima, subject: page.subject, organizationLabel: outcome.extraction.organization_label, records, agent: { type: "bot", model: outcome.model } });
      expect(checkUpdate(update)).toEqual([]);
      console.log(`${page.file}: ${records.length} records, organization "${outcome.extraction.organization_label}"`);
    }, 180_000);
  }
});
