import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache, type CSSProperties } from "react";
import type { PublicBot } from "@/lib/api";
import { fetchPublicBot, isMissing, isNotLive } from "@/lib/public-bot";
import { textOn } from "@/lib/theme";
import { VisitorChat } from "./visitor-chat";

/** Null while the bot is not published. */
const getPublicBot = cache(async (publicId: string): Promise<PublicBot | null> => {
  try {
    return await fetchPublicBot(publicId);
  } catch (error) {
    if (isMissing(error)) notFound();
    if (isNotLive(error)) return null;
    throw error;
  }
});

export async function generateMetadata({ params }: PageProps<"/c/[publicId]">): Promise<Metadata> {
  const bot = await getPublicBot((await params).publicId);
  return { title: bot?.name ?? "Chat", description: "Chat with our AI assistant" };
}

export default async function ChatPage({ params, searchParams }: PageProps<"/c/[publicId]">) {
  const { publicId } = await params;
  const channel = "widget" in (await searchParams) ? "widget" : "link";
  const bot = await getPublicBot(publicId);
  if (!bot) {
    return (
      <main className="mx-auto max-w-xl px-4 py-16">
        <h1 className="text-2xl font-semibold">This assistant is not available right now</h1>
        <p className="mt-2 text-neutral-600">Please try again later.</p>
      </main>
    );
  }

  const theme = { "--color-brand": bot.colour, "--color-on-brand": textOn(bot.colour) };
  return (
    <div style={theme as CSSProperties} className="flex h-dvh flex-col">
      <header className="bg-brand text-on-brand">
        <h1 className="mx-auto max-w-2xl truncate px-4 py-3 text-lg font-semibold">{bot.name}</h1>
      </header>
      <main className="mx-auto min-h-0 w-full max-w-2xl grow px-4 py-3">
        <VisitorChat
          publicId={publicId}
          channel={channel}
          welcomeMessage={bot.welcome_message}
          consentText={bot.consent_text}
        />
      </main>
    </div>
  );
}
