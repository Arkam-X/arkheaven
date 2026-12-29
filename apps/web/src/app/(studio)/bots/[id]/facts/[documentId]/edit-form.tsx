"use client";

import Link from "next/link";
import type { DocumentWithContent } from "@/lib/api";
import { useSave } from "@/lib/use-save";
import { updateDocument } from "../../../../actions";
import { FactFields } from "../../fact-form";

export function EditForm({ botId, document }: { botId: string; document: DocumentWithContent }) {
  const { submit, saving, error } = useSave(updateDocument.bind(null, botId, document.id));

  return (
    <form onSubmit={submit} className="mt-4 space-y-4">
      <FactFields
        kind={document.source_type}
        title={document.title}
        content={document.content}
      />
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <div className="flex gap-3">
        <button disabled={saving} className="button">
          {saving ? "Saving..." : "Save"}
        </button>
        <Link href={`/bots/${botId}`} className="button-plain">
          Cancel
        </Link>
      </div>
    </form>
  );
}
