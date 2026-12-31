import { useState } from "react";
import { newId } from "./new-id";
import { readEvents } from "./sse";

export type Message = {
  from: "visitor" | "assistant";
  text: string;
  sources?: string[];
  contactForm?: "open" | "sent";
  error?: string;
  retry?: { id: string; question: string }; // Set when we do not know if the question arrived.
};

type Options = {
  /** Sends a question. Returns nothing if there is no reply to show. */
  ask: (question: string, id: string) => Promise<Response | undefined>;
  onEnd?: (event: "done" | "error", conversationId: string) => void;
  /** Loads the saved conversation, for when a question sent again had already arrived. */
  load?: () => Promise<Message[]>;
};

const FAILED = "The reply did not arrive. Check your connection.";

export const headings = (sources: { heading: string }[]) => [
  ...new Set(sources.map((source) => source.heading)),
];

export function useChat({ ask, onEnd, load }: Options) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [replying, setReplying] = useState(false);

  /** Changes the last message, which is the reply being written. */
  function updateReply(change: (reply: Message) => Partial<Message>) {
    setMessages((all) => [...all.slice(0, -1), { ...all.at(-1)!, ...change(all.at(-1)!) }]);
  }

  async function send(question: string, id = newId()) {
    setReplying(true);
    setMessages((all) => [
      ...all,
      { from: "visitor", text: question },
      { from: "assistant", text: "" },
    ]);
    try {
      await receiveReply(question, id);
    } catch {
      updateReply(() => ({ error: FAILED, retry: { id, question } }));
    }
    setReplying(false);
  }

  /** Sends the last question again, with the same id so that it is never answered twice. */
  async function retry() {
    const { question, id } = messages.at(-1)!.retry!;
    setMessages((all) => all.slice(0, -2));
    await send(question, id);
  }

  async function receiveReply(question: string, id: string) {
    const response = await ask(question, id);
    if (!response) return;
    if (!response.ok) {
      const { error } = await response.json();
      if (error.code === "already_sent" && load) return setMessages(await load());
      // The bot is live but cannot answer: a limit was reached, or it has no AI key to use.
      const cannotAnswer = response.status === 429 || response.status === 503;
      return updateReply(() => ({
        error: error.message,
        contactForm: cannotAnswer ? "open" : undefined,
      }));
    }

    for await (const { event, data } of readEvents(response.body!)) {
      const value = JSON.parse(data);
      if (event === "token") updateReply((reply) => ({ text: reply.text + value.text }));
      if (event === "contact_form") updateReply(() => ({ contactForm: "open" }));
      if (event === "sources") updateReply(() => ({ sources: headings(value) }));
      if (event === "error") updateReply(() => ({ error: value.message, contactForm: "open" }));
      if (event === "done" || event === "error") return onEnd?.(event, value.conversation_id);
    }
    throw new Error("The connection closed early");
  }

  return { messages, setMessages, replying, send, retry };
}
