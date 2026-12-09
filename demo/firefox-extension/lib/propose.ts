/**
 * Proposes an update to a feed repo: a branch, the update's JSONL file and the folder's `datapackage.json` on it,
 * then a pull request. `send` makes one GitHub call; the browser passes fetch, the tests a fake GitHub.
 */
import { DATAPACKAGE, listFile, toJsonl, updateFileName, type FeedSettings } from "./feed";
import { createBranch, findPull, fromBase64, getBranch, getFile, getRepo, openPull, putFile, type GitHubCall } from "./github-request";
import type { OrganizationRoster } from "./update";

export interface Answer {
  status: number;
  json: unknown;
}

export type Send = (call: GitHubCall) => Promise<Answer>;

export type Proposed =
  | { kind: "opened"; url: string }
  /** This same update was proposed before: its branch exists. */
  | { kind: "already-proposed"; url: string | null }
  /** The update's file is already listed in the feed on the default branch. */
  | { kind: "already-in-feed"; file: string }
  | { kind: "failed"; step: string; status: number; message: string };

export interface ProposeInput {
  repo: string;
  feed: FeedSettings;
  update: OrganizationRoster;
}

/** The branch for one update: the id is a hash of the update's content, so the same update gets the same branch. */
export function branchFor(folder: string, update: OrganizationRoster): string {
  return `update/${folder}/${update.id}`;
}

export function pullText(input: ProposeInput): { title: string; body: string } {
  const { update, feed } = input;
  const count = update.data.records.length;
  return {
    title: `${feed.publisherName}: ${update.data.organization_label}, ${count} ${count === 1 ? "official" : "officials"}`,
    body: [
      `An organization roster for \`${update.subject}\`, from ${feed.website}.`,
      "",
      `Read by ${update.data.agent.type === "bot" ? `\`${update.data.agent.model}\`` : "a person"} and checked against civicpatch's schema in the publisher's browser.`,
      "",
      `Update \`${update.id}\`.`,
    ].join("\n"),
  };
}

const field = (json: unknown, ...keys: string[]): unknown =>
  keys.reduce<unknown>((value, key) => (typeof value === "object" && value !== null ? (value as Record<string, unknown>)[key] : undefined), json);
const text = (json: unknown, ...keys: string[]): string | null => {
  const value = field(json, ...keys);
  return typeof value === "string" ? value : null;
};
const failed = (step: string, answer: Answer): Proposed => ({
  kind: "failed", step, status: answer.status, message: text(answer.json, "message") ?? "no message",
});

export async function propose(send: Send, input: ProposeInput): Promise<Proposed> {
  const { repo, feed, update } = input;
  const branch = branchFor(feed.folder, update);
  const folder = `data/${feed.folder}`;

  const repoAnswer = await send(getRepo(repo));
  const base = text(repoAnswer.json, "default_branch");
  if (repoAnswer.status !== 200 || base === null) return failed("reading the repo", repoAnswer);

  const baseAnswer = await send(getBranch(repo, base));
  const sha = text(baseAnswer.json, "object", "sha");
  if (baseAnswer.status !== 200 || sha === null) return failed(`reading ${base}`, baseAnswer);

  // Read from the default branch, before making a branch, so an update already in the feed leaves nothing behind.
  const packageAnswer = await send(getFile(repo, `${folder}/${DATAPACKAGE}`, base));
  if (packageAnswer.status !== 200 && packageAnswer.status !== 404) return failed(`reading ${DATAPACKAGE}`, packageAnswer);
  const existing = packageAnswer.status === 200 ? fromBase64(text(packageAnswer.json, "content") ?? "") : null;
  const file = updateFileName(update);
  const listed = listFile(existing, feed, file);
  if (listed.kind === "unreadable") return { kind: "failed", step: `adding to ${DATAPACKAGE}`, status: 0, message: listed.reason };
  if (listed.kind === "already-listed") return { kind: "already-in-feed", file };

  const branchAnswer = await send(createBranch(repo, branch, sha));
  if (branchAnswer.status === 422) {
    const pulls = await send(findPull(repo, branch));
    const url = Array.isArray(pulls.json) ? text(pulls.json[0], "html_url") : null;
    return { kind: "already-proposed", url };
  }
  if (branchAnswer.status !== 201) return failed("making the branch", branchAnswer);

  const fileAnswer = await send(putFile(repo, `${folder}/${file}`, branch, `Add ${file}`, toJsonl([update])));
  if (fileAnswer.status !== 201) return failed(`adding ${file}`, fileAnswer);

  const packageSha = text(packageAnswer.json, "sha") ?? undefined;
  const listAnswer = await send(putFile(repo, `${folder}/${DATAPACKAGE}`, branch, `List ${file} in ${DATAPACKAGE}`, listed.text, packageSha));
  if (listAnswer.status !== 200 && listAnswer.status !== 201) return failed(`updating ${DATAPACKAGE}`, listAnswer);

  const { title, body } = pullText(input);
  const pullAnswer = await send(openPull(repo, branch, base, title, body));
  const url = text(pullAnswer.json, "html_url");
  if (pullAnswer.status !== 201 || url === null) return failed("opening the pull request", pullAnswer);
  return { kind: "opened", url };
}
