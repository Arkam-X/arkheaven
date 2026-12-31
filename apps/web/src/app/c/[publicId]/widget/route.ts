import { mayEmbed } from "@/lib/embedding";
import { fetchPublicBot, isMissing, isNotLive } from "@/lib/public-bot";
import { textOn } from "@/lib/theme";

/** Tells the widget how to look. It calls this from the business's own website. */
export async function GET(request: Request, { params }: RouteContext<"/c/[publicId]/widget">) {
  try {
    const bot = await fetchPublicBot((await params).publicId);
    if (!mayEmbed(request.headers.get("Origin"), bot.allowed_domains)) {
      return refuse(403, "This website is not on the assistant's list of allowed websites.");
    }
    return Response.json(
      { name: bot.name, colour: bot.colour, text_colour: textOn(bot.colour) },
      {
        headers: {
          "Access-Control-Allow-Origin": "*",
          // Each page of the website asks for this. The answer depends on who asks.
          "Cache-Control": "private, max-age=300",
          Vary: "Origin",
        },
      },
    );
  } catch (error) {
    if (isMissing(error)) return refuse(404, "There is no assistant with this ID.");
    if (isNotLive(error)) return refuse(403, "This assistant is not published.");
    throw error;
  }
}

function refuse(status: number, message: string) {
  const headers = { "Access-Control-Allow-Origin": "*", "Cache-Control": "no-store" };
  return Response.json({ error: { message } }, { status, headers });
}
