import { streamTestReply } from "@/lib/api";
import { getToken } from "@/lib/session";

/** Passes the chat on to the API, so that the owner's login token stays on the server. */
export async function POST(request: Request, { params }: RouteContext<"/bots/[id]/test/messages">) {
  const { id } = await params;
  return streamTestReply(await getToken(), id, request);
}
