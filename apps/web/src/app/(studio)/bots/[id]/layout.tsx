import { getBot } from "@/lib/session";
import { Tabs } from "./tabs";

export default async function BotLayout({ children, params }: LayoutProps<"/bots/[id]">) {
  const { id } = await params;
  const bot = await getBot(id);

  return (
    <>
      <h1 className="text-2xl font-semibold break-words">{bot.settings.name}</h1>
      <Tabs botId={id} />
      {children}
    </>
  );
}
