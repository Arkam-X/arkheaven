import { gzipSync } from "node:zlib";
import { expect, test, type Page } from "@playwright/test";
import { expectNoSidewaysScroll, logIn } from "./helpers";

const ALLOWED = "http://cafe.test:5510";
const BLOCKED = "http://other.test:5510";

/** Publishes a bot that cafe.test may show, and returns its public ID. */
async function publishBot(page: Page): Promise<string> {
  await logIn(page);
  await page.getByRole("radio", { name: "Cafe or restaurant" }).check();
  await page.getByLabel("Name your assistant").fill("Chai Junction");
  await page.getByRole("button", { name: "Create assistant" }).click();
  await page.getByRole("link", { name: "Install" }).click();
  await page.getByLabel("Allowed websites").fill("not a website");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Write each website like www.example.com")).toBeVisible();
  await page.getByLabel("Allowed websites").fill("https://www.cafe.test/menu");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await expectNoSidewaysScroll(page);
  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByText("Live", { exact: true })).toBeVisible();
  return (await page.locator("pre").first().innerText()).match(/data-bot="([\w-]+)"/)![1];
}

test("the widget works on allowed websites only", async ({ page, browser }) => {
  const bot = await publishBot(page);
  // Simulating a sharper screen gives frames from another website the wrong size.
  const visitor = await (await browser.newContext({ deviceScaleFactor: 1 })).newPage();
  const chat = visitor.frameLocator("iframe");

  await visitor.goto(`${ALLOWED}/?bot=${bot}`);
  const button = visitor.getByRole("button", { name: "Chat with Chai Junction" });
  await expect(button).toBeVisible();
  await expect(button).toHaveCSS("background-color", "rgb(31, 41, 55)"); // Not the website's pink.
  await expect(visitor.locator("iframe")).toHaveCount(0); // Loads only when it is wanted.
  await button.press("Enter");
  await chat.getByLabel("Your message").fill("Do you deliver?");
  await visitor.waitForTimeout(700); // Chrome ignores taps on a frame that has only just appeared.
  await chat.getByRole("button", { name: "Send" }).tap();
  await expect(chat.getByRole("log")).toContainText("Yes, we deliver within 5 km.");
  await expectNoSidewaysScroll(visitor);

  await visitor.getByRole("button", { name: "Close chat" }).click();
  await expect(visitor.locator("iframe")).toBeHidden();
  await button.click();
  await expect(chat.getByRole("log")).toContainText("Yes, we deliver within 5 km.");

  await visitor.goto(`${ALLOWED}/?bot=${bot}&inline`);
  await expect(chat.getByRole("heading", { name: "Chai Junction" })).toBeVisible();
  await expect(visitor.getByRole("button", { name: "Chat with" })).toHaveCount(0);
  const [frame, end] = [visitor.locator("iframe"), visitor.getByText("The end of the page.")];
  expect((await frame.boundingBox())!.y).toBeLessThan((await end.boundingBox())!.y);

  const warned = visitor.waitForEvent("console", (message) => message.text().includes("Arkheaven"));
  await visitor.goto(`${BLOCKED}/?bot=${bot}`);
  expect((await warned).text()).toContain("not on the assistant's list");
  await expect(visitor.getByRole("button")).toHaveCount(0);

  // Copying the chat page into a frame, without our script, does not work either.
  for (const [site, path, shown] of [
    [ALLOWED, `/c/${bot}`, true],
    [BLOCKED, `/c/${bot}`, false],
    [ALLOWED, "/login", false],
  ] as const) {
    await visitor.goto(site);
    await visitor.evaluate((src) => {
      const frame = document.createElement("iframe");
      frame.src = src;
      frame.style.display = "block";
      document.body.append(frame);
      return new Promise((resolve) => (frame.onload = resolve));
    }, `http://localhost:3000${path}`);
    await expect(chat.getByRole("heading")).toHaveCount(shown ? 1 : 0);
  }
});

test("the widget script is small", async ({ request }) => {
  const script = await request.get("http://localhost:3010/widget.js");
  expect(script.status()).toBe(200);
  expect(gzipSync(await script.body()).length).toBeLessThan(15 * 1024);
});
