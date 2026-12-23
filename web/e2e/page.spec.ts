/** Goes through the page in a real browser, with fixed replies in place of the server. */
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const dates = { published_on: "2025-03-10", file_changed_on: null, publisher_note: null };
const source = (version: string, text: string, status: string, from: string, to: string | null) => ({
  document: "approvals-policy", title: "Approvals Policy", version, heading: "Who can approve a bid", page: 1, place: 0, text,
  source_name: "Company policies", authority: 3, owner: "Owen Price", url: null, licence: null, synthetic: true, status,
  valid_from: from, valid_to: to, ...dates,
});
const NOW = "Over £250,000 the Commercial Director must sign.";
// The same words also stand earlier, inside another number. Only the second place is the quote.
const BEFORE = "Once it was 1,100,000 pounds. Later it was 100,000 pounds.";
const QUOTE = "100,000 pounds";
const AT = BEFORE.lastIndexOf(QUOTE);
const REPLIES: Record<string, unknown> = {
  people: { notice: "Signing in is simulated.", people: [{ key: "jo", name: "Jo Ellis", role: "Site supervisor", workspaces: [{ key: "bids", name: "Bids" }] }, { key: "priya", name: "Priya Shah", role: "Bid writer", workspaces: [{ key: "bids", name: "Bids" }] }] },
  sources: [{ name: "Company policies", kind: "files", authority: 3, documents: 22, checked_at: "2026-12-22T10:00:00Z" }],
  ask: {
    state: "passages only", why: "switched off", lines: [], removed: {}, checked_on: "2026-12-22", milliseconds: 900,
    closest: [{ source: 0, start: 0, end: NOW.length, lead: "" }, { source: 1, start: AT, end: AT + QUOTE.length, lead: "Older limits:" }],
    sources: [source("Version 2", NOW, "current", "2025-04-01", null), source("Version 1", BEFORE, "replaced", "2023-01-01", "2025-03-31")],
  },
  documents: {
    key: "approvals-policy", title: "Approvals Policy", source_name: "Company policies", owner: null, url: null, licence: null, synthetic: true,
    versions: [
      { label: "Version 2", status: "current", valid_from: "2025-04-01", valid_to: null, ...dates, passages: [{ place: 0, heading: "Who", page: 1, text: NOW }] },
      { label: "Version 1", status: "replaced", valid_from: "2023-01-01", valid_to: "2025-03-31", ...dates, passages: [{ place: 0, heading: "Who", page: 1, text: BEFORE }] },
    ],
  },
};

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes[0]?.html}`)).toEqual([]);
}

test("ask, open the document, close it and look at the sources", async ({ page }) => {
  const errors: Error[] = [];
  page.on("pageerror", (e) => errors.push(e));
  await page.route("**/api/**", (route) => route.fulfill({ json: REPLIES[new URL(route.request().url()).pathname.split("/")[2]!] }));
  await page.goto("/");
  await expect(page.getByLabel("What do you need to know?")).toBeVisible();
  await accessible(page);

  await page.getByRole("button", { name: "Who has to sign off a bid worth £300,000?" }).click();
  const answer = page.getByRole("article");
  await expect(answer.getByText(NOW).first()).toBeVisible();
  await expect(answer.getByText("From a version that does not apply today")).toHaveCount(1);
  await expect(page.getByLabel("Versions that do not apply today")).toContainText("Ended on 31 March 2025");
  // An item of a list is shown with the line above the list
  await expect(answer.getByText("Older limits:").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
  await accessible(page);

  await page.getByRole("button", { name: /^1\. Approvals Policy/ }).click();
  await expect(page.getByRole("dialog").locator("mark")).toHaveText(NOW);
  await accessible(page);
  await page.getByRole("button", { name: "Close" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  // The page must still be there
  await expect(answer).toBeVisible();

  await page.getByRole("button", { name: /^2\. Approvals Policy/ }).click();
  await expect(page.getByRole("dialog").locator("mark")).toHaveText(QUOTE);
  expect(await page.getByRole("dialog").locator("mark").evaluate((m) => m.previousSibling?.textContent)).toBe(BEFORE.slice(0, AT));
  await page.getByRole("button", { name: "Close" }).click();

  await page.getByRole("button", { name: "Sources" }).click();
  await expect(page.getByRole("cell", { name: "Company policies" })).toBeVisible();
  await accessible(page);
  expect(errors).toEqual([]);
});

test("a busy host is not reported as the limit of the day, and an error goes away", async ({ page }) => {
  let busy = true;
  await page.route("**/api/**", (route) => {
    const name = new URL(route.request().url()).pathname.split("/")[2]!;
    return name === "sources" && busy ? route.fulfill({ status: 429, body: "Rate exceeded." }) : route.fulfill({ json: REPLIES[name] });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Sources" }).click();
  await expect(page.getByRole("alert")).toHaveText("The server is busy. Please try again in a moment.");
  busy = false;
  await page.getByRole("combobox").first().selectOption({ index: 1 });
  await expect(page.getByRole("cell", { name: "Company policies" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});
