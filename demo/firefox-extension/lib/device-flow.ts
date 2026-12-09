/**
 * GitHub's device flow for a GitHub App, as data and decisions: no client secret anywhere, only the App's
 * client ID. https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app
 */

export const DEVICE_CODE_URL = "https://github.com/login/device/code";
export const TOKEN_URL = "https://github.com/login/oauth/access_token";
const DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code";

export interface DeviceCode {
  deviceCode: string;
  /** What the person types at `verificationUri`, e.g. WDJB-MJHT. */
  userCode: string;
  verificationUri: string;
  expiresAt: number;
  intervalSeconds: number;
}

/** What the extension keeps after sign-in. */
export interface GitHubAuth {
  accessToken: string;
  accessExpiresAt: number;
  refreshToken: string;
  refreshExpiresAt: number;
}

export type Polled =
  | { kind: "signed-in"; auth: GitHubAuth }
  /** Not approved yet: ask again after this many seconds. */
  | { kind: "wait"; intervalSeconds: number }
  /** The code expired, was refused, or was never valid: start again with a new code. */
  | { kind: "start-again"; reason: string }
  | { kind: "failed"; reason: string };

export interface Form {
  url: string;
  params: Record<string, string>;
}

export const deviceCodeForm = (clientId: string): Form => ({ url: DEVICE_CODE_URL, params: { client_id: clientId } });

export const pollForm = (clientId: string, deviceCode: string): Form => ({
  url: TOKEN_URL, params: { client_id: clientId, device_code: deviceCode, grant_type: DEVICE_GRANT },
});

/** Device-flow tokens refresh without the client secret. */
export const refreshForm = (clientId: string, refreshToken: string): Form => ({
  url: TOKEN_URL, params: { client_id: clientId, grant_type: "refresh_token", refresh_token: refreshToken },
});

const str = (json: unknown, key: string): string | null => {
  const value = typeof json === "object" && json !== null ? (json as Record<string, unknown>)[key] : undefined;
  return typeof value === "string" && value !== "" ? value : null;
};
const num = (json: unknown, key: string): number | null => {
  const value = typeof json === "object" && json !== null ? (json as Record<string, unknown>)[key] : undefined;
  return typeof value === "number" && Number.isFinite(value) ? value : null;
};

export function parseDeviceCode(json: unknown, now: number): DeviceCode | { error: string } {
  const deviceCode = str(json, "device_code");
  const userCode = str(json, "user_code");
  const verificationUri = str(json, "verification_uri");
  if (deviceCode === null || userCode === null || verificationUri === null) {
    return { error: explain(str(json, "error") ?? "no device code in GitHub's answer") };
  }
  return {
    deviceCode, userCode, verificationUri,
    expiresAt: now + (num(json, "expires_in") ?? 900) * 1000,
    intervalSeconds: num(json, "interval") ?? 5,
  };
}

/** A token answer, from polling or from a refresh. */
export function parseToken(json: unknown, now: number, intervalSeconds: number): Polled {
  const accessToken = str(json, "access_token");
  if (accessToken !== null) {
    const refreshToken = str(json, "refresh_token");
    // An App with token expiry turned off gives a token that never expires and no refresh token.
    return {
      kind: "signed-in",
      auth: {
        accessToken,
        accessExpiresAt: refreshToken === null ? Number.POSITIVE_INFINITY : now + (num(json, "expires_in") ?? 28800) * 1000,
        refreshToken: refreshToken ?? "",
        refreshExpiresAt: refreshToken === null ? 0 : now + (num(json, "refresh_token_expires_in") ?? 0) * 1000,
      },
    };
  }
  const error = str(json, "error") ?? "no token in GitHub's answer";
  switch (error) {
    case "authorization_pending":
      return { kind: "wait", intervalSeconds };
    case "slow_down":
      // GitHub sends the new interval; if it doesn't, add the five seconds its docs describe.
      return { kind: "wait", intervalSeconds: num(json, "interval") ?? intervalSeconds + 5 };
    // GitHub's docs name the same cases two ways each.
    case "expired_token":
    case "token_expired":
    case "access_denied":
    case "incorrect_device_code":
    case "bad_verification_code":
    case "bad_refresh_token":
      return { kind: "start-again", reason: explain(error) };
    default:
      return { kind: "failed", reason: explain(error) };
  }
}

function explain(error: string): string {
  const reasons: Record<string, string> = {
    expired_token: "the code expired before it was approved",
    token_expired: "the code expired before it was approved",
    access_denied: "the sign-in was cancelled on GitHub",
    incorrect_device_code: "GitHub didn't recognise the code",
    bad_verification_code: "GitHub didn't recognise the code",
    bad_refresh_token: "the sign-in has expired",
    device_flow_disabled: "the GitHub App doesn't have device flow turned on",
    incorrect_client_credentials: "the GitHub App's client ID is wrong",
  };
  return reasons[error] ?? error;
}

/** Refresh a minute early, so a token doesn't expire between the check and its use. */
const MARGIN_MS = 60_000;

export type TokenState = { kind: "fresh"; token: string } | { kind: "refresh"; refreshToken: string } | { kind: "signed-out" };

export function tokenState(auth: GitHubAuth | null, now: number): TokenState {
  if (auth === null) return { kind: "signed-out" };
  if (auth.accessExpiresAt - MARGIN_MS > now) return { kind: "fresh", token: auth.accessToken };
  if (auth.refreshToken !== "" && auth.refreshExpiresAt - MARGIN_MS > now) return { kind: "refresh", refreshToken: auth.refreshToken };
  return { kind: "signed-out" };
}

/** What storage holds, if it is a sign-in. */
export function parseAuth(raw: unknown): GitHubAuth | null {
  const accessToken = str(raw, "accessToken");
  const accessExpiresAt = num(raw, "accessExpiresAt") ?? (typeof raw === "object" && raw !== null && (raw as { accessExpiresAt?: unknown }).accessExpiresAt === null ? Number.POSITIVE_INFINITY : null);
  if (accessToken === null || accessExpiresAt === null) return null;
  return { accessToken, accessExpiresAt, refreshToken: str(raw, "refreshToken") ?? "", refreshExpiresAt: num(raw, "refreshExpiresAt") ?? 0 };
}

/** Storage keeps JSON, where Infinity becomes null. */
export function storableAuth(auth: GitHubAuth): Record<string, string | number | null> {
  return { ...auth, accessExpiresAt: Number.isFinite(auth.accessExpiresAt) ? auth.accessExpiresAt : null };
}
