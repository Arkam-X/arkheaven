import Link from "next/link";
import type { Document, WebsiteImport } from "@/lib/api";
import { apiGet, getBot } from "@/lib/session";
import { AddKnowledge } from "./add-knowledge";
import { RefreshWhile } from "./refresh-while";
import { SourceList } from "./source-list";
import { WebsiteImportStatus } from "./website-import";

export default async function FactsPage({ params }: PageProps<"/bots/[id]">) {
  const { id } = await params;
  await getBot(id); // Shows "not found" for a wrong address.
  const [documents, [site]] = await Promise.all([
    apiGet<Document[]>(`/v1/bots/${id}/documents`),
    apiGet<WebsiteImport[]>(`/v1/bots/${id}/imports`),
  ]);
  const waiting =
    site?.status === "finding" || documents.some(({ status }) => status === "pending");

  return (
    <>
      <h2 className="text-xl font-semibold">What should it know?</h2>
      <p className="mt-2 text-neutral-600">
        Add your prices, timings, services and rules. It answers only from what you add here.
      </p>
      <AddKnowledge botId={id} />
      {site && <WebsiteImportStatus site={site} />}

      {documents.length > 0 && (
        <>
          <SourceList botId={id} documents={documents} />
          <Link href={`/bots/${id}/test`} className="button-plain mt-4 w-full sm:w-auto">
            Try your assistant
          </Link>
        </>
      )}
      <RefreshWhile active={waiting} />
    </>
  );
}
