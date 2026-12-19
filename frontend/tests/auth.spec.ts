import { test, expect, type Page } from "@playwright/test";
import { readFileSync, readdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
const password = randomUUID();
function token(email: string, kind: string) {
  const dir = process.env.TEST_MAIL!;
  return readdirSync(dir)
    .map((f) => JSON.parse(readFileSync(dir + "/" + f, "utf8")))
    .find((m) => m.to === email && m.kind === kind).token as string;
}
async function login(
  p: Page,
  slug: string,
  email: string,
  pass = password,
  code = "",
) {
  await p.goto("/login");
  await p.getByLabel("Organization slug").fill(slug);
  await p.getByLabel("Work email").fill(email);
  await p.getByLabel("Password", { exact: true }).fill(pass);
  if (code) await p.getByLabel("Authenticator or recovery code").fill(code);
  await p.getByRole("button", { name: "Sign in" }).click();
}
async function register(p: Page, slug: string) {
  const email = slug + "@example.org";
  await p.goto("/register");
  await p.getByLabel("Organization name").fill(slug + " Labs");
  await p.getByLabel("Organization slug").fill(slug);
  await p.getByLabel("Full name").fill("Test Owner");
  await p.getByLabel("Work email").fill(email);
  await p.getByLabel("Password").fill(password);
  await p.getByRole("button", { name: "Create account" }).click();
  await expect(p.getByLabel("One-time token")).toBeVisible();
  await p.getByLabel("One-time token").fill(token(email, "verify"));
  await p.getByLabel("Password").fill(password);
  await p.getByRole("button", { name: "Verify email" }).click();
  await expect(p.getByText("Welcome back")).toBeVisible();
  await login(p, slug, email);
  await p.getByText("Set up authenticator").click();
  await p.getByText("Enter setup key manually").click();
  const secret = await p.locator("code").innerText();
  const otp = execFileSync(
    process.env.TEST_PYTHON!,
    ["-c", "import pyotp,sys; print(pyotp.TOTP(sys.stdin.read()).now())"],
    { input: secret },
  )
    .toString()
    .trim();
  await p.getByLabel("Six-digit code").fill(otp);
  await p.getByText("Verify authenticator").click();
  await expect(p.locator("code")).toHaveCount(8);
  const recovery = await p.locator("code").first().innerText();
  await p.getByText("I saved my codes").click();
  await expect(p.getByRole("heading", { name: slug + " Labs" })).toBeVisible();
  return recovery;
}
test("public preview and narrow layout", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Sample data")).toBeVisible();
  await page.screenshot({ path: "test-results/landing.png" });
  await page.getByLabel("Sample period").selectOption("7");
  await expect(page.locator(".stats strong").first()).toHaveText("$2,223");
  await page.setViewportSize({ width: 375, height: 812 });
  await expect(
    page.getByRole("button", { name: "Sync simulation" }),
  ).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    375,
  );
  await page.getByText("Create workspace").click();
  await expect(page.getByText("Organization name")).toBeVisible();
});
test("owners, tenant separation, read-only member, session loss and recovery", async ({
  page,
  browser,
}) => {
  const a = await register(page, "alpha");
  await page.getByRole("button", { name: "Budget" }).click();
  await expect(page.getByText(/Local guide/)).toBeVisible();
  await page.getByRole("link", { name: "Cloud accounts", exact: true }).click();
  await page.getByLabel("Account label").fill("Alpha-only");
  await page.getByLabel("Sample reference").fill("alpha-000");
  await page.getByText("Add simulation").click();
  await expect(page.getByText("Alpha-only")).toBeVisible();
  const account = (
    await (await page.request.get("/api/v1/cloud-accounts")).json()
  )[0];
  await page.getByText("Sync simulation").click();
  await expect(page.getByText(/Synced 116 simulated/)).toBeVisible();
  await page.getByText("View billing").click();
  await expect(page.getByText("Daily spend")).toBeVisible();
  await page.getByLabel("Period").selectOption("90");
  await expect(page.getByText("90-day spend")).toBeVisible();
  await page.getByText("Explore resources").click();
  await page.getByLabel("Service").selectOption("EC2");
  await expect(page.getByText(/30 daily samples through/)).toBeVisible();
  await page.getByLabel("Metric").selectOption("network_mb");
  await page.getByText("Next", { exact: true }).click();
  await expect(page.getByText(/Rows 13/)).toBeVisible();
  await page.getByRole("link", { name: "AI Agent Center" }).click();
  await page.getByRole("button", { name: "Run analysis" }).click();
  await expect(page.getByText("Completed agents")).toBeVisible({
    timeout: 30000,
  });
  await expect(page.getByText("Python review question")).toBeVisible();
  await page.getByRole("link", { name: "Cost Forecasting" }).last().click();
  await expect(page.getByText(/Daily forecast/)).toBeVisible();
  await page.getByRole("link", { name: "Recommendations" }).last().click();
  await expect(page.getByText(/30-day peaks/).first()).toBeVisible();
  await expect(
    page.getByRole("button", { name: /execute|approve/i }),
  ).toHaveCount(0);
  await page
    .getByText("Review this run in Approval Center", { exact: false })
    .click();
  const review = page.getByRole("button", { name: "Review decision" });
  await review.first().click();
  await page
    .getByLabel("Decision comment")
    .fill("Approved for local simulation");
  await page.getByRole("button", { name: "Approve simulation" }).click();
  await expect(page.getByText(/simulation has not run yet/)).toBeVisible();
  await page.getByRole("button", { name: "Review execution" }).click();
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByText(/Simulation verified/)).toBeVisible();
  await review.first().click();
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText(/Rejected. No changes/)).toBeVisible();
  await page.getByText(/View execution history/).click();
  await expect(page.getByText("verified", { exact: true })).toBeVisible();
  await page.goto("/dashboard");
  await expect(page.getByText(/1 verified · 0 blocked/)).toBeVisible();
  const other = await browser.newPage();
  await register(other, "bravo");
  expect(
    (await other.request.get("/api/v1/cloud-accounts/" + account.id)).status(),
  ).toBe(404);
  expect(
    (
      await other.request.get("/api/v1/org", {
        headers: { "X-Organization-Id": account.org_id },
      })
    ).status(),
  ).toBe(403);
  await expect(other.getByText("Waiting for billing data")).toBeVisible();
  await other.goto("/connections");
  await expect(other.getByText("No accounts yet.")).toBeVisible();
  await other.close();
  await page.getByText("Members", { exact: true }).click();
  const email = "viewer@example.org";
  await page.getByLabel("Full name").fill("Read Only");
  await page.getByLabel("Work email").fill(email);
  await page.getByText("Invite member").click();
  await expect(page.getByText("Read Only")).toBeVisible();
  const tab = await page.context().newPage();
  await tab.goto("/dashboard");
  await expect(tab.getByText("Active members")).toBeVisible();
  await page.getByText("Sign out", { exact: true }).click();
  await expect(tab.getByText("Welcome back")).toBeVisible();
  await tab.close();
  await page.goto("/accept-invite");
  await page.getByLabel("One-time token").fill(token(email, "invite"));
  await page.getByLabel("Password").fill(password);
  await page.getByText("Accept invite", { exact: true }).click();
  await expect(page.getByText("Welcome back")).toBeVisible();
  await login(page, "alpha", email);
  await expect(page.getByText("Daily spend")).toBeVisible();
  await expect(page.getByText("Members", { exact: true })).toHaveCount(0);
  expect((await page.request.get("/api/v1/org/users")).status()).toBe(403);
  await page.goto("/members");
  await expect(page).toHaveURL(/dashboard$/);
  await page.goto("/connections");
  await expect(page.getByText("Alpha-only")).toBeVisible();
  await expect(page.getByText("Add simulation")).toHaveCount(0);
  await expect(page.getByText("Sync simulation")).toHaveCount(0);
  const csrf = (await page.context().cookies()).find(
    (c) => c.name === "nimbusiq_csrf",
  )!;
  await page.goto("/approvals");
  await expect(page.getByText(/Read only. An administrator/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Review decision|Review execution/ }),
  ).toHaveCount(0);
  const rec = (
    await (
      await page.request.get("/api/v1/approvals?status=pending_approval")
    ).json()
  ).items[0];
  for (const [route, data] of [
    ["decide", { decision: "approved" }],
    ["execute", { mode: "simulation", decision_id: rec.id }],
  ] as const) {
    expect(
      (
        await page.request.post("/api/v1/approvals/" + rec.id + "/" + route, {
          headers: { "X-CSRF-Token": csrf.value },
          data,
        })
      ).status(),
    ).toBe(403);
  }
  await page.goto("/agents");
  await expect(page.getByText("Completed agents")).toBeVisible();
  await expect(page.getByRole("button", { name: "Run analysis" })).toHaveCount(
    0,
  );
  expect(
    (
      await page.request.post("/api/v1/agents/runs", {
        headers: { "X-CSRF-Token": csrf.value },
        data: { account_id: account.id },
      })
    ).status(),
  ).toBe(403);
  expect(
    (
      await page.request.post(
        "/api/v1/cloud-accounts/" + account.id + "/sync",
        { headers: { "X-CSRF-Token": csrf.value }, data: {} },
      )
    ).status(),
  ).toBe(403);
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([]);
  await page.getByText("Sign out", { exact: true }).click();
  await page.getByText("Forgot password?").click();
  await expect(page.getByText("Recover your account")).toBeVisible();
  await page.getByLabel("Organization slug").fill("alpha");
  await page.getByLabel("Work email").fill(email);
  await page.getByText("Request reset").click();
  await expect(page.getByLabel("One-time token")).toBeVisible();
  await page.getByLabel("One-time token").fill(token(email, "reset"));
  const fresh = randomUUID();
  await page.getByLabel("Password").fill(fresh);
  await page.getByRole("button", { name: "Reset password" }).click();
  await expect(page.getByText("Welcome back")).toBeVisible();
  await login(page, "alpha", email, fresh);
  await expect(page.getByText("Daily spend")).toBeVisible();
  await page.getByText("Sign out", { exact: true }).click();
  await expect(page.getByText("Welcome back")).toBeVisible();
  await login(page, "alpha", "alpha@example.org", password, a);
  await expect(page.getByText("Active members")).toBeVisible();
});
