// A stand-in for a business's website, to try the widget on:
//   pnpm --filter widget sample
//   http://127.0.0.1:5500/?bot=PUBLIC_ID          pop-up
//   http://127.0.0.1:5500/?bot=PUBLIC_ID&inline   inside the page
import { createServer } from "node:http";

const PORT = process.env.PORT ?? 5500;
const APP = process.env.APP_URL ?? "http://localhost:3000";

createServer((request, response) => {
  const query = new URL(request.url, "http://sample").searchParams;
  const bot = (query.get("bot") ?? "").replace(/[^\w-]/g, "");
  const inline = query.has("inline") ? " data-inline" : "";
  response.setHeader("Content-Type", "text/html; charset=utf-8");
  response.end(`<!doctype html>
<html lang="en">
  <meta name="viewport" content="width=device-width">
  <title>Sample website</title>
  <style>button { background: hotpink !important; width: 100% } iframe { display: none }</style>
  <h1>Sample website</h1>
  <p>A business's own page, with styles that must not reach the chat.</p>
  <script async src="${APP}/widget.js" data-bot="${bot}"${inline}></script>
  <p>The end of the page.</p>
</html>`);
}).listen(PORT, () => console.log(`http://127.0.0.1:${PORT}/?bot=PUBLIC_ID`));
