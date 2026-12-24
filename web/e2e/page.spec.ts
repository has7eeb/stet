/** Goes through the page in a real browser, with fixed replies in place of the server. */
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const dates = { published_on: "2025-03-10", file_changed_on: null, publisher_note: null };
const REASON: Record<string, string> = {
  current: "This applies from 1 April 2025.",
  replaced: "This ended on 31 March 2025, so it does not apply today.",
};
const source = (version: string, text: string, status: string, from: string, to: string | null) => ({
  document: "approvals-policy", title: "Approvals Policy", version, heading: "Who can approve a bid", page: 1, place: 0, text,
  source_name: "Company policies", authority: 3, owner: "Owen Price", url: null, licence: null, synthetic: true, status, reason: REASON[status],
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
    state: "passages only", why: "switched off", lines: [], left_open: "", removed: {}, checked_on: "2026-12-22", milliseconds: 900,
    on: "2026-12-22", disagreements: [], notes: [], investigation: null, trail: [], second_check: "off",
    closest: [{ source: 0, start: 0, end: NOW.length, lead: "" }, { source: 1, start: AT, end: AT + QUOTE.length, lead: "Older limits:" }],
    sources: [source("Version 2", NOW, "current", "2025-04-01", null), source("Version 1", BEFORE, "replaced", "2023-01-01", "2025-03-31")],
  },
  documents: {
    key: "approvals-policy", title: "Approvals Policy", source_name: "Company policies", owner: null, url: null, licence: null, synthetic: true,
    versions: [
      { label: "Version 2", status: "current", reason: REASON.current, valid_from: "2025-04-01", valid_to: null, ...dates, passages: [{ place: 0, heading: "Who", page: 1, text: NOW }] },
      { label: "Version 1", status: "replaced", reason: REASON.replaced, valid_from: "2023-01-01", valid_to: "2025-03-31", ...dates, passages: [{ place: 0, heading: "Who", page: 1, text: BEFORE }] },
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
  await expect(page.getByLabel("Versions that do not apply today")).toContainText("This ended on 31 March 2025, so it does not apply today.");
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

test("an answer about another day shows its reasons, a disagreement, what is not known and the steps", async ({ page }) => {
  const quote = (source: number, start: number, end: number) => ({ source, start, end, lead: "" });
  const reply = {
    ...(REPLIES.ask as object), state: "answered", why: null, closest: [], on: "2025-03-01", second_check: "done",
    lines: [{ kind: "written", asked: [], text: "The Commercial Director signs.", quotes: [quote(0, 0, NOW.length), { ...quote(1, AT, AT + QUOTE.length), lead: "Once it was 1,100,000 pounds." }], standing: "replaced",
      limits: [{ source: 0, heading: null, text: "Only for bids from the south." }, { source: 1, heading: "Approvals > Scope", text: "<b>Not</b> for renewals." }] },
      { kind: "document", text: QUOTE, quotes: [quote(1, AT, AT + QUOTE.length)], standing: "replaced", limits: [], asked: [] },
      { kind: "sum", text: "£12 × 3 = £36", quotes: [quote(0, 0, NOW.length)], standing: "current", limits: [], asked: ["3"] }],
    disagreements: [{ state: "conflicting", reason: "Both apply and the amounts differ.", one: quote(0, 0, NOW.length), other: quote(1, AT, AT + QUOTE.length) }],
    notes: ["The investigation ran out of time, so there may be more in the documents."],
    investigation: "finished", trail: [{ did: "Searched for", asked: "“sign bid”", found: "2 passages" }, { did: "Read", asked: "Approvals Policy, Version 1", found: "nothing" }],
  };
  await page.route("**/api/**", (route) => {
    const name = new URL(route.request().url()).pathname.split("/")[2]!;
    return route.fulfill({ json: name === "ask" ? reply : REPLIES[name] });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Who has to sign off a bid worth £300,000?" }).click();
  const answer = page.getByRole("article");
  await expect(answer.getByText("Dates checked for 1 March 2025")).toBeVisible();
  await expect(page.getByLabel("Versions that do not apply on 1 March 2025")).toBeVisible();
  // What the second check read in front of a quote can be read here too
  await expect(answer.getByText("Once it was 1,100,000 pounds.")).toBeVisible();
  await expect(answer.getByText("This is what its source says, word for word:")).toBeVisible();
  await expect(answer.getByText("Worked out by code")).toBeVisible();
  await expect(answer.getByText("3 comes from your question.")).toBeVisible();
  await expect(answer.getByText("The same passage also says: Only for bids from the south.")).toBeVisible();
  await expect(answer.getByText("under “Approvals > Scope”: <b>Not</b> for renewals.")).toBeVisible();
  await expect(answer.getByText("Partly from a version that does not apply on 1 March 2025")).toBeVisible();
  await expect(answer.getByText("Sentences checked a second time")).toBeVisible();
  await expect(answer.getByText("ran out of time")).toBeVisible();
  const differ = page.getByRole("region", { name: "Known differences between the documents" });
  await expect(differ).toContainText("The documents do not agree");
  await expect(differ).toContainText(NOW);
  // The other side can be opened from here, with the keyboard
  await differ.getByRole("button", { name: "Source 2: Approvals Policy" }).press("Enter");
  await expect(page.getByRole("dialog").locator("mark")).toHaveText(QUOTE);
  await page.getByRole("button", { name: "Close" }).click();
  await expect(answer.getByText("Read Approvals Policy")).toBeHidden();
  await answer.getByText("Looked further in 2 steps").press("Enter");
  await expect(answer.getByText("Searched for “sign bid”. Found: 2 passages.")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
  await accessible(page);
});
