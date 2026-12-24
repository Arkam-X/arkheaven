import { afterEach, expect, test, vi } from "vitest";
import { apiGet } from "./api";

afterEach(() => vi.unstubAllGlobals());

test("sends the login token and returns the body", async () => {
  const fetch = vi.fn(async () => Response.json({ email: "owner@example.com" }));
  vi.stubGlobal("fetch", fetch);

  expect(await apiGet("/v1/me", "token")).toEqual({ email: "owner@example.com" });
  expect(fetch).toHaveBeenCalledWith(
    expect.stringMatching(/\/v1\/me$/),
    expect.objectContaining({ headers: { Authorization: "Bearer token" } }),
  );
});

test("throws when the API refuses the request", async () => {
  vi.stubGlobal("fetch", async () => new Response("{}", { status: 401 }));
  await expect(apiGet("/v1/me", "token")).rejects.toThrow("401");
});
