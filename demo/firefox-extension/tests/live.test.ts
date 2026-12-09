// Live checks, run only when their variables are set: `mise run //demo/firefox-extension:live`.
// @vitest-environment happy-dom
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { extract } from "../lib/claude";
import { githubSender } from "../lib/github";
import { propose } from "../lib/propose";
import { curlCommand } from "../lib/curl";
import { toRecords } from "../lib/extract";
import { toMarkdown } from "../lib/markdown";
import { updateRequest } from "../lib/send-request";
import { snapshot } from "../lib/snapshot";
import { buildRoster } from "../lib/update";
import { checkUpdate } from "../lib/validate";

const SIMULATOR = process.env.SIMULATOR_URL; // e.g. http://127.0.0.1:8766/api/v1/updates
const ANTHROPIC = process.env.ANTHROPIC_API_KEY;
const GITHUB_TOKEN = process.env.GITHUB_TOKEN; // a fine-grained token for GITHUB_REPO alone
const GITHUB_REPO = process.env.GITHUB_REPO; // owner/name; the check opens a real pull request there
const PUBLISHER = "empowered.vote"; // a publisher the simulator lists; its stand-in for a key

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

describe.skipIf(!SIMULATOR)("sending to the simulator", () => {
  it("Send and the copied curl command deliver the same update", async () => {
    const update = await buildRoster({ ...yakima, records: [...yakima.records, { name: `Test ${Date.now()}`, label: "Council Member", source_url: "u" }] });
    expect(checkUpdate(update)).toEqual([]);
    const sent = await fetch(SIMULATOR!, updateRequest(PUBLISHER, update));
    const sentBody = await sent.text();
    expect(sent.status, sentBody).toBe(202);
    expect(JSON.parse(sentBody)[0]).toMatchObject({ id: update.id });
    expect(JSON.parse(sentBody)[0].status).not.toBe("refused");

    const command = curlCommand(SIMULATOR!, update).replace(/\\\n/g, " ") + ` -H "X-Publisher: ${PUBLISHER}"`;
    const curled = execFileSync("sh", ["-c", command], { env: { ...process.env, CIVICPATCH_API_KEY: PUBLISHER } }).toString();
    expect(JSON.parse(curled)[0]).toMatchObject({ id: update.id, status: "duplicate" });
  });
});

describe.skipIf(!GITHUB_TOKEN || !GITHUB_REPO)("proposing on GitHub", () => {
  it("opens a pull request, then finds it when the same update is proposed again", async () => {
    const update = await buildRoster({ ...yakima, records: [...yakima.records, { name: `Test ${Date.now()}`, label: "Council Member", source_url: "u" }] });
    const input = {
      repo: GITHUB_REPO!, update,
      feed: { folder: "live-check", publisherName: "Live check", website: "https://example.org", contactName: "Live check", contactEmail: "check@example.org" },
    };
    const send = githubSender(GITHUB_TOKEN!);
    const opened = await propose(send, input);
    expect(opened.kind, JSON.stringify(opened)).toBe("opened");
    expect(await propose(send, input)).toEqual({ kind: "already-proposed", url: (opened as { url: string }).url });
  }, 60_000);
});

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
