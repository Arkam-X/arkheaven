"use client";

import type { Bot } from "@/lib/api";
import { useSave } from "@/lib/use-save";
import { saveWebsites } from "../../../actions";

export function WebsitesForm({ bot }: { bot: Bot }) {
  const { submit, saving, error, saved } = useSave(saveWebsites.bind(null, bot.id));

  return (
    <form onSubmit={submit} className="mt-4 space-y-3">
      <label className="block">
        <span className="font-medium">Allowed websites</span>
        <span className="block text-neutral-600">
          Only these can show your chat. Write one on each line, such as www.example.com.
        </span>
        <textarea
          name="websites"
          rows={3}
          defaultValue={bot.settings.allowed_domains.join("\n")}
          className="input"
        />
      </label>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {saved && !saving && <p role="status">Saved. This works once you publish.</p>}
      <button disabled={saving} className="button w-full sm:w-auto">
        {saving ? "Saving..." : "Save"}
      </button>
    </form>
  );
}
