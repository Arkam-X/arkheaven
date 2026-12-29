import { expect, test, type Page } from "@playwright/test";

const MAILBOX = "http://127.0.0.1:54324/api/v1";

async function logIn(page: Page) {
  const email = `test-${crypto.randomUUID()}@example.com`;
  await page.goto("/");
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Email me a login link" }).click();
  await expect(page.getByRole("status")).toContainText(email);

  let id = "";
  await expect(async () => {
    const found = await page.request.get(`${MAILBOX}/search?query=to:${email}`);
    id = (await found.json()).messages[0].ID;
  }).toPass();
  const mail = await (await page.request.get(`${MAILBOX}/message/${id}`)).json();
  await page.goto(mail.HTML.match(/href="([^"]+)"/)[1].replaceAll("&amp;", "&"));
}

async function expectNoSidewaysScroll(page: Page) {
  const extra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(extra).toBe(0);
}

test("an owner sets up an assistant and chats with it on a phone", async ({ page }) => {
  await logIn(page);

  await page.getByRole("radio", { name: "Cafe or restaurant" }).check();
  await page.getByLabel("Name your assistant").fill("Asha");
  await expectNoSidewaysScroll(page);
  await page.getByRole("button", { name: "Create assistant" }).click();
  await expect(page.getByRole("heading", { name: "Asha" })).toBeVisible();

  await page.getByLabel("Topic").fill("Delivery");
  await page.getByLabel("Details").fill("We deliver within 5 km.");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText("Ready", { exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByLabel("Topic")).toHaveValue("");
  await expectNoSidewaysScroll(page);

  await page.getByRole("link", { name: "Behaviour" }).click();
  await page.getByRole("radio", { name: "Short" }).check();
  await page.getByLabel("First message visitors see").fill("Namaste! Ask me anything.");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("radio", { name: "Short" })).toBeChecked();
  await expectNoSidewaysScroll(page);

  await page.getByRole("link", { name: "Try it" }).click();
  await expect(page.getByText("Free messages left: 10.")).toBeVisible();
  const chat = page.getByRole("log");
  await expect(chat).toContainText("Namaste! Ask me anything.");
  await page.getByLabel("Your message").fill("Do you deliver?");
  await page.getByRole("button", { name: "Send" }).click();
  // The reply appears while it is still being written.
  await expect(chat).toContainText("Yes, we");
  await expect(chat).toHaveAttribute("aria-busy", "true");
  await expect(chat).toContainText("Yes, we deliver within 5 km.");
  await expect(chat).toContainText("From your facts: Delivery");
  await expect(chat).toHaveAttribute("aria-busy", "false");
  await expect(page.getByText("Free messages left: 9.")).toBeVisible();

  await page.getByLabel("Your message").fill("Is there parking?");
  await page.getByLabel("Your message").press("Enter");
  await expect(chat).toContainText("asked for their contact details");
  await expectNoSidewaysScroll(page);

  await page.getByRole("button", { name: "Start again" }).click();
  await expect(chat).not.toContainText("parking");
});

test("an owner edits and deletes a fact, changes keys and logs out", async ({ page }) => {
  page.on("dialog", (dialog) => dialog.accept());
  await logIn(page);
  await page.getByRole("radio", { name: "Clinic" }).check();
  await page.getByLabel("Name your assistant").fill("Clinic help");
  await page.getByRole("button", { name: "Create assistant" }).click();

  await page.getByRole("radio", { name: "Question and answer" }).check();
  await page.getByLabel("Question", { exact: true }).fill("क्या पार्किंग है?");
  await page.getByRole("textbox", { name: "Answer", exact: true }).fill("हाँ, दुकान के पीछे।");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await page.getByRole("link", { name: "Edit क्या पार्किंग है?" }).click();
  await expect(page.getByLabel("Question", { exact: true })).toHaveValue("क्या पार्किंग है?");
  await page.getByRole("textbox", { name: "Answer", exact: true }).fill("नहीं।");
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByRole("link", { name: "Edit क्या पार्किंग है?" }).click();
  await expect(page.getByRole("textbox", { name: "Answer", exact: true })).toHaveValue("नहीं।");
  await page.getByRole("link", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "Delete क्या पार्किंग है?" }).click();
  await expect(page.getByText("क्या पार्किंग है?")).toBeHidden();

  await page.getByRole("link", { name: "Account" }).click();
  await expect(page.getByText("You have 10 free messages left.")).toBeVisible();
  await page.getByLabel("AI provider").selectOption("openrouter");
  await page.getByLabel("Key", { exact: true }).fill("bad-key-for-browser-tests");
  await page.getByRole("button", { name: "Save key" }).click();
  await expect(page.getByText("The provider rejected this key.")).toBeVisible();
  await page.getByLabel("Key", { exact: true }).fill("good-key-for-browser-tests");
  await page.getByRole("button", { name: "Save key" }).click();
  await expect(page.getByText("OpenRouter, ends in ests")).toBeVisible();
  await expect(page.getByLabel("AI provider")).toHaveValue("openrouter");
  await page.getByRole("button", { name: "Remove the OpenRouter key" }).click();
  await expect(page.getByText("ends in ests")).toBeHidden();

  // Adding a key ended the free messages, so the chat now asks for one.
  await page.getByRole("link", { name: "Arkheaven" }).click();
  await page.getByRole("link", { name: "Try it" }).click();
  await page.getByLabel("Key", { exact: true }).fill("good-key-for-browser-tests");
  await page.getByRole("button", { name: "Save key" }).click();
  await page.getByLabel("Your message").fill("Is there parking?");
  await page.getByLabel("Your message").press("Enter");
  await expect(page.getByRole("log")).toContainText("I do not know about parking.");
  await expect(page.getByText("Free messages left")).toBeHidden();

  await page.getByRole("link", { name: "Account" }).click();
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL("/login");
  await page.goto("/account");
  await expect(page).toHaveURL("/login");
});

