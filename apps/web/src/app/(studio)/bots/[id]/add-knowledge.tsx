"use client";

import { useState } from "react";
import { FactForm } from "./fact-form";
import { FileForm } from "./file-form";
import { WebsiteForm } from "./website-form";

const CHOICES = {
  text: "Information",
  qa: "Question and answer",
  file: "File",
  website: "Website",
};

type Choice = keyof typeof CHOICES;

export function AddKnowledge({ botId }: { botId: string }) {
  const [choice, setChoice] = useState<Choice>("text");

  return (
    <div className="mt-4 space-y-4">
      <fieldset className="grid grid-cols-2 gap-x-6 sm:flex">
        <legend className="sr-only">What are you adding?</legend>
        {Object.entries(CHOICES).map(([id, label]) => (
          <label key={id} className="flex min-h-11 items-center gap-2">
            <input
              type="radio"
              name="choice"
              checked={choice === id}
              onChange={() => setChoice(id as Choice)}
              className="size-4 shrink-0 accent-brand"
            />
            {label}
          </label>
        ))}
      </fieldset>
      {choice === "file" ? (
        <FileForm botId={botId} />
      ) : choice === "website" ? (
        <WebsiteForm botId={botId} />
      ) : (
        <FactForm botId={botId} kind={choice} />
      )}
    </div>
  );
}
