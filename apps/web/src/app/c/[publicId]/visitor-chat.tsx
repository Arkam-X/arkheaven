"use client";

import { useEffect, useRef, useState } from "react";
import { ChatWindow } from "@/components/chat-window";
import { ContactForm, type Lead } from "@/components/contact-form";
import { headings, useChat, type Message } from "@/lib/use-chat";

type SavedMessage = { role: string; content: string; sources: { heading: string }[] };

export function VisitorChat(props: {
  publicId: string;
  channel: "link" | "widget";
  welcomeMessage: string;
  consentText: string;
}) {
  const address = `/c/${encodeURIComponent(props.publicId)}`;
  const storageKey = `chat:${props.publicId}`;
  const token = useRef<string | null>(null);
  const [ready, setReady] = useState(false);

  function setToken(value: string | null) {
    token.current = value;
    writeStorage(storageKey, value);
  }

  const withToken = () => ({ Authorization: `Bearer ${token.current}` });

  async function load(): Promise<Message[]> {
    if (!token.current) return [];
    const response = await fetch(`${address}/messages`, { headers: withToken() });
    if (response.status === 401) setToken(null); // It has expired.
    if (!response.ok) return [];
    const saved: SavedMessage[] = await response.json();
    const messages: Message[] = saved.map(({ role, content, sources }) => ({
      from: role === "user" ? "visitor" : "assistant",
      text: content,
      sources: headings(sources),
    }));
    // For example, the page was reloaded while the reply was being written.
    if (messages.at(-1)?.from === "visitor") {
      const error = "The reply was lost. Please ask again.";
      messages.push({ from: "assistant", text: "", error });
    }
    return messages;
  }

  async function ask(question: string, id: string): Promise<Response> {
    const isNew = !token.current;
    if (isNew) {
      const started = await fetch(`${address}/sessions`, {
        method: "POST",
        body: JSON.stringify({ channel: props.channel }),
      });
      if (!started.ok) return started;
      setToken((await started.json()).token);
    }
    const response = await fetch(`${address}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...withToken() },
      body: JSON.stringify({ id, text: question }),
    });
    if (response.status !== 401 || isNew) return response;
    setToken(null); // It has expired, so go on in a new conversation.
    return ask(question, id);
  }

  const leaveDetails = (lead: Lead) =>
    fetch(`${address}/leads`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...withToken() },
      body: JSON.stringify(lead),
    });

  const { messages, setMessages, replying, send, retry } = useChat({ ask, load });

  useEffect(() => {
    token.current = readStorage(storageKey);
    load()
      .then(setMessages)
      .catch(() => {}) // Only the earlier messages are missing. The visitor can still chat.
      .finally(() => setReady(true));
    // Runs once: the page never changes its bot.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <ChatWindow
      messages={messages}
      welcomeMessage={props.welcomeMessage}
      replying={replying || !ready}
      onSend={send}
      onRetry={retry}
      onRestart={() => {
        setMessages([]);
        setToken(null);
      }}
      placeholder="Type your question"
      contactForm={(question, index) => (
        <ContactForm
          key={index}
          question={question}
          consentText={props.consentText}
          onSubmit={leaveDetails}
          onSent={() =>
            setMessages((all) =>
              all.map((message, i) => (i === index ? { ...message, contactForm: "sent" } : message)),
            )
          }
        />
      )}
      className="h-full"
    />
  );
}

// Browsers can block storage on embedded pages. The chat then works until the page is closed.
function readStorage(key: string): string | null {
  try {
    return sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key: string, value: string | null) {
  try {
    if (value) sessionStorage.setItem(key, value);
    else sessionStorage.removeItem(key);
  } catch {}
}
