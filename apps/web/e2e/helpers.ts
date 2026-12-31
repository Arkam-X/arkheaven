import { expect, type Page } from "@playwright/test";

const MAILBOX = "http://127.0.0.1:54324/api/v1";

export async function logIn(page: Page) {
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

export async function expectNoSidewaysScroll(page: Page) {
  const extra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(extra).toBe(0);
}
