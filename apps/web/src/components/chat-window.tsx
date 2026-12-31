import { useRef, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import type { Message } from "@/lib/use-chat";
import { Markdown } from "./markdown";

/** The messages and the box to write in, for both the owner's test chat and visitors. */
export function ChatWindow(props: {
  messages: Message[];
  welcomeMessage: string;
  replying: boolean;
  onSend: (text: string) => void;
  onRetry?: () => void;
  onRestart: () => void;
  placeholder: string;
  /** What to show when the assistant could not help. Gets the visitor's question. */
  contactForm: (question: string, index: number) => ReactNode;
  className: string;
}) {
  const { messages, replying } = props;
  const lastForm = messages.findLastIndex((message) => message.contactForm === "open");
  // Not kept in state: React would then erase what a visitor typed before the page had started.
  const input = useRef<HTMLTextAreaElement>(null);

  function send(event?: FormEvent) {
    event?.preventDefault();
    const question = input.current!.value.trim();
    if (!question || replying) return;
    input.current!.value = "";
    props.onSend(question);
    input.current!.focus(); // The button is about to be disabled, which would lose the focus.
  }

  function sendOnEnter(event: KeyboardEvent) {
    // Enter also confirms a word in Hindi keyboards, and must not send then.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send();
    }
  }

  return (
    <section aria-label="Chat" className={`flex flex-col ${props.className}`}>
      <div className="flex items-center justify-between gap-4">
        <p className="text-neutral-600">You are chatting with an AI assistant. It can make mistakes.</p>
        <button
          onClick={props.onRestart}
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
        className="mt-2 flex min-h-0 grow flex-col-reverse overflow-y-auto rounded-md bg-neutral-100 p-3"
      >
        <div className="mb-auto space-y-3">
          <Bubble message={{ from: "assistant", text: props.welcomeMessage }} />
          {messages.map((message, index) => (
            <Bubble
              key={index}
              message={message}
              onRetry={index === messages.length - 1 ? props.onRetry : undefined}
            >
              {index === lastForm && props.contactForm(messages[index - 1].text, index)}
            </Bubble>
          ))}
        </div>
      </div>

      <form onSubmit={send} className="mt-3 flex items-end gap-2">
        <label className="grow">
          <span className="sr-only">Your message</span>
          <textarea
            ref={input}
            onKeyDown={sendOnEnter}
            maxLength={2000}
            rows={1}
            placeholder={props.placeholder}
            className="input field-sizing-content max-h-32 resize-none"
          />
        </label>
        <button disabled={replying} className="button">
          Send
        </button>
      </form>
    </section>
  );
}

function Bubble(props: { message: Message; onRetry?: () => void; children?: ReactNode }) {
  const { message } = props;
  if (message.from === "visitor") {
    return (
      <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-brand px-3 py-2 break-words whitespace-pre-wrap text-on-brand">
        {message.text}
      </p>
    );
  }
  const waiting = !message.text && !message.error;
  return (
    <div className="w-fit max-w-[85%] rounded-lg bg-white px-3 py-2 break-words">
      {waiting && <p className="text-neutral-600">Writing...</p>}
      {message.text && <Markdown text={message.text} />}
      {!!message.sources?.length && (
        <p className="mt-2 text-sm text-neutral-600">Source: {message.sources.join(", ")}</p>
      )}
      {message.error && <p role="alert" className="text-red-700">{message.error}</p>}
      {message.retry && props.onRetry && (
        <button onClick={props.onRetry} className="min-h-11 underline">
          Try again
        </button>
      )}
      {props.children}
      {message.contactForm === "sent" && (
        <p role="status" className="mt-3">
          Thank you. Your details are on their way to the business.
        </p>
      )}
    </div>
  );
}
