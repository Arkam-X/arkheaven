"use client";

import { useState } from "react";
import { useSave } from "@/lib/use-save";
import { addDocument } from "../../actions";

const KINDS = {
  text: {
    label: "Information",
    title: "Topic",
    titleExample: "Delivery",
    content: "Details",
    contentExample: "We deliver within 5 km. Delivery is free above ₹500, otherwise ₹40.",
  },
  qa: {
    label: "Question and answer",
    title: "Question",
    titleExample: "Do you have parking?",
    content: "Answer",
    contentExample: "Yes, there is free parking behind the shop.",
  },
};

export type Kind = keyof typeof KINDS;

export function FactForm({ botId }: { botId: string }) {
  const [kind, setKind] = useState<Kind>("text");
  const [addedCount, setAddedCount] = useState(0);
  const { submit, saving, error } = useSave(addDocument.bind(null, botId), () =>
    setAddedCount((n) => n + 1),
  );

  return (
    <form onSubmit={submit} className="mt-4 space-y-4">
      <input type="hidden" name="source_type" value={kind} />
      <fieldset className="flex flex-wrap gap-x-6">
        <legend className="sr-only">What are you adding?</legend>
        {Object.entries(KINDS).map(([id, { label }]) => (
          <label key={id} className="flex min-h-11 items-center gap-2">
            <input
              type="radio"
              checked={kind === id}
              onChange={() => setKind(id as Kind)}
              className="size-4 shrink-0 accent-brand"
            />
            {label}
          </label>
        ))}
      </fieldset>
      {/* A new key empties the fields once the fact is added. */}
      <FactFields key={addedCount} kind={kind} />
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <button disabled={saving} className="button w-full sm:w-auto">
        {saving ? "Adding..." : "Add"}
      </button>
    </form>
  );
}

export function FactFields(props: { kind: Kind; title?: string; content?: string }) {
  const words = KINDS[props.kind];

  return (
    <>
      <label className="block">
        <span className="font-medium">{words.title}</span>
        <input
          name="title"
          required
          maxLength={300}
          defaultValue={props.title}
          placeholder={words.titleExample}
          className="input"
        />
      </label>
      <label className="block">
        <span className="font-medium">{words.content}</span>
        <textarea
          name="content"
          required
          maxLength={20000}
          rows={5}
          defaultValue={props.content}
          placeholder={words.contentExample}
          className="input field-sizing-content max-h-[60dvh] min-h-36"
        />
      </label>
    </>
  );
}
