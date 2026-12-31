import { headers } from "next/headers";
import { getBot } from "@/lib/session";
import { WebsitesForm } from "./websites-form";

export default async function InstallPage({ params }: PageProps<"/bots/[id]/install">) {
  const { id } = await params;
  const [bot, request] = await Promise.all([getBot(id), headers()]);
  const app = `${request.get("x-forwarded-proto") ?? "http"}://${request.get("host")}`;
  const tag = (extra = "") =>
    `<script async src="${app}/widget.js" data-bot="${bot.public_id}"${extra}></script>`;

  return (
    <>
      <h2 className="text-xl font-semibold">Put the chat on your website</h2>
      <WebsitesForm bot={bot} />
      <Code
        title="Chat button in the corner"
        help="Paste this just before </body>, on every page that should have the button."
        code={tag()}
      />
      <Code
        title="Chat inside a page"
        help="Paste this where the chat should appear."
        code={tag(" data-inline")}
      />
    </>
  );
}

function Code({ title, help, code }: { title: string; help: string; code: string }) {
  return (
    <section className="mt-8">
      <h3 className="font-medium">{title}</h3>
      <p className="text-neutral-600">{help}</p>
      <pre className="mt-2 rounded-md bg-neutral-100 p-3 text-sm break-all whitespace-pre-wrap select-all">
        {code}
      </pre>
    </section>
  );
}
