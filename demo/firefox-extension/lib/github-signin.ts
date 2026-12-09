/** Signing in with GitHub: the device flow's calls, and keeping the token fresh in the extension's storage. */
import { browser } from "wxt/browser";
import {
  deviceCodeForm, parseAuth, parseDeviceCode, parseToken, pollForm, refreshForm, storableAuth, tokenState,
  type DeviceCode, type Form, type Polled,
} from "./device-flow";
import { GITHUB_APP_CLIENT_ID } from "./github-app";
import { API } from "./github-request";

const LOGIN = "https://github.com/login/*";
const KEY = "githubAuth";

/**
 * GitHub's docs don't say its sign-in endpoints answer other origins, so the extension asks for host
 * permission there. Call it first thing in a click handler: Firefox needs the click.
 */
export async function allowGitHubSignIn(): Promise<boolean> {
  return (await browser.permissions.contains({ origins: [LOGIN] })) || browser.permissions.request({ origins: [LOGIN] });
}

async function post(form: Form): Promise<unknown> {
  const response = await fetch(form.url, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams(form.params),
  });
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch {
    return { error: `GitHub answered ${response.status} without JSON` };
  }
}

export async function startSignIn(): Promise<DeviceCode | { error: string }> {
  return parseDeviceCode(await post(deviceCodeForm(GITHUB_APP_CLIENT_ID)), Date.now());
}

const sleep = (seconds: number) => new Promise((resolve) => setTimeout(resolve, seconds * 1000));

/** Asks GitHub at its pace until the person approves, cancels, or the code expires; keeps the token on success. */
export async function waitForApproval(code: DeviceCode): Promise<Polled> {
  let interval = code.intervalSeconds;
  while (Date.now() < code.expiresAt) {
    await sleep(interval);
    const polled = parseToken(await post(pollForm(GITHUB_APP_CLIENT_ID, code.deviceCode)), Date.now(), interval);
    if (polled.kind === "wait") {
      interval = polled.intervalSeconds;
      continue;
    }
    if (polled.kind === "signed-in") await browser.storage.local.set({ [KEY]: storableAuth(polled.auth) });
    return polled;
  }
  return { kind: "start-again", reason: "the code expired before it was approved" };
}

/** A token to call GitHub with, refreshed first if it's about to expire; null when the person must sign in again. */
export async function githubToken(): Promise<string | null> {
  const state = tokenState(parseAuth((await browser.storage.local.get(KEY))[KEY]), Date.now());
  if (state.kind === "fresh") return state.token;
  if (state.kind === "signed-out") return null;
  const refreshed = parseToken(await post(refreshForm(GITHUB_APP_CLIENT_ID, state.refreshToken)), Date.now(), 0);
  if (refreshed.kind !== "signed-in") {
    await signOut();
    return null;
  }
  await browser.storage.local.set({ [KEY]: storableAuth(refreshed.auth) });
  return refreshed.auth.accessToken;
}

export async function signOut(): Promise<void> {
  await browser.storage.local.remove(KEY);
}

/** The signed-in account's login, to show who the pull requests will come from. */
export async function signedInAs(token: string): Promise<string | null> {
  const response = await fetch(`${API}/user`, { headers: { Accept: "application/vnd.github+json", Authorization: `Bearer ${token}` } });
  if (!response.ok) return null;
  const login = ((await response.json()) as { login?: unknown }).login;
  return typeof login === "string" ? login : null;
}
