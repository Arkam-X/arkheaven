import type { Model } from "@/lib/api";
import { apiGet, getBot } from "@/lib/session";
import { BehaviourForm } from "./behaviour-form";

export default async function BehaviourPage({ params }: PageProps<"/bots/[id]/behaviour">) {
  const { id } = await params;
  const [bot, models] = await Promise.all([getBot(id), apiGet<Model[]>("/v1/models")]);
  return <BehaviourForm bot={bot} models={models} />;
}
