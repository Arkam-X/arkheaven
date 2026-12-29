import { afterEach, expect, test, vi } from "vitest";
import { callApi } from "./api";

afterEach(() => vi.unstubAllGlobals());

test("sends the login token and body, and returns the answer", async () => {
  const fetch = vi.fn(async () => Response.json({ id: "1" }));
  vi.stubGlobal("fetch", fetch);

  expect(await callApi("token", "/v1/bots", { method: "POST", body: { name: "Cafe" } })).toEqual({
    id: "1",
  });
  expect(fetch).toHaveBeenCalledWith(
    expect.stringMatching(/\/v1\/bots$/),
    expect.objectContaining({
      method: "POST",
      body: '{"name":"Cafe"}',
      headers: expect.objectContaining({ Authorization: "Bearer token" }),
    }),
  );
});

test("throws the API's own message", async () => {
  const body = { error: { code: "key_rejected", message: "The provider rejected this key." } };
  vi.stubGlobal("fetch", async () => Response.json(body, { status: 400 }));
  await expect(callApi("token", "/v1/credentials")).rejects.toMatchObject({
    status: 400,
    message: "The provider rejected this key.",
  });
});

test("copes with an error that is not JSON", async () => {
  vi.stubGlobal("fetch", async () => new Response("Bad gateway", { status: 502 }));
  await expect(callApi("token", "/v1/me")).rejects.toThrow("Something went wrong");
});

test("accepts an empty answer", async () => {
  vi.stubGlobal("fetch", async () => new Response(null, { status: 204 }));
  expect(await callApi("token", "/v1/documents/1", { method: "DELETE" })).toBeUndefined();
});
