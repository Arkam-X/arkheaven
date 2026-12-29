import { expect, test } from "vitest";
import { readEvents, type ServerEvent } from "./sse";

async function read(chunks: Uint8Array[]): Promise<ServerEvent[]> {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(chunk));
      controller.close();
    },
  });
  const events = [];
  for await (const event of readEvents(body)) events.push(event);
  return events;
}

const text = 'event: token\ndata: {"text":"नमस्ते"}\n\n: ping\n\nevent: done\r\ndata: {}\r\n\r\n';
const expected = [
  { event: "token", data: '{"text":"नमस्ते"}' },
  { event: "done", data: "{}" },
];

test("reads events and skips keep-alive comments", async () => {
  expect(await read([new TextEncoder().encode(text)])).toEqual(expected);
});

test("copes with events and letters split anywhere", async () => {
  const bytes = [...new TextEncoder().encode(text)].map((byte) => Uint8Array.of(byte));
  expect(await read(bytes)).toEqual(expected);
});

test("ignores an event that was cut off", async () => {
  expect(await read([new TextEncoder().encode('event: token\ndata: {"te')])).toEqual([]);
});
