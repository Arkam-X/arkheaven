import { expect, test, type Page } from "@playwright/test";
import { expectNoSidewaysScroll, logIn } from "./helpers";

/** Publishes a bot and returns the address of its chat page. */
async function publishBot(page: Page): Promise<string> {
  await logIn(page);
  await page.getByRole("radio", { name: "Cafe or restaurant" }).check();
  await page.getByLabel("Name your assistant").fill("Chai Junction");
  await page.getByRole("button", { name: "Create assistant" }).click();
  await page.getByRole("link", { name: "Behaviour" }).click();
  await page.getByLabel("Colour of the chat page").fill("#ffd54f");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await page.getByRole("button", { name: "Publish" }).click();
  const link = page.getByRole("link", { name: "Open chat page" });
  return (await link.getAttribute("href"))!;
}

test("visitors chat with a published bot", async ({ page, browser }) => {
  page.on("dialog", (dialog) => dialog.accept());
  const address = await publishBot(page);

  const visitor = await (await browser.newContext()).newPage(); // Not logged in.
  await visitor.goto(address);
  const chat = visitor.getByRole("log");
  const input = visitor.getByLabel("Your message");
  await expect(visitor).toHaveTitle("Chai Junction");
  await expect(visitor.getByRole("heading", { name: "Chai Junction" })).toBeVisible();
  await expect(visitor.getByText("You are chatting with an AI assistant.")).toBeVisible();
  await expect(chat).toContainText("Ask me about our menu");
  // Dark text on the owner's light yellow.
  await expect(visitor.getByRole("banner")).toHaveCSS("background-color", "rgb(255, 213, 79)");
  await expect(visitor.getByRole("banner")).toHaveCSS("color", "rgb(0, 0, 0)");

  // With the keyboard only.
  await input.focus();
  await visitor.keyboard.type("Do you deliver?");
  await visitor.keyboard.press("Tab");
  await visitor.keyboard.press("Enter");
  await expect(chat).toContainText("Yes, we");
  await expect(chat).toHaveAttribute("aria-busy", "true");
  await expect(chat).toContainText("Yes, we deliver within 5 km.");
  await expect(chat).toHaveAttribute("aria-busy", "false");
  await expect(input).toBeFocused();
  await expectNoSidewaysScroll(visitor);

  await visitor.reload();
  await expect(chat).toContainText("Yes, we deliver within 5 km.");

  const other = await (await browser.newContext()).newPage();
  await other.goto(address);
  await expect(other.getByLabel("Your message")).toBeEditable();
  await expect(other.getByRole("log")).not.toContainText("Do you deliver?");

  await visitor.getByRole("button", { name: "Start again" }).click();
  await visitor.reload();
  await expect(chat).toContainText("Ask me about our menu");
  await expect(chat).not.toContainText("Do you deliver?");

  await page.getByRole("link", { name: "Versions" }).click();
  await page.getByRole("button", { name: "Unpublish" }).click();
  await expect(page.getByText("Not published")).toBeVisible();
  await input.fill("Hello?");
  await input.press("Enter");
  await expect(chat).toContainText("This assistant is not available right now");
  await visitor.reload();
  await expect(visitor.getByRole("heading", { name: "not available right now" })).toBeVisible();

  expect((await visitor.goto("/c/unknown"))!.status()).toBe(404);
});

test("replies cannot run scripts or load images", async ({ page, browser }) => {
  const address = await publishBot(page);
  const visitor = await (await browser.newContext()).newPage();
  const outside: string[] = [];
  visitor.on("request", (request) => {
    if (request.url().includes("evil.test")) outside.push(request.url());
  });
  await visitor.goto(address);
  const chat = visitor.getByRole("log");
  await visitor.getByLabel("Your message").fill("attack");
  await visitor.getByRole("button", { name: "Send" }).click();
  await expect(chat.getByRole("link", { name: "menu" })).toHaveAttribute("rel", /noopener/);
  await expect(chat).toHaveAttribute("aria-busy", "false");

  await expect(chat.locator("strong")).toHaveText("Bold");
  await expect(chat).toContainText("<script>window.hacked=1</script>");
  await expect(chat.locator("img, script")).toHaveCount(0);
  await expect(chat.getByRole("link")).toHaveCount(1);
  expect(await visitor.evaluate(() => "hacked" in window)).toBe(false);
  expect(outside).toEqual([]);
});

