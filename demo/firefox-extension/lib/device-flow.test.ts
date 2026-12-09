import { describe, expect, it } from "vitest";
import { parseAuth, parseDeviceCode, parseToken, pollForm, refreshForm, storableAuth, tokenState, type GitHubAuth } from "./device-flow";

const NOW = 1_000_000;

describe("parseDeviceCode", () => {
  it("reads GitHub's answer, with its expiry and interval", () => {
    expect(parseDeviceCode({ device_code: "dc", user_code: "WDJB-MJHT", verification_uri: "https://github.com/login/device", expires_in: 900, interval: 5 }, NOW)).toEqual({
      deviceCode: "dc", userCode: "WDJB-MJHT", verificationUri: "https://github.com/login/device", expiresAt: NOW + 900_000, intervalSeconds: 5,
    });
  });

  it("explains an App without device flow", () => {
    expect(parseDeviceCode({ error: "device_flow_disabled" }, NOW)).toEqual({ error: "the GitHub App doesn't have device flow turned on" });
  });
});

describe("parseToken", () => {
  it("keeps the token and when it and its refresh token expire", () => {
    expect(parseToken({ access_token: "ghu_a", expires_in: 28800, refresh_token: "ghr_r", refresh_token_expires_in: 15897600, token_type: "bearer", scope: "" }, NOW, 5)).toEqual({
      kind: "signed-in", auth: { accessToken: "ghu_a", accessExpiresAt: NOW + 28_800_000, refreshToken: "ghr_r", refreshExpiresAt: NOW + 15_897_600_000 },
    });
  });

  it("treats a token without a refresh token as one that doesn't expire", () => {
    const polled = parseToken({ access_token: "ghu_a" }, NOW, 5);
    expect(polled.kind === "signed-in" && polled.auth.accessExpiresAt).toBe(Number.POSITIVE_INFINITY);
  });

  it("waits while pending, and slows down as GitHub asks", () => {
    expect(parseToken({ error: "authorization_pending" }, NOW, 5)).toEqual({ kind: "wait", intervalSeconds: 5 });
    expect(parseToken({ error: "slow_down", interval: 10 }, NOW, 5)).toEqual({ kind: "wait", intervalSeconds: 10 });
    expect(parseToken({ error: "slow_down" }, NOW, 5)).toEqual({ kind: "wait", intervalSeconds: 10 });
  });

  it("starts again for both names of each dead end, and fails on anything else", () => {
    for (const error of ["expired_token", "token_expired", "access_denied", "incorrect_device_code", "bad_verification_code", "bad_refresh_token"]) {
      expect(parseToken({ error }, NOW, 5).kind).toBe("start-again");
    }
    expect(parseToken({ error: "incorrect_client_credentials" }, NOW, 5)).toEqual({ kind: "failed", reason: "the GitHub App's client ID is wrong" });
    expect(parseToken("<html>", NOW, 5).kind).toBe("failed");
  });
});

describe("the forms sent to GitHub", () => {
  it("never carry a client secret", () => {
    for (const form of [pollForm("Iv1.abc", "dc"), refreshForm("Iv1.abc", "ghr_r")]) {
      expect(Object.keys(form.params)).not.toContain("client_secret");
      expect(form.params.client_id).toBe("Iv1.abc");
    }
  });
});

describe("tokenState", () => {
  const auth: GitHubAuth = { accessToken: "ghu_a", accessExpiresAt: NOW + 3_600_000, refreshToken: "ghr_r", refreshExpiresAt: NOW + 86_400_000 };

  it("uses a token with more than a minute left, refreshes one about to expire, and signs out when both have", () => {
    expect(tokenState(auth, NOW)).toEqual({ kind: "fresh", token: "ghu_a" });
    expect(tokenState(auth, NOW + 3_590_000)).toEqual({ kind: "refresh", refreshToken: "ghr_r" });
    expect(tokenState(auth, NOW + 86_400_000)).toEqual({ kind: "signed-out" });
    expect(tokenState(null, NOW)).toEqual({ kind: "signed-out" });
  });
});

describe("storing a sign-in", () => {
  it("round-trips through JSON, a token that never expires included", () => {
    const forever: GitHubAuth = { accessToken: "ghu_a", accessExpiresAt: Number.POSITIVE_INFINITY, refreshToken: "", refreshExpiresAt: 0 };
    expect(parseAuth(JSON.parse(JSON.stringify(storableAuth(forever))))).toEqual(forever);
    expect(parseAuth({})).toBeNull();
  });
});
