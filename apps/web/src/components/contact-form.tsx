import { useState, type FormEvent } from "react";
import { newId } from "@/lib/new-id";

export type Lead = { id: string; name: string; contact: string; message: string; consent: boolean };

/** Lets a visitor leave their details for the business. */
export function ContactForm(props: {
  question: string;
  consentText: string;
  onSubmit: (lead: Lead) => Promise<Response>;
  onSent: () => void;
}) {
  const [id] = useState(newId); // Stays the same when sent again, so it is only saved once.
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string>();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name));
    setSending(true);
    setError(undefined);
    try {
      const response = await props.onSubmit({
        id,
        name: text("name"),
        contact: text("contact"),
        message: text("message"),
        consent: form.has("consent"),
      });
      if (response.ok) return props.onSent();
      setError(
        response.status === 422
          ? "Please check your name, and your phone number or email."
          : (await response.json()).error.message,
      );
    } catch {
      setError("We could not send this. Check your connection and try again.");
    }
    setSending(false);
  }

  return (
    <form onSubmit={submit} aria-label="Leave your details" className="mt-3 space-y-3">
      <p>Leave your details, and the business can get back to you.</p>
      <label className="block">
        Name
        <input name="name" required maxLength={100} autoComplete="name" className="input" />
      </label>
      <label className="block">
        Phone or email
        <input name="contact" required maxLength={254} className="input" />
      </label>
      <label className="block">
        Message
        <textarea
          name="message"
          maxLength={2000}
          rows={2}
          defaultValue={props.question}
          className="input"
        />
      </label>
      <label className="flex gap-3">
        <input
          type="checkbox"
          name="consent"
          required
          className="mt-1 size-4 shrink-0 accent-brand"
        />
        {props.consentText}
      </label>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <button disabled={sending} className="button w-full">
        {sending ? "Sending..." : "Send my details"}
      </button>
    </form>
  );
}
