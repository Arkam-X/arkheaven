"use client";

import { useState } from "react";
import { useSave } from "@/lib/use-save";
import { PROVIDERS } from "@/lib/providers";
import { saveKey } from "./actions";

export function KeyForm() {
  const [savedCount, setSavedCount] = useState(0);
  const { submit, saving, error, saved } = useSave(saveKey, () => setSavedCount((n) => n + 1));
  const [provider, setProvider] = useState("gemini");

  return (
    <form onSubmit={submit} className="mt-4 space-y-4">
      <label className="block">
        <span className="font-medium">AI provider</span>
        <select
          name="provider"
          value={provider}
          onChange={(event) => setProvider(event.target.value)}
          className="input"
        >
          {Object.entries(PROVIDERS).map(([id, { name }]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <div>
        <label className="block">
          <span className="font-medium">Key</span>
          <input
            key={savedCount} // A new input, so the saved key is cleared.
            name="key"
            type="password"
            autoComplete="off"
            required
            minLength={20}
            maxLength={500}
            className="input"
          />
        </label>
        <a
          href={PROVIDERS[provider].keysUrl}
          target="_blank"
          rel="noreferrer"
          className="mt-1 inline-block py-2 underline"
        >
          Get a key from {PROVIDERS[provider].name}
        </a>
      </div>
      <p className="text-neutral-600">
        We store your key encrypted and never show it again. The provider bills you for its use.
      </p>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {saved && <p role="status">Key saved.</p>}
      <button disabled={saving} className="button w-full sm:w-auto">
        {saving ? "Checking the key..." : "Save key"}
      </button>
    </form>
  );
}
