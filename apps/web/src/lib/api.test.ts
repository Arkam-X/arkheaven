import { afterEach, expect, test, vi } from "vitest";
import { isApiHealthy } from "./api";

afterEach(() => vi.unstubAllGlobals());

test("healthy when the API answers 200", async () => {
  vi.stubGlobal("fetch", async () => new Response("{}", { status: 200 }));
  expect(await isApiHealthy()).toBe(true);
});

test("unhealthy when the database is down", async () => {
  vi.stubGlobal("fetch", async () => new Response("{}", { status: 503 }));
  expect(await isApiHealthy()).toBe(false);
});

test("unhealthy when the API cannot be reached", async () => {
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("fetch failed");
  });
  expect(await isApiHealthy()).toBe(false);
});
