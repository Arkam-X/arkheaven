const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

export type Me = { email: string; workspace: { id: string; name: string }; trial_replies_left: number };

export type BotSettings = {
  name: string;
  welcome_message: string;
  tone: "friendly" | "professional" | "short";
  instructions: string;
  languages: string[];
  model: { provider: string; id: string } | null;
};
export type Bot = {
  id: string;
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

export async function callApi<T>(token: string, path: string, options: Options = {}): Promise<T> {
  const { method = "GET", body, seconds = 10 } = options;
  const isFile = body instanceof Blob;
  const response = await fetch(`${API_URL}${path}`, {
    method,
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${token}`,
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

/** Starts a test chat reply. The caller passes the stream on to the browser. */
export function streamTestReply(token: string, botId: string, body: string, signal: AbortSignal) {
  return fetch(`${API_URL}/v1/bots/${botId}/test-messages`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body,
    signal,
  });
}
