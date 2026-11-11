import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, setUnauthorizedHandler } from "./client";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("api client", () => {
  beforeEach(() => {
    // Ensure document cookie is clean
    if (typeof globalThis.document !== "undefined") {
      globalThis.document.cookie = "";
    }
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    setUnauthorizedHandler(null);
  });

  it("sends requests with credentials: include and no authorization header from local storage", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json([]));
    vi.stubGlobal("fetch", fetchMock);
    await api.history();
    const options = fetchMock.mock.calls[0][1];
    expect(options.credentials).toBe("include");
    const headers = options.headers as Headers;
    expect(headers.get("Authorization")).toBeNull();
  });

  it("attaches X-CSRF-Token header on mutating requests when csrf_token cookie exists", async () => {
    vi.stubGlobal("document", { cookie: "csrf_token=test_csrf_secret_123" });
    const fetchMock = vi.fn().mockResolvedValue(json({ task_id: "t1" }, 202));
    vi.stubGlobal("fetch", fetchMock);

    await api.startResearch("TCS");
    const options = fetchMock.mock.calls[0][1];
    const headers = options.headers as Headers;
    expect(headers.get("X-CSRF-Token")).toBe("test_csrf_secret_123");
  });

  it("loads the signed-in user's profile", async () => {
    const profile = { user_id: "u1", email: "analyst@example.com", full_name: "Analyst One", preferences: {} };
    const fetchMock = vi.fn().mockResolvedValue(json(profile));
    vi.stubGlobal("fetch", fetchMock);
    await expect(api.me()).resolves.toEqual(profile);
    expect(fetchMock.mock.calls[0][0]).toBe("http://localhost:8000/auth/me");
  });

  it("handles google login request", async () => {
    const profile = { user_id: "g1", email: "google@example.com", full_name: "Google User", preferences: {} };
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/google")) return Promise.resolve(json({ access_token: "tok" }, 200));
      if (url.includes("/auth/me")) return Promise.resolve(json(profile));
      return Promise.resolve(json({}));
    });
    vi.stubGlobal("fetch", fetchMock);
    await expect(api.googleLogin("test_token")).resolves.toEqual(profile);
  });

  it("throws ApiError with the server detail", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ detail: "Not in universe" }, 404)));
    await expect(api.startResearch("ZZZ")).rejects.toMatchObject({ status: 404, message: "Not in universe" });
    await expect(api.startResearch("ZZZ")).rejects.toBeInstanceOf(ApiError);
  });

  it("notifies unauthorized handler on 401 without requiring local storage", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ detail: "Invalid or expired token" }, 401)));
    await expect(api.history()).rejects.toBeInstanceOf(ApiError);
    expect(handler).toHaveBeenCalledOnce();
  });

  it("includes as_of only for replay requests", async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(json({ task_id: "t" }, 202)));
    vi.stubGlobal("fetch", fetchMock);
    await api.startResearch("TCS");
    await api.startResearch("TCS", "2026-07-01");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ ticker: "TCS" });
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ ticker: "TCS", as_of: "2026-07-01" });
  });

  it("calls overview and prices endpoints correctly", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/overview")) return Promise.resolve(json({ ticker: "TCS", name: "Tata Consultancy Services" }));
      if (url.includes("/prices")) return Promise.resolve(json({ symbol: "TCS.NS", rows: [] }));
      return Promise.resolve(json({}));
    });
    vi.stubGlobal("fetch", fetchMock);

    const ov = await api.overview("TCS");
    expect(ov.ticker).toBe("TCS");
    expect(fetchMock.mock.calls[0][0]).toBe("http://localhost:8000/stocks/TCS/overview");

    const pr = await api.prices("TCS", "1y");
    expect(pr.symbol).toBe("TCS.NS");
    expect(fetchMock.mock.calls[1][0]).toBe("http://localhost:8000/stocks/TCS/prices?period=1y");
  });
});
