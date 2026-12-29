import Link from "next/link";
import type { DocumentWithContent } from "@/lib/api";
import { apiGetOrNotFound } from "@/lib/session";
import { EditForm } from "./edit-form";

export default async function FactPage({ params }: PageProps<"/bots/[id]/facts/[documentId]">) {
  const { id, documentId } = await params;
  const document = await apiGetOrNotFound<DocumentWithContent>(`/v1/documents/${documentId}`);

  if (document.source_type === "text" || document.source_type === "qa") {
    return (
      <>
        <h2 className="text-xl font-semibold">Edit</h2>
        <EditForm botId={id} document={document} kind={document.source_type} />
      </>
    );
  }
  return (
    <>
      <h2 className="text-xl font-semibold break-words">{document.title}</h2>
      <p className="mt-2 text-neutral-600">
        This is the text your assistant reads. To change it,{" "}
        {document.source_type === "file"
          ? "delete this file and upload a new one."
          : "change your website and import it again."}
      </p>
      <p className="mt-4 break-words whitespace-pre-wrap">{document.content}</p>
      <Link href={`/bots/${id}`} className="button-plain mt-6">
        Back
      </Link>
    </>
  );
}
