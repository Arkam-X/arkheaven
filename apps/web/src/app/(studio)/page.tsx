import { redirect } from "next/navigation";
import type { Bot, Template } from "@/lib/api";
import { apiGet } from "@/lib/session";
import { NewBotForm } from "./new-bot-form";

export default async function Home() {
  const [bots, templates] = await Promise.all([
    apiGet<Bot[]>("/v1/bots"),
    apiGet<Template[]>("/v1/templates"),
  ]);
  if (bots.length) redirect(`/bots/${bots[0].id}`); // Each workspace has one bot for now.

  return (
    <>
      <h1 className="text-2xl font-semibold">Create your assistant</h1>
      <p className="mt-2 text-neutral-600">
        It answers your customers using only the facts you give it.
      </p>
      <NewBotForm templates={templates} />
    </>
  );
}
