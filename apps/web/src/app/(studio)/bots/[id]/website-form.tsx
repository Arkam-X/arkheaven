"use client";

import { useSave } from "@/lib/use-save";
import { startImport } from "../../actions";

export function WebsiteForm({ botId }: { botId: string }) {
  const { submit, saving, error } = useSave(startImport.bind(null, botId));

  return (
    <form onSubmit={submit} className="space-y-4">
      <label className="block">
        <span className="font-medium">Website address</span>
        <input
          name="url"
          required
          maxLength={2000}
          inputMode="url"
          autoCapitalize="none"
          placeholder="www.yourshop.in"
          className="input"
        />
        <span className="mt-1 block text-neutral-600">
          We look for up to 50 pages. You then choose which ones to use.
        </span>
      </label>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <button disabled={saving} className="button w-full sm:w-auto">
        {saving ? "Starting..." : "Find pages"}
      </button>
    </form>
  );
}
