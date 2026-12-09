/** GitHub REST calls as data, so the browser and the tests make exactly the same ones. */

export interface GitHubCall {
  method: "GET" | "POST" | "PUT";
  /** The path under https://api.github.com. */
  path: string;
  body?: unknown;
}

export const API = "https://api.github.com";

const repoPath = (repo: string): string => `/repos/${repo.split("/").map(encodeURIComponent).join("/")}`;
const filePath = (path: string): string => path.split("/").map(encodeURIComponent).join("/");

export const getRepo = (repo: string): GitHubCall => ({ method: "GET", path: repoPath(repo) });

export const getBranch = (repo: string, branch: string): GitHubCall => ({
  method: "GET", path: `${repoPath(repo)}/git/ref/heads/${filePath(branch)}`,
});

export const createBranch = (repo: string, branch: string, sha: string): GitHubCall => ({
  method: "POST", path: `${repoPath(repo)}/git/refs`, body: { ref: `refs/heads/${branch}`, sha },
});

export const getFile = (repo: string, path: string, branch: string): GitHubCall => ({
  method: "GET", path: `${repoPath(repo)}/contents/${filePath(path)}?ref=${encodeURIComponent(branch)}`,
});

/** Creates the file, or replaces it when `sha` names the version being replaced. */
export const putFile = (repo: string, path: string, branch: string, message: string, text: string, sha?: string): GitHubCall => ({
  method: "PUT",
  path: `${repoPath(repo)}/contents/${filePath(path)}`,
  body: { message, content: toBase64(text), branch, ...(sha ? { sha } : {}) },
});

export const openPull = (repo: string, head: string, base: string, title: string, body: string): GitHubCall => ({
  method: "POST", path: `${repoPath(repo)}/pulls`, body: { title, head, base, body },
});

export const findPull = (repo: string, head: string): GitHubCall => ({
  method: "GET", path: `${repoPath(repo)}/pulls?state=all&head=${encodeURIComponent(`${repo.split("/")[0]}:${head}`)}`,
});

export function requestInit(call: GitHubCall, token: string): RequestInit {
  return {
    method: call.method,
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${token}`,
      "X-GitHub-Api-Version": "2022-11-28",
      ...(call.body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    ...(call.body === undefined ? {} : { body: JSON.stringify(call.body) }),
  };
}

/** GitHub's contents API carries files as base64 of their UTF-8 bytes. */
export function toBase64(text: string): string {
  return btoa(Array.from(new TextEncoder().encode(text), (byte) => String.fromCharCode(byte)).join(""));
}

/** GitHub wraps its base64 across lines. */
export function fromBase64(encoded: string): string {
  return new TextDecoder().decode(Uint8Array.from(atob(encoded.replace(/\s/g, "")), (char) => char.charCodeAt(0)));
}
