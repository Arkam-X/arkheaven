"use client";

import type { Template } from "@/lib/api";
import { useSave } from "@/lib/use-save";
import { createBot } from "./actions";

export function NewBotForm({ templates }: { templates: Template[] }) {
  const { submit, saving, error } = useSave(createBot);

  return (
    <form onSubmit={submit} className="mt-6 space-y-6">
      <fieldset>
        <legend className="font-medium">What kind of business is it?</legend>
        <div className="mt-2 space-y-2">
          {templates.map((template) => (
            <label
              key={template.id}
              className="flex cursor-pointer gap-3 rounded-md border border-neutral-300 p-3 has-checked:border-brand has-checked:bg-brand/5"
            >
              <input
                type="radio"
                name="template"
                value={template.id}
                required
                className="mt-1 size-4 shrink-0 accent-brand"
              />
              <span>
                <span className="font-medium">{template.name}</span>
                <span className="block text-neutral-600">{template.settings.welcome_message}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <label className="block">
        <span className="font-medium">Name your assistant</span>
        <input name="name" required maxLength={80} placeholder="Asha from Sunrise Cafe" className="input" />
      </label>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <button disabled={saving} className="button w-full sm:w-auto">
        {saving ? "Creating..." : "Create assistant"}
      </button>
    </form>
  );
}
