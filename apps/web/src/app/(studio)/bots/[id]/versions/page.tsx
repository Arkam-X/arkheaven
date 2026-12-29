import type { Version } from "@/lib/api";
import { apiGet, getBot } from "@/lib/session";
import { ActionButton } from "../../../action-button";
import { rollBackBot, unpublishBot } from "../../../actions";

const DATE = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});

export default async function VersionsPage({ params }: PageProps<"/bots/[id]/versions">) {
  const { id } = await params;
  const [bot, versions] = await Promise.all([
    getBot(id),
    apiGet<Version[]>(`/v1/bots/${id}/versions`),
  ]);

  return (
    <>
      <h2 className="text-xl font-semibold">Versions</h2>
      <p className="mt-2 text-neutral-600">
        Each time you publish, we keep a copy of your settings. You can go back to any of them.
        Facts are not part of a version: changes to them reach visitors as soon as they are ready.
      </p>
      {versions.length === 0 && <p className="mt-4">You have not published yet.</p>}
      <ul className="mt-4 divide-y divide-neutral-200">
        {versions.map(({ number, published_at }) => (
          <li key={number} className="flex min-h-15 items-center justify-between gap-4 py-2">
            <div>
              <p>
                Version {number}
                {number === bot.live_version && <span className="text-brand"> · Live</span>}
              </p>
              <p className="text-neutral-600">{DATE.format(new Date(published_at))}</p>
            </div>
            {(number !== bot.live_version || bot.has_unpublished_changes) && (
              <ActionButton
                action={rollBackBot.bind(null, id, number)}
                label="Go back to this"
                accessibleLabel={`Go back to version ${number}`}
                confirm={
                  `Go back to version ${number}? Visitors will get these settings now. ` +
                  "Changes you have not published will be lost."
                }
              />
            )}
          </li>
        ))}
      </ul>
      {bot.live_version !== null && (
        <section className="mt-8">
          <h2 className="text-xl font-semibold">Take it offline</h2>
          <p className="mt-2 mb-3 text-neutral-600">
            Your assistant stops replying to visitors at once. Nothing is deleted, and you can
            publish again at any time.
          </p>
          <ActionButton
            action={unpublishBot.bind(null, id)}
            label="Unpublish"
            className="button-plain"
            confirm="Unpublish? Your assistant will stop replying to visitors."
          />
        </section>
      )}
    </>
  );
}
