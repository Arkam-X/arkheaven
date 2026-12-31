const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

export type Me = { email: string; workspace: { id: string; name: string }; trial_replies_left: number };

export type BotSettings = {
  name: string;
  welcome_message: string;
  tone: "friendly" | "professional" | "short";
  instructions: string;
  languages: string[];
  model: { provider: string; id: string } | null;
  colour: string;
  allowed_domains: string[];
};
export type PublicBot = Pick<BotSettings, "name" | "welcome_message" | "colour" | "allowed_domains"> & {
  consent_text: string;
};
export type Bot = {
  id: string;
  public_id: string;
  settings: BotSettings;
  live_version: number | null;
  has_unpublished_changes: boolean;
};
export type Version = { number: number; published_at: string };
export type Template = { id: string; name: string; settings: BotSettings };
export type Document = {
  id: string;
  source_type: "text" | "qa" | "file" | "page";
  url: string | null;
  title: string;
  status: "pending" | "ready" | "failed";
  error: string | null;
};
export type DocumentWithContent = Document & { content: string };
export type WebsiteImport = {
  id: string;
  url: string;
  status: "finding" | "ready" | "failed";
  error: string | null;
  pages: { url: string; title: string; problem: string | null }[];
};
export type Credential = { id: string; provider: string; last4: string; status: string };
export type Model = { provider: string; id: string; name: string };

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

type Options = { method?: string; body?: unknown; seconds?: number };

export async function callApi<T>(
  token: string | null, // Null for what anyone may see.
  path: string,
  options: Options = {},
): Promise<T> {
  const { method = "GET", body, seconds = 10 } = options;
  const isFile = body instanceof Blob;
  const response = await fetch(`${API_URL}${path}`, {
    method,
    cache: "no-store",
    headers: {
      ...(token && { Authorization: `Bearer ${token}` }),
      "Content-Type": isFile ? "application/octet-stream" : "application/json",
    },
    body: isFile || body === undefined ? body : JSON.stringify(body),
    signal: AbortSignal.timeout(seconds * 1000),
  });
  if (!response.ok) {
    const answer = await response.json().catch(() => null);
    throw new ApiError(response.status, answer?.error?.message ?? "Something went wrong");
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

/** Starts a test chat reply, and passes it on to the browser as it is written. */
export async function streamTestReply(token: string, botId: string, request: Request) {
  const headers = { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };
  return passOn(request, `/v1/bots/${botId}/test-messages`, headers);
}

/** Passes on a call from the public chat page, which carries the visitor's own token. */
export function passToPublicApi(request: Request, path: string) {
  const headers = new Headers({ "Content-Type": "application/json" });
  // The API limits messages by address, so it needs the visitor's instead of ours.
  for (const name of ["Authorization", "X-Forwarded-For"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  return passOn(request, `/public/v1${path}`, headers);
}

async function passOn(request: Request, path: string, headers: HeadersInit): Promise<Response> {
  const reply = await fetch(`${API_URL}${path}`, {
    method: request.method,
    cache: "no-store",
    headers,
    body: request.method === "GET" ? undefined : (await request.text()) || "{}",
    signal: request.signal,
  });
  return new Response(reply.body, {
    status: reply.status,
    headers: {
      "Content-Type": reply.headers.get("Content-Type") ?? "application/json",
      // no-transform stops compression, which would hold the reply back.
      "Cache-Control": "no-store, no-transform",
    },
  });
}
