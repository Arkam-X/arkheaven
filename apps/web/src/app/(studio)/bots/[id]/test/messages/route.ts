import { streamTestReply } from "@/lib/api";
import { getToken } from "@/lib/session";

/** Passes the chat on to the API, so that the owner's login token stays on the server. */
export async function POST(request: Request, { params }: RouteContext<"/bots/[id]/test/messages">) {
  const { id } = await params;
  const reply = await streamTestReply(await getToken(), id, await request.text(), request.signal);
  return new Response(reply.body, {
    status: reply.status,
    headers: {
      "Content-Type": reply.headers.get("Content-Type") ?? "application/json",
      // no-transform stops compression, which would hold the reply back.
      "Cache-Control": "no-store, no-transform",
    },
  });
}
