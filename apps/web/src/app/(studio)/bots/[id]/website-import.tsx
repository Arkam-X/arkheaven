import type { WebsiteImport } from "@/lib/api";
import { ActionButton } from "../../action-button";
import { dismissImport } from "../../actions";
import { PageChooser } from "./page-chooser";

/** What we found on a website, until the owner has chosen pages. */
export function WebsiteImportStatus({ site }: { site: WebsiteImport }) {
  if (site.status === "finding") {
    return (
      <p role="status" className="mt-6 break-words">
        Looking for pages on {site.url}. This can take a few minutes, and you can leave this page.
      </p>
    );
  }

  return (
    <section className="mt-10">
      <div className="flex items-center justify-between gap-4">
        <h2 className="min-w-0 text-xl font-semibold break-words">Pages on {site.url}</h2>
        <ActionButton
          action={dismissImport.bind(null, site.id)}
          label="Dismiss"
          accessibleLabel={`Dismiss the pages of ${site.url}`}
        />
      </div>
      {site.status === "failed" ? (
        <p className="mt-2 text-red-700">{site.error}</p>
      ) : (
        <PageChooser key={site.id} site={site} />
      )}
    </section>
  );
}
