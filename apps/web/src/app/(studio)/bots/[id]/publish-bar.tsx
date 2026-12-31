import Link from "next/link";
import type { Bot } from "@/lib/api";
import { ActionButton } from "../../action-button";
import { publishBot } from "../../actions";

/** Says whether visitors can use the assistant, and whether they see the latest settings. */
export function PublishBar({ bot }: { bot: Bot }) {
  const live = bot.live_version !== null;

  return (
    <div className="mt-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
      <p>
        {live ? (
          <span className="font-medium text-brand">Live</span>
        ) : (
          <span className="font-medium">Not published</span>
        )}
        {live && bot.has_unpublished_changes && (
          <span className="text-neutral-600"> · Visitors do not see your latest settings yet</span>
        )}
      </p>
      <div className="flex items-center gap-2">
        {live && (
          <a
            href={`/c/${bot.public_id}`}
            target="_blank"
            className="flex min-h-11 items-center px-2 text-neutral-700 underline"
          >
            Open chat page
          </a>
        )}
        <Link
          href={`/bots/${bot.id}/versions`}
          className="flex min-h-11 items-center px-2 text-neutral-700 underline"
        >
          Versions
        </Link>
        {bot.has_unpublished_changes && (
          <ActionButton
            action={publishBot.bind(null, bot.id)}
            label={live ? "Publish changes" : "Publish"}
            className="button"
          />
        )}
      </div>
    </div>
  );
}
