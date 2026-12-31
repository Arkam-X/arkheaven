"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ChatWindow } from "@/components/chat-window";
import { useChat } from "@/lib/use-chat";

export function Chat(props: {
  botId: string;
  welcomeMessage: string;
  freeMessages?: number; // Left when the page loaded. Not set if the owner has a key.
}) {
  const router = useRouter();
  const [conversationId, setConversationId] = useState<string>();
  const [replies, setReplies] = useState(0);
  const { messages, setMessages, replying, send } = useChat({
    async ask(question) {
      const response = await fetch(`/bots/${props.botId}/test/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: question, conversation_id: conversationId }),
      });
      if (!response.redirected) return response;
      router.push("/login"); // The login has expired.
    },
    onEnd(event, id) {
      setConversationId(id);
      if (event === "done") setReplies((n) => n + 1);
    },
  });

  return (
    <>
      {props.freeMessages !== undefined && (
        <p className="mb-4">
          Free messages left: {Math.max(0, props.freeMessages - replies)}.{" "}
          <Link href="/account" className="underline">
            Add your own AI key
          </Link>{" "}
          to go on after that.
        </p>
      )}
      <ChatWindow
        messages={messages}
        welcomeMessage={props.welcomeMessage}
        replying={replying}
        onSend={send}
        onRestart={() => {
          setMessages([]);
          setConversationId(undefined);
        }}
        placeholder="Ask what a customer would ask"
        contactForm={() => (
          <p className="mt-2 text-sm text-neutral-600">
            A visitor would be asked for their contact details here.
          </p>
        )}
        className="h-[70dvh]"
      />
    </>
  );
}
