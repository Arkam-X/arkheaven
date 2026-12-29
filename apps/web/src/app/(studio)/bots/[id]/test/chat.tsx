"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent, type KeyboardEvent } from "react";
import { readEvents } from "@/lib/sse";

type Message = {
  from: "visitor" | "assistant";
  text: string;
  sources?: string[];
  contactForm?: boolean;
  error?: string;
};

const FAILED = "The reply did not arrive. Please try again.";

export function Chat(props: {
  botId: string;
  welcomeMessage: string;
  freeMessages?: number; // Left when the page loaded. Not set if the owner has a key.
}) {
  const router = useRouter();
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversationId, setConversationId] = useState<string>();
  const [text, setText] = useState("");
  const [replying, setReplying] = useState(false);
  const [replies, setReplies] = useState(0);

  /** Changes the last message, which is the reply being written. */
  function updateReply(change: (reply: Message) => Partial<Message>) {
    setMessages((all) => [...all.slice(0, -1), { ...all.at(-1)!, ...change(all.at(-1)!) }]);
  }

  async function send(event?: FormEvent) {
    event?.preventDefault();
    const question = text.trim();
    if (!question || replying) return;
    setText("");
    setReplying(true);
    setMessages((all) => [
      ...all,
      { from: "visitor", text: question },
      { from: "assistant", text: "" },
    ]);
    try {
      await receiveReply(question);
    } catch {
      updateReply(() => ({ error: FAILED }));
    }
    setReplying(false);
  }

  async function receiveReply(question: string) {
    const response = await fetch(`/bots/${props.botId}/test/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: question, conversation_id: conversationId }),
    });
    if (response.redirected) return router.push("/login"); // The login has expired.
    if (!response.ok) {
      const { error } = await response.json();
      return updateReply(() => ({ error: error.message }));
    }

    let finished = false;
    for await (const { event, data } of readEvents(response.body!)) {
      const value = JSON.parse(data);
      if (event === "token") updateReply((reply) => ({ text: reply.text + value.text }));
      if (event === "contact_form") updateReply(() => ({ contactForm: true }));
      if (event === "error") updateReply(() => ({ error: value.message }));
      if (event === "done") setReplies((n) => n + 1);
      if (event === "sources") {
        const headings = value.map((source: { heading: string }) => source.heading);
        updateReply(() => ({ sources: [...new Set<string>(headings)] }));
      }
      if (event === "done" || event === "error") {
        setConversationId(value.conversation_id);
        finished = true;
      }
    }
    if (!finished) updateReply(() => ({ error: FAILED }));
  }

  function sendOnEnter(event: KeyboardEvent) {
    // Enter also confirms a word in Hindi keyboards, and must not send then.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send();
    }
  }

  return (
    <section aria-label="Test chat">
      {props.freeMessages !== undefined && (
        <p className="mb-4">
          Free messages left: {Math.max(0, props.freeMessages - replies)}.{" "}
          <Link href="/account" className="underline">
            Add your own AI key
          </Link>{" "}
          to go on after that.
        </p>
      )}
      <div className="flex items-center justify-between gap-4">
        <p className="text-neutral-600">You are chatting with an AI assistant. It can make mistakes.</p>
        <button
          onClick={() => {
            setMessages([]);
            setConversationId(undefined);
          }}
          disabled={replying || !messages.length}
          className="min-h-11 shrink-0 underline disabled:opacity-50"
        >
          Start again
        </button>
      </div>

      {/* Reversing the outer box keeps the newest message in view while it grows. */}
      <div
        tabIndex={0}
        aria-label="Messages"
        role="log"
        aria-busy={replying}
        className="mt-2 flex h-[55dvh] flex-col-reverse overflow-y-auto rounded-md bg-neutral-100 p-3"
      >
        <div className="mb-auto space-y-3">
          <Bubble message={{ from: "assistant", text: props.welcomeMessage }} />
          {messages.map((message, index) => (
            <Bubble key={index} message={message} />
          ))}
        </div>
      </div>

      <form onSubmit={send} className="mt-3 flex items-end gap-2">
        <label className="grow">
          <span className="sr-only">Your message</span>
          <textarea
            value={text}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={sendOnEnter}
            maxLength={2000}
            rows={1}
            placeholder="Ask what a customer would ask"
            className="input field-sizing-content max-h-32 resize-none"
          />
        </label>
        <button disabled={replying || !text.trim()} className="button">
          Send
        </button>
      </form>
    </section>
  );
}

function Bubble({ message }: { message: Message }) {
  if (message.from === "visitor") {
    return (
      <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-brand px-3 py-2 break-words whitespace-pre-wrap text-white">
        {message.text}
      </p>
    );
  }
  const waiting = !message.text && !message.error;
  return (
    <div className="w-fit max-w-[85%] rounded-lg bg-white px-3 py-2 break-words">
      {waiting && <p className="text-neutral-600">Writing...</p>}
      {message.text && <p className="whitespace-pre-wrap">{message.text}</p>}
      {message.sources && (
        <p className="mt-2 text-sm text-neutral-600">From your facts: {message.sources.join(", ")}</p>
      )}
      {message.contactForm && (
        <p className="mt-2 text-sm text-neutral-600">
          A visitor would be asked for their contact details here.
        </p>
      )}
      {message.error && <p role="alert" className="text-red-700">{message.error}</p>}
    </div>
  );
}