test("an owner uploads files and imports a website", async ({ page }) => {
  page.on("dialog", (dialog) => dialog.accept());
  await logIn(page);
  await page.getByRole("radio", { name: "Shop" }).check();
  await page.getByLabel("Name your assistant").fill("Shop help");
  await page.getByRole("button", { name: "Create assistant" }).click();
  const ready = page.getByText("Ready", { exact: true });

  await page.getByRole("radio", { name: "File" }).check();
  const file = page.getByLabel("File", { exact: false }).and(page.locator("[type=file]"));
  await file.setInputFiles({
    name: "मेनू.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Samosa Rs 20"),
  });
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(ready).toBeVisible({ timeout: 20_000 });
  await expect(file).toHaveValue("");
  await page.getByRole("link", { name: "View मेनू.txt" }).click();
  await expect(page.getByText("Samosa Rs 20")).toBeVisible();
  await page.getByRole("link", { name: "Back" }).click();

  await page.getByRole("radio", { name: "File" }).check();
  await file.setInputFiles("../../services/api/tests/files/locked.pdf");
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByText("This PDF needs a password.")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByRole("button", { name: "Try again: locked.pdf" })).toBeVisible();
  await page.getByRole("button", { name: "Delete locked.pdf" }).click();
  await expect(page.getByText("locked.pdf")).toBeHidden();

  await file.setInputFiles({
    name: "big.txt",
    mimeType: "text/plain",
    buffer: Buffer.alloc(10 * 1024 * 1024 + 1, "a"),
  });
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByText("larger than 10 MB")).toBeVisible();
  await expectNoSidewaysScroll(page);

  await page.getByRole("radio", { name: "Website" }).check();
  await page.getByLabel("Website address").fill("www.nothing.test");
  await page.getByRole("button", { name: "Find pages" }).click();
  await expect(page.getByText("We could not open this page.")).toBeVisible({ timeout: 20_000 });
  await page.getByRole("button", { name: "Dismiss the pages of www.nothing.test" }).click();
  await expect(page.getByText("We could not open this page.")).toBeHidden();

  await page.getByLabel("Website address").fill("shop.test");
  await page.getByRole("button", { name: "Find pages" }).click();
  await expect(page.getByRole("checkbox", { name: "Menu" })).toBeChecked({ timeout: 20_000 });
  await expect(page.getByRole("checkbox", { name: "Book" })).toBeDisabled();
  await expect(page.getByText("This page needs JavaScript")).toBeVisible();
  await page.getByRole("checkbox", { name: "Offers" }).uncheck();
  await expectNoSidewaysScroll(page);
  await page.getByRole("button", { name: "Add 2 pages" }).click();
  await expect(page.getByRole("button", { name: "Add 2 pages" })).toBeHidden();
  await expect(ready).toHaveCount(3, { timeout: 20_000 });
  await expect(page.getByText("Offers")).toBeHidden();
  await page.getByRole("link", { name: "View Menu" }).click();
  await expect(page.getByText("Masala chai Rs 35")).toBeVisible();
  await page.getByRole("link", { name: "Back" }).click();

  await page.getByRole("button", { name: "Delete all website pages" }).click();
  await expect(ready).toHaveCount(1);
  await expect(page.getByText("मेनू.txt")).toBeVisible();
});

test("an owner publishes, goes back and unpublishes", async ({ page }) => {
  page.on("dialog", (dialog) => dialog.accept());
  await logIn(page);
  await page.getByRole("radio", { name: "Salon" }).check();
  await page.getByLabel("Name your assistant").fill("First name");
  await page.getByRole("button", { name: "Create assistant" }).click();

  await expect(page.getByText("Not published")).toBeVisible();
  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByText("Live", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Publish" })).toBeHidden();

  await page.getByRole("link", { name: "Behaviour" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Second name");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Visitors do not see your latest settings yet")).toBeVisible();
  await expectNoSidewaysScroll(page);
  await page.getByRole("button", { name: "Publish changes" }).click();
  await expect(page.getByText("Visitors do not see your latest settings yet")).toBeHidden();

  await page.getByRole("link", { name: "Versions" }).click();
  await expect(page.getByText("Version 2 · Live")).toBeVisible();
  await expectNoSidewaysScroll(page);
  await page.getByRole("button", { name: "Go back to version 1" }).click();
  await expect(page.getByText("Version 1 · Live")).toBeVisible();
  await expect(page.getByRole("heading", { name: "First name" })).toBeVisible();
  await page.getByRole("link", { name: "Behaviour" }).click();
  await expect(page.getByLabel("Name", { exact: true })).toHaveValue("First name");

  await page.getByRole("link", { name: "Versions" }).click();
  await page.getByRole("button", { name: "Unpublish" }).click();
  await expect(page.getByText("Not published")).toBeVisible();
  await expect(page.getByRole("button", { name: "Publish", exact: true })).toBeVisible();
});
