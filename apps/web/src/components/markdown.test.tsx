import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { Markdown } from "./markdown";

const render = (text: string) => renderToStaticMarkup(<Markdown text={text} />);

test("shows simple formatting and keeps line breaks", () => {
  const html = render("**Open** daily\n9 to 5\n\n- Tea\n- Coffee");
  expect(html).toContain("<strong>Open</strong> daily\n9 to 5</p>");
  expect(html).toContain("<li>Tea</li>");
});

test("shows HTML as text", () => {
  const html = render('<script>alert(1)</script>\n\nHi <img src="x" onerror="alert(1)">');
  expect(html).not.toMatch(/<(script|img)/);
  expect(html).toContain("&lt;script&gt;");
});

test("never loads images", () => {
  expect(render("![x](https://evil.test/x.png)")).not.toContain("evil.test");
});

test.each(["javascript:alert(1)", "data:text/html,x", "/login", "//evil.test"])(
  "does not link to %s",
  (address) => {
    const html = render(`[menu](${address})`);
    expect(html).not.toContain("<a");
    expect(html).toContain("menu");
  },
);

test("opens safe links in a new tab", () => {
  expect(render("[menu](https://cafe.test/menu)")).toMatch(
    /<a href="https:\/\/cafe.test\/menu" target="_blank" rel="noopener noreferrer nofollow"/,
  );
});
