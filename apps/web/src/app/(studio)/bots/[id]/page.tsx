import Link from "next/link";
import type { Document } from "@/lib/api";
import { apiGet, getBot } from "@/lib/session";
import { ActionButton } from "../../action-button";
import { deleteDocument, retryDocument } from "../../actions";
import { FactForm } from "./fact-form";
import { RefreshWhile } from "./refresh-while";

export default async function FactsPage({ params }: PageProps<"/bots/[id]">) {
  const { id } = await params;
  await getBot(id); // Shows "not found" for a wrong address.
  const documents = await apiGet<Document[]>(`/v1/bots/${id}/documents`);

  return (
    <>
      <h2 className="text-xl font-semibold">What should it know?</h2>
      <p className="mt-2 text-neutral-600">
        Add your prices, timings, services and rules. It answers only from what you write here.
      </p>
      <FactForm botId={id} />

      {documents.length > 0 && (
        <section className="mt-10">
          <h2 className="text-xl font-semibold">Added so far</h2>
          <ul className="mt-2 divide-y divide-neutral-200">
            {documents.map((document) => (
              <li key={document.id} className="flex items-center justify-between gap-4 py-2">
                <div className="min-w-0">
                  <p className="break-words">{document.title}</p>
                  {document.status === "pending" && (
                    <p className="text-neutral-600">Getting ready...</p>
                  )}
                  {document.status === "ready" && <p className="text-brand">Ready</p>}
                  {document.status === "failed" && <p className="text-red-700">{document.error}</p>}
                </div>
                <div className="flex shrink-0">
                  {document.status === "failed" && (
                    <ActionButton
                      action={retryDocument.bind(null, document.id)}
                      label="Try again"
                      accessibleLabel={`Try again: ${document.title}`}
                    />
                  )}
                  {["text", "qa"].includes(document.source_type) && (
                    <Link
                      href={`/bots/${id}/facts/${document.id}`}
                      aria-label={`Edit ${document.title}`}
                      className="flex min-h-11 items-center px-2 text-neutral-700 underline"
                    >
                      Edit
                    </Link>
                  )}
                  <ActionButton
                    action={deleteDocument.bind(null, document.id)}
                    label="Delete"
                    accessibleLabel={`Delete ${document.title}`}
                    confirm={`Delete "${document.title}"? Your assistant will forget it.`}
                  />
                </div>
              </li>
            ))}
          </ul>
          <RefreshWhile active={documents.some(({ status }) => status === "pending")} />
          <Link href={`/bots/${id}/test`} className="button-plain mt-4 w-full sm:w-auto">
            Try your assistant
          </Link>
        </section>
      )}
    </>
  );
}
