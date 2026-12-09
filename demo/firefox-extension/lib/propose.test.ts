import { describe, expect, it } from "vitest";
import { feed, roster } from "../tests/feed-fixtures";
import { fromBase64, toBase64, type GitHubCall } from "./github-request";
import { branchFor, propose, type Answer } from "./propose";

/** Just enough of GitHub's REST API, kept in memory: branches of files, and pull requests. */
class FakeGitHub {
  branches = new Map<string, Map<string, string>>([["main", new Map()]]);
  pulls: { head: string; base: string; title: string; body: string }[] = [];
  calls: string[] = [];
  failOn: string | null = null;

  constructor(files: Record<string, string> = {}) {
    for (const [path, text] of Object.entries(files)) this.branches.get("main")!.set(path, text);
  }

  send = async (call: GitHubCall): Promise<Answer> => {
    const url = new URL(call.path, "https://api.github.com");
    const route = url.pathname.replace("/repos/CivicPatch/feeds", "");
    this.calls.push(`${call.method} ${decodeURIComponent(route)}`);
    if (this.failOn && route.startsWith(this.failOn)) return { status: 403, json: { message: "Resource not accessible by personal access token" } };
    const body = (call.body ?? {}) as Record<string, string>;
    if (call.method === "GET" && route === "") return { status: 200, json: { default_branch: "main" } };
    if (call.method === "GET" && route.startsWith("/git/ref/heads/")) {
      const name = decodeURIComponent(route.slice("/git/ref/heads/".length));
      return this.branches.has(name) ? { status: 200, json: { object: { sha: `sha-${name}` } } } : { status: 404, json: {} };
    }
    if (call.method === "POST" && route === "/git/refs") {
      const name = body.ref!.replace("refs/heads/", "");
      if (this.branches.has(name)) return { status: 422, json: { message: "Reference already exists" } };
      this.branches.set(name, new Map(this.branches.get(body.sha!.replace("sha-", ""))));
      return { status: 201, json: {} };
    }
    if (route.startsWith("/contents/")) {
      const path = decodeURIComponent(route.slice("/contents/".length));
      if (call.method === "GET") {
        const text = this.branches.get(url.searchParams.get("ref")!)?.get(path);
        return text === undefined ? { status: 404, json: {} } : { status: 200, json: { content: toBase64(text), sha: `blob-${path}` } };
      }
      const files = this.branches.get(body.branch!)!;
      if (files.has(path) && body.sha !== `blob-${path}`) return { status: 409, json: { message: "sha mismatch" } };
      const existed = files.has(path);
      files.set(path, fromBase64(body.content!));
      return { status: existed ? 200 : 201, json: {} };
    }
    if (call.method === "POST" && route === "/pulls") {
      this.pulls.push(body as never);
      return { status: 201, json: { html_url: `https://github.com/CivicPatch/feeds/pull/${this.pulls.length}` } };
    }
    if (call.method === "GET" && route === "/pulls") {
      const head = url.searchParams.get("head")!.split(":")[1];
      const index = this.pulls.findIndex((p) => p.head === head);
      return { status: 200, json: index === -1 ? [] : [{ html_url: `https://github.com/CivicPatch/feeds/pull/${index + 1}` }] };
    }
    throw new Error(`the fake has no ${call.method} ${route}`);
  };
}

const input = { repo: "CivicPatch/feeds", feed, update: roster };
const FILE = "data/creyton/2026-12-07-ext-0123456789abcdef0123456789abcdef.jsonl";

describe("propose", () => {
  it("opens a pull request adding the update's file and listing it in a new datapackage.json", async () => {
    const github = new FakeGitHub();
    expect(await propose(github.send, input)).toEqual({ kind: "opened", url: "https://github.com/CivicPatch/feeds/pull/1" });
    const branch = github.branches.get(branchFor("creyton", roster))!;
    expect(JSON.parse(branch.get(FILE)!.trim())).toEqual(roster);
    expect(JSON.parse(branch.get("data/creyton/datapackage.json")!).resources[0].path).toEqual([FILE.split("/").pop()]);
    expect(github.pulls[0]).toMatchObject({ head: "update/creyton/ext-0123456789abcdef0123456789abcdef", base: "main", title: "City of Creyton: City Council, 1 official" });
    expect(github.branches.get("main")!.size).toBe(0);
  });

  it("adds to the end of an existing feed", async () => {
    const existing = JSON.stringify({ name: "creyton", resources: [{ name: "updates", format: "jsonl", path: ["old.jsonl"] }] });
    const github = new FakeGitHub({ "data/creyton/datapackage.json": existing });
    expect((await propose(github.send, input)).kind).toBe("opened");
    const listed = JSON.parse(github.branches.get(branchFor("creyton", roster))!.get("data/creyton/datapackage.json")!);
    expect(listed.resources[0].path).toEqual(["old.jsonl", FILE.split("/").pop()]);
  });

  it("finds the earlier pull request when the same update is proposed twice", async () => {
    const github = new FakeGitHub();
    await propose(github.send, input);
    expect(await propose(github.send, input)).toEqual({ kind: "already-proposed", url: "https://github.com/CivicPatch/feeds/pull/1" });
    expect(github.pulls).toHaveLength(1);
  });

  it("makes no branch when the update is already in the feed", async () => {
    const listed = JSON.stringify({ name: "creyton", resources: [{ name: "updates", format: "jsonl", path: [FILE.split("/").pop()] }] });
    const github = new FakeGitHub({ "data/creyton/datapackage.json": listed });
    expect((await propose(github.send, input)).kind).toBe("already-in-feed");
    expect([...github.branches.keys()]).toEqual(["main"]);
  });

  it("says which step GitHub refused, with its message", async () => {
    const github = new FakeGitHub();
    github.failOn = "/git/refs";
    expect(await propose(github.send, input)).toEqual({
      kind: "failed", step: "making the branch", status: 403, message: "Resource not accessible by personal access token",
    });
  });
});
