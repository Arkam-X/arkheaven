import Link from "next/link";
import type { Credential, Document } from "@/lib/api";
import { apiGet, getBot } from "@/lib/session";
import { KeyForm } from "../../../key-form";
import { Chat } from "./chat";

export default async function TestPage({ params }: PageProps<"/bots/[id]/test">) {
  const { id } = await params;
  const [bot, keys, documents] = await Promise.all([
    getBot(id),
    apiGet<Credential[]>("/v1/credentials"),
    apiGet<Document[]>(`/v1/bots/${id}/documents`),
  ]);

  if (!keys.some((key) => key.status === "active")) {
    return (
      <>
        <h2 className="text-xl font-semibold">Add an AI key to start chatting</h2>
        <p className="mt-2 text-neutral-600">
          Your assistant needs an AI provider to write its replies. Create a key with one of these
          providers and paste it here.
        </p>
        <KeyForm />
      </>
    );
  }

  return (
    <>
      {!documents.some((document) => document.status === "ready") && (
        <p className="mb-4">
          Your assistant has no facts ready yet, so it cannot answer much.{" "}
          <Link href={`/bots/${id}`} className="underline">
            Add some facts
          </Link>
        </p>
      )}
      <Chat botId={id} welcomeMessage={bot.settings.welcome_message} />
    </>
  );
}
