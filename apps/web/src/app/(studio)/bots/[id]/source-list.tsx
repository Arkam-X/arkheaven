import Link from "next/link";
import type { Document } from "@/lib/api";
import { ActionButton } from "../../action-button";
import { deleteAllPages, deleteDocument, retryDocument } from "../../actions";

/** Everything the assistant knows, grouped by where it came from. */
export function SourceList({ botId, documents }: { botId: string; documents: Document[] }) {
  const typed = documents.filter(({ source_type }) => ["text", "qa"].includes(source_type));
  const files = documents.filter(({ source_type }) => source_type === "file");
  const pages = documents.filter(({ source_type }) => source_type === "page");

  return (
    <section className="mt-10">
      <h2 className="text-xl font-semibold">Added so far</h2>
      <Group botId={botId} name="Typed in" documents={typed} />
      <Group botId={botId} name="Files" documents={files} />
      <Group botId={botId} name="Website pages" documents={pages} />
      {pages.length > 1 && (
        <div className="-ml-2">
          <ActionButton
            action={deleteAllPages.bind(null, botId)}
            label="Delete all website pages"
            accessibleLabel="Delete all website pages"
            confirm={`Delete all ${pages.length} website pages? Your assistant will forget them.`}
          />
        </div>
      )}
    </section>
  );
}

function Group(props: { botId: string; name: string; documents: Document[] }) {
  if (!props.documents.length) return null;

  return (
    <>
      <h3 className="mt-4 font-medium">{props.name}</h3>
      <ul className="divide-y divide-neutral-200">
        {props.documents.map((document) => (
          <Source key={document.id} botId={props.botId} document={document} />
        ))}
      </ul>
    </>
  );
}

function Source({ botId, document }: { botId: string; document: Document }) {
  const { id, title, status, error, url } = document;
  const verb = document.source_type === "text" || document.source_type === "qa" ? "Edit" : "View";

  return (
    <li className="flex items-center justify-between gap-4 py-2">
      <div className="min-w-0">
        <p className="break-words">{title}</p>
        {url && <p className="text-sm break-all text-neutral-600">{url}</p>}
        {status === "pending" && <p className="text-neutral-600">Getting ready...</p>}
        {status === "ready" && <p className="text-brand">Ready</p>}
        {status === "failed" && <p className="text-red-700">{error}</p>}
      </div>
      <div className="flex shrink-0 flex-wrap justify-end">
        {status === "failed" && (
          <ActionButton
            action={retryDocument.bind(null, id)}
            label="Try again"
            accessibleLabel={`Try again: ${title}`}
          />
        )}
        {(verb === "Edit" || status === "ready") && (
          <Link
            href={`/bots/${botId}/facts/${id}`}
            aria-label={`${verb} ${title}`}
            className="flex min-h-11 items-center px-2 text-neutral-700 underline"
          >
            {verb}
          </Link>
        )}
        <ActionButton
          action={deleteDocument.bind(null, id)}
          label="Delete"
          accessibleLabel={`Delete ${title}`}
          confirm={`Delete "${title}"? Your assistant will forget it.`}
        />
      </div>
    </li>
  );
}
