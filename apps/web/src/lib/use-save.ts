import { unstable_rethrow } from "next/navigation";
import { useState, useTransition, type FormEvent } from "react";

export type Result = { error?: string };

/** Runs a server action from a form. Unlike <form action>, it keeps the typed text on failure. */
export function useSave(
  action: (form: FormData) => Promise<Result>,
  onSaved?: () => void,
) {
  const [result, setResult] = useState<Result>();
  const [saving, startSaving] = useTransition();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    startSaving(async () => {
      try {
        const answer = await action(form);
        setResult(answer);
        if (!answer.error) onSaved?.();
      } catch (error) {
        unstable_rethrow(error); // Redirects are thrown as errors.
        setResult({ error: "We could not save this. Check your connection and try again." });
      }
    });
  }

  return { submit, saving, error: result?.error, saved: result !== undefined && !result.error };
}
