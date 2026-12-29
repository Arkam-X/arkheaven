"use client";

import Link from "next/link";
import type { DocumentWithContent } from "@/lib/api";
import { useSave } from "@/lib/use-save";
import { updateDocument } from "../../../../actions";
import { FactFields, type Kind } from "../../fact-form";

type Props = { botId: string; document: DocumentWithContent; kind: Kind };

export function EditForm({ botId, document, kind }: Props) {
  const { submit, saving, error } = useSave(updateDocument.bind(null, botId, document.id));

  return (
    <form onSubmit={submit} className="mt-4 space-y-4">
      <FactFields kind={kind} title={document.title} content={document.content} />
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
