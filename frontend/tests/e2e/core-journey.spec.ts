import { expect, test } from "@playwright/test";

test("verified work reveals infeasibility and recovers stably", async ({ page }) => {
  await page.goto("/");

  await expect(
    page.getByRole("heading", { name: "Know what fits before the week falls apart." }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Confirm all sample fields" }).click();
  await page.getByRole("button", { name: /Set my capacity/ }).click();

  await expect(
    page.getByRole("heading", { name: "How much focused time actually exists?" }),
  ).toBeVisible();
  await page.getByRole("button", { name: /Run reality check/ }).click();

  await expect(page.getByRole("heading", { name: "You are 2h short." })).toBeVisible();
  await expect(page.getByText("5h 30m", { exact: true })).toBeVisible();
  await expect(page.getByText("Work requiring a trade-off")).toBeVisible();

  await page.getByRole("button", { name: "Mark missed" }).first().click();

  await expect(page.getByTestId("replan-changes")).toBeVisible();
  await expect(
    page.getByText(/sessions stayed exactly where they were/),
  ).toBeVisible();
  await expect(page.getByText("7h", { exact: true })).toBeVisible();
});
