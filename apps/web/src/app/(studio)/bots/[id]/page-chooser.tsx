"use client";

import { useState } from "react";
import type { WebsiteImport } from "@/lib/api";
import { useSave } from "@/lib/use-save";
import { addPages } from "../../actions";

export function PageChooser({ site }: { site: WebsiteImport }) {
  const usable = site.pages.filter((page) => !page.problem).map((page) => page.url);
  const [chosen, setChosen] = useState(usable);
  const { submit, saving, error } = useSave(() => addPages(site.id, chosen));

  function toggle(url: string) {
    setChosen(chosen.includes(url) ? chosen.filter((other) => other !== url) : [...chosen, url]);
  }

  return (
    <form onSubmit={submit} className="mt-2">
      <p className="text-neutral-600">
        Untick pages your assistant does not need. Keep the first one: details from the top and
        bottom of your website, such as your address, are saved only with that page.
      </p>
      {usable.length > 1 && (
        <button
          type="button"
          onClick={() => setChosen(chosen.length ? [] : usable)}
          className="min-h-11 text-neutral-700 underline"
        >
          {chosen.length ? "Untick all" : "Tick all"}
        </button>
      )}
      <ul className="divide-y divide-neutral-200">
        {site.pages.map((page) => (
          <li key={page.url} className="py-2">
            <label className="flex min-h-11 items-center gap-3">
              <input
                type="checkbox"
                checked={chosen.includes(page.url)}
                disabled={page.problem !== null}
                onChange={() => toggle(page.url)}
                className="size-5 shrink-0 accent-brand"
              />
              <span className="min-w-0 break-words">
                {page.title}
                <span className="block text-sm break-all text-neutral-600">{page.url}</span>
                {page.problem && <span className="block text-sm text-red-700">{page.problem}</span>}
              </span>
            </label>
          </li>
        ))}
      </ul>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <button disabled={saving || !chosen.length} className="button mt-4 w-full sm:w-auto">
        {saving ? "Adding..." : `Add ${chosen.length} ${chosen.length === 1 ? "page" : "pages"}`}
      </button>
    </form>
  );
}