test("a lost connection never gets a question answered twice", async ({ page, browser }) => {
  const address = await publishBot(page);
  const visitor = await (await browser.newContext()).newPage();
  await visitor.goto(address);
  const chat = visitor.getByRole("log");
  const ask = async (question: string) => {
    await visitor.getByLabel("Your message").fill(question);
    await visitor.getByRole("button", { name: "Send" }).click();
    await expect(chat).toContainText("The reply did not arrive");
    await visitor.unrouteAll();
    await visitor.getByRole("button", { name: "Try again" }).click();
  };

  // The question never reaches us.
  await visitor.route("**/messages", (route) => route.abort());
  await ask("Do you deliver?");
  await expect(chat).toContainText("Yes, we deliver within 5 km.");
  await expect(chat).toHaveAttribute("aria-busy", "false");

  // The question reaches us, but the reply gets lost on the way back.
  await visitor.route("**/messages", async (route) => {
    // This request is not sent by the browser, so it needs the real port. See playwright.config.ts.
    const reply = await route.fetch({ url: route.request().url().replace(":3000", ":3010") });
    expect(reply.status()).toBe(200);
    await route.abort();
  });
  await ask("And tomorrow?");
  await expect(chat.getByText("Yes, we deliver within 5 km.")).toHaveCount(2);
  await visitor.reload();
  await expect(chat.getByText("And tomorrow?")).toHaveCount(1);
  await expect(chat.getByText("Yes, we deliver within 5 km.")).toHaveCount(2);

  // The page was reloaded before the reply was saved.
  await visitor.route("**/messages", (route) =>
    route.fulfill({ json: [{ role: "user", content: "On Sunday?", sources: [] }] }),
  );
  await visitor.reload();
  await expect(chat).toContainText("The reply was lost. Please ask again.");
});

test("visitors leave their details when the bot cannot help", async ({ page, browser }) => {
  const address = await publishBot(page);
  const visitor = await (await browser.newContext()).newPage();
  await visitor.goto(address);
  const chat = visitor.getByRole("log");
  const input = visitor.getByLabel("Your message");
  await input.fill("Do you deliver?");
  await input.press("Enter");
  await expect(chat).toContainText("Yes, we deliver within 5 km.");
  await expect(chat).toHaveAttribute("aria-busy", "false");
  await expect(chat.getByRole("form")).toHaveCount(0);

  await input.fill("Is there parking?");
  await input.press("Enter");
  const form = chat.getByRole("form", { name: "Leave your details" });
  const submit = form.getByRole("button", { name: "Send my details" });
  await expect(form.getByLabel("Message")).toHaveValue("Is there parking?");
  await expect(form.getByRole("checkbox")).not.toBeChecked();
  await expectNoSidewaysScroll(visitor);

  const sent: number[] = [];
  visitor.on("response", (response) => {
    if (response.url().endsWith("/leads")) sent.push(response.status());
  });
  await form.getByLabel("Name").fill("Asha");
  await form.getByLabel("Phone or email").fill("12345");
  await submit.click(); // The box is not ticked, so the browser stops it.
  expect(sent).toEqual([]);
  await form.getByRole("checkbox").check();
  await submit.click();
  await expect(form.getByRole("alert")).toContainText("check your name, and your phone number");
  await form.getByLabel("Phone or email").fill("98765 43210");
  await submit.dblclick();
  await expect(chat).toContainText("Thank you.");
  await expect(form).toHaveCount(0);
  expect(sent).toEqual([422, 204]);

  await input.fill("Do you deliver?");
  await input.press("Enter");
  await expect(chat.getByText("Yes, we deliver within 5 km.")).toHaveCount(2);
  await expect(chat).toContainText("Thank you.");
  await expect(chat).toHaveAttribute("aria-busy", "false");

  // A visitor who reached a limit can still leave their details.
  await visitor.route("**/messages", (route) =>
    route.fulfill({ status: 429, json: { error: { code: "rate_limited", message: "Too many" } } }),
  );
  await input.fill("Do you cater?");
  await input.press("Enter");
  await expect(chat).toContainText("Too many");
  await form.getByLabel("Name").fill("Asha");
  await form.getByLabel("Phone or email").fill("asha@example.com");
  await form.getByRole("checkbox").check();
  await submit.click();
  await expect(chat.getByText("Thank you.")).toHaveCount(2);
  expect(sent).toEqual([422, 204, 204]);
});
