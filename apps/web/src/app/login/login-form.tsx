"use client";

import { createBrowserClient } from "@supabase/ssr";
import { useState, type FormEvent } from "react";
import { SUPABASE_KEY, SUPABASE_URL } from "@/lib/supabase/config";

const callbackUrl = () => `${window.location.origin}/auth/callback`;

export function LoginForm() {
  const [email, setEmail] = useState("");
  const [status, setStatus] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState("");

  async function sendLink(event: FormEvent) {
    event.preventDefault();
    setError("");
    setStatus("sending");
    const { error } = await createBrowserClient(SUPABASE_URL, SUPABASE_KEY).auth.signInWithOtp({
      email,
      options: { emailRedirectTo: callbackUrl() },
    });
    setStatus(error ? "idle" : "sent");
    if (error) setError("We could not send the link. Wait a minute and try again.");
  }

  async function logInWithGoogle() {
    const { error } = await createBrowserClient(SUPABASE_URL, SUPABASE_KEY).auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: callbackUrl() },
    });
    if (error) setError("Google login is not available right now.");
  }

  if (status === "sent") {
    return (
      <p role="status" className="mt-8">
        Check <strong>{email}</strong> for a login link, and open it in this browser.
      </p>
    );
  }

  return (
    <form onSubmit={sendLink} className="mt-8 space-y-4">
      <label className="block">
        <span className="text-sm font-medium">Email</span>
        <input
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          className="mt-1 block w-full rounded-md border border-neutral-400 px-3 py-2"
        />
      </label>
      <button
        disabled={status === "sending"}
        className="w-full rounded-md bg-neutral-900 px-4 py-2 font-medium text-white disabled:opacity-60"
      >
        {status === "sending" ? "Sending..." : "Email me a login link"}
      </button>
      {process.env.NEXT_PUBLIC_GOOGLE_LOGIN === "true" && (
        <button
          type="button"
          onClick={logInWithGoogle}
          className="w-full rounded-md border border-neutral-400 px-4 py-2 font-medium"
        >
          Continue with Google
        </button>
      )}
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
    </form>
  );
}
