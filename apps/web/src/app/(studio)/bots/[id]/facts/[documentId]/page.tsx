import { notFound } from "next/navigation";
import type { DocumentWithContent } from "@/lib/api";
import { apiGetOrNotFound } from "@/lib/session";
import { EditForm } from "./edit-form";

export default async function EditFactPage({
  params,
}: PageProps<"/bots/[id]/facts/[documentId]">) {
  const { id, documentId } = await params;
  const document = await apiGetOrNotFound<DocumentWithContent>(`/v1/documents/${documentId}`);
  // Files and website pages are replaced, not edited.
  if (document.source_type === "file" || document.source_type === "page") notFound();

  return (
    <>
      <h2 className="text-xl font-semibold">Edit</h2>
      <EditForm botId={id} document={document} kind={document.source_type} />
    </>
  );
}
