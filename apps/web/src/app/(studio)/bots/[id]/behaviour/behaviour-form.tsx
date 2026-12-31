"use client";

import type { Bot, Model } from "@/lib/api";
import { PROVIDERS } from "@/lib/providers";
import { useSave } from "@/lib/use-save";
import { saveBehaviour } from "../../../actions";

const TONES = [
  { id: "friendly", label: "Friendly", example: "Yes, we do! Delivery is free above ₹500." },
  { id: "professional", label: "Professional", example: "Yes. Delivery is free for orders above ₹500." },
  { id: "short", label: "Short", example: "Yes, free above ₹500." },
];
const LANGUAGES = [
  { id: "english", label: "English" },
  { id: "hindi", label: "Hindi (हिन्दी)" },
  { id: "hinglish", label: "Hinglish (Hindi in English letters)" },
];

const modelValue = (model: { provider: string; id: string } | null) =>
  model ? JSON.stringify({ provider: model.provider, id: model.id }) : "";

export function BehaviourForm({ bot, models }: { bot: Bot; models: Model[] }) {
  const { submit, saving, error, saved } = useSave(saveBehaviour.bind(null, bot.id));
  const { settings } = bot;
  const chosen = modelValue(settings.model);
  const chosenIsMissing = chosen !== "" && !models.some((model) => modelValue(model) === chosen);

  return (
    <form onSubmit={submit} className="space-y-8">
      <label className="block">
        <span className="font-medium">Name</span>
        <input name="name" required maxLength={80} defaultValue={settings.name} className="input" />
      </label>
      <label className="block">
        <span className="font-medium">First message visitors see</span>
        <textarea
          name="welcome_message"
          required
          maxLength={300}
          rows={2}
          defaultValue={settings.welcome_message}
          className="input"
        />
      </label>
      <label className="block">
        <span className="font-medium">Colour of the chat page</span>
        <input
          type="color"
          name="colour"
          defaultValue={settings.colour}
          className="mt-1 block h-11 w-20 cursor-pointer rounded-md border border-neutral-400 bg-white p-1"
        />
      </label>
      <fieldset>
        <legend className="font-medium">How should it talk?</legend>
        <div className="mt-2 space-y-3">
          {TONES.map(({ id, label, example }) => (
            <label key={id} className="flex gap-3">
              <input
                type="radio"
                name="tone"
                value={id}
                defaultChecked={settings.tone === id}
                className="mt-1 size-4 shrink-0 accent-brand"
              />
              <span>
                {label}
                <span className="block text-neutral-600">For example: {example}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend className="font-medium">Which languages can it use?</legend>
        <div className="mt-1">
          {LANGUAGES.map(({ id, label }) => (
            <label key={id} className="flex min-h-11 items-center gap-3">
              <input
                type="checkbox"
                name="languages"
                value={id}
                defaultChecked={settings.languages.includes(id)}
                className="size-4 shrink-0 accent-brand"
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      <label className="block">
        <span className="font-medium">What should it always or never do?</span>
        <textarea
          name="instructions"
          maxLength={4000}
          rows={6}
          defaultValue={settings.instructions}
          className="input"
        />
      </label>
      <details>
        <summary className="cursor-pointer py-2 font-medium">Advanced</summary>
        <label className="mt-2 block">
          <span className="font-medium">AI model</span>
          <select name="model" defaultValue={chosen} className="input">
            <option value="">Choose for me</option>
            {chosenIsMissing && <option value={chosen}>{settings.model!.id} (needs a key)</option>}
            {models.map((model) => (
              <option key={modelValue(model)} value={modelValue(model)}>
                {model.name} ({PROVIDERS[model.provider].name})
              </option>
            ))}
          </select>
        </label>
        <p className="mt-2 text-neutral-600">You can choose from models your saved keys can use.</p>
      </details>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {saved && !saving && <p role="status">Saved. Visitors see this once you publish.</p>}
      <button disabled={saving} className="button w-full sm:w-auto">
        {saving ? "Saving..." : "Save"}
      </button>
    </form>
  );
}
