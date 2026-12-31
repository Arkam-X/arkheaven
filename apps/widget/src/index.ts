/**
 * Puts a chat on a business's own website:
 *
 *   <script async src="https://.../widget.js" data-bot="PUBLIC_ID"></script>
 *
 * Add data-inline to show the chat where the script is, instead of as a pop-up.
 */

type Look = { name: string; colour: string; text_colour: string };

// Only known while the script first runs.
const script = (document.currentScript ??
  document.querySelector("script[data-bot]")) as HTMLScriptElement | null;

async function start(script: HTMLScriptElement) {
  const { bot, inline } = script.dataset;
  const page = new URL(`/c/${encodeURIComponent(bot ?? "")}`, script.src).href;

  const response = await fetch(`${page}/widget`);
  if (!response.ok) {
    // Visitors see nothing. The owner finds the reason in the browser's console.
    const { error } = await response.json();
    return console.warn(`Arkheaven chat: ${error.message}`);
  }
  const look: Look = await response.json();
  if (inline !== undefined) script.after(createFrame(page, look, "width:100%;height:600px"));
  else addPopup(page, look);
}

function createFrame(page: string, look: Look, style: string) {
  const frame = document.createElement("iframe");
  frame.src = `${page}?widget`;
  frame.title = `Chat with ${look.name}`;
  frame.style.cssText = `display:block;box-sizing:border-box;border:1px solid #d4d4d4;border-radius:12px;background:#fff;${style}`;
  return frame;
}

function addPopup(page: string, look: Look) {
  // The shadow root keeps the website's own styles away from ours.
  const host = document.createElement("div");
  host.style.cssText = "all:initial;position:fixed;right:16px;bottom:16px;z-index:2147483647";
  const root = host.attachShadow({ mode: "open" });

  const button = document.createElement("button");
  button.type = "button";
  button.style.cssText = `display:flex;align-items:center;justify-content:center;width:56px;height:56px;margin:0 0 0 auto;padding:0;border:0;border-radius:50%;cursor:pointer;background:${look.colour};color:${look.text_colour};box-shadow:0 2px 10px rgba(0,0,0,.3)`;
  let frame: HTMLIFrameElement | undefined;

  function show(open: boolean) {
    // The chat only loads when a visitor first wants it.
    if (open && !frame) {
      frame = createFrame(
        page,
        look,
        "position:absolute;right:0;bottom:68px;width:min(380px,calc(100vw - 32px));height:min(600px,calc(100vh - 100px));height:min(600px,calc(100dvh - 100px));box-shadow:0 4px 24px rgba(0,0,0,.25)",
      );
      root.append(frame);
    }
    if (frame) frame.style.display = open ? "block" : "none";
    if (open) frame?.focus();
    button.setAttribute("aria-expanded", String(open));
    button.setAttribute("aria-label", open ? "Close chat" : `Chat with ${look.name}`);
    button.replaceChildren(
      icon(open ? "M6 6l12 12M18 6L6 18" : "M4 5h16v11H10l-5 4v-4H4z"),
    );
  }

  button.onclick = () => show(button.getAttribute("aria-expanded") !== "true");
  show(false);
  root.append(button);
  document.body.append(host);
}

function icon(path: string) {
  const create = (name: string, attributes: Record<string, string>) => {
    const element = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const key in attributes) element.setAttribute(key, attributes[key]);
    return element;
  };
  const svg = create("svg", { viewBox: "0 0 24 24", width: "26", height: "26", fill: "none" });
  svg.append(
    create("path", { d: path, stroke: "currentColor", "stroke-width": "2", "stroke-linejoin": "round" }),
  );
  svg.setAttribute("aria-hidden", "true");
  return svg;
}

function run() {
  if (script) start(script).catch(() => console.warn("Arkheaven chat: could not load"));
}

// In the <head>, the script can run before the page has a body to add to.
if (document.body) run();
else document.addEventListener("DOMContentLoaded", run);
