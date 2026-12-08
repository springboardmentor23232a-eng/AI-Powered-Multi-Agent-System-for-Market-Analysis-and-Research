import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { buildGoogleOAuthUrl } from "./LoginPage";

describe("Google OAuth nonce binding", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("builds official OAuth URL with id_token response_type and encoded nonce", () => {
    const url = buildGoogleOAuthUrl("cid-123.apps.googleusercontent.com", "http://127.0.0.1:5173/login", "nonce+abc/123");
    expect(url).toContain("response_type=id_token");
    expect(url).toContain("nonce=nonce%2Babc%2F123");
    expect(url).not.toContain("response_type=token%20id_token");
  });

  it("requests a server nonce via POST /auth/google/nonce and sends nonce with id_token to POST /auth/google", async () => {
    const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => {
      if (url.endsWith("/auth/google/nonce")) {
        return new Response(JSON.stringify({ nonce: "srv-nonce-999" }), { status: 200 });
      }
      if (url.endsWith("/auth/google")) {
        return new Response(JSON.stringify({ access_token: "jwt-1" }), { status: 200 });
      }
      return new Response(JSON.stringify({ user_id: "u1", email: "a@b.com", full_name: "A", preferences: {} }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const { nonce } = await api.googleNonce();
    expect(nonce).toBe("srv-nonce-999");

    await api.googleLogin("id-tok-abc", undefined, undefined, undefined, nonce);
    const googleCall = fetchMock.mock.calls.find((c) => String(c[0]).endsWith("/auth/google"));
    expect(googleCall).toBeTruthy();
    const body = JSON.parse(String(googleCall?.[1]?.body));
    expect(body).toEqual({ id_token: "id-tok-abc", nonce: "srv-nonce-999" });
  });
});
