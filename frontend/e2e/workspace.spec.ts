import { test, expect } from "@playwright/test";

test("edit, compare, export, inspect tests and register a guest", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true }).first();
  page.on("dialog", (d) => d.accept());
  await page.goto("/");
  await expect(page.locator(".monaco-editor")).toBeVisible();
  await button("View test report").click();
  await expect(page.getByRole("dialog")).toContainText("8 passed");
  await button("Close dialog").click();
  await button("New file").click();
  await page.getByLabel("File path").fill("notes.md");
  await button("Create file").click();
  await expect(page.locator(".tab.selected")).toContainText("notes.md");
  await page
    .locator(".monaco-editor .view-lines")
    .click({ position: { x: 12, y: 10 } });
  await page.keyboard.type("Hello from NeuroForge");
  await page.keyboard.press("Control+s");
  await expect(page.locator(".version")).toContainText("v3");
  await button("Project history").click();
  await page.getByText("Compare", { exact: true }).last().click();
  await expect(page.getByRole("dialog").locator("pre")).toContainText(
    "Hello from NeuroForge",
  );
  await button("Close dialog").click();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.locator(".export").click(),
  ]);
  expect(await download.failure()).toBeNull();
  await button("Account settings").click();
  await page.getByText("Create account", { exact: true }).click();
  const email = "ui-" + Date.now() + "@example.org";
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("NeuroForge test account");
  await button("Create account").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button("Settings").click();
  await expect(page.getByRole("dialog")).toContainText(email);
  expect(errors).toEqual([]);
});

test("mobile file explorer and assistant", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Files", exact: true }).click();
  await page.getByText("routes.py", { exact: true }).first().click();
  await expect(page.locator(".tab.selected")).toContainText("routes.py");
  await page.getByRole("button", { name: "Hide terminal" }).click();
  await page.getByRole("button", { name: "Show terminal" }).click();
  await page.getByRole("button", { name: "Assistant", exact: true }).click();
  await page.getByLabel("Ask Forge").fill("Explain the database");
  await page.getByRole("button", { name: "Send prompt" }).click();
  await expect(page.locator(".conversation")).toContainText("database.py");
  await page.getByRole("button", { name: "Conversation history" }).click();
  await expect(page.locator(".exchange")).toHaveCount(2);
});

test("generate and test a new attendance project", async ({ page }) => {
  test.skip(!process.env.TEST_RUNNER, "Requires Docker runner");
  await page.goto("/");
  await page.getByRole("button", { name: "New project", exact: true }).click();
  await page.getByLabel("Project name").fill("Roll call");
  await page.getByText("Generate attendance demo", { exact: true }).click();
  await expect(page.locator(".projectname")).toContainText("Roll call");
  await expect(page.locator(".tab.selected")).toContainText("main.py", {
    timeout: 20000,
  });
  await expect(page.locator(".conversation")).toContainText(
    "All 8 tests passed",
    { timeout: 70000 },
  );
  await expect(page.locator(".output")).toContainText("8 passed");
});

test("attendance form and interactive Python input", async ({ page }) => {
  test.skip(!process.env.TEST_RUNNER, "Requires Docker runner");
  await page.goto("/");
  await expect(page.locator(".projectname")).toBeVisible();
  const post = async (path: string, data: object) => {
    const res = await page.request.post("/api/projects" + path, {
      headers: { "X-NeuroForge": "1" },
      data,
    });
    expect(res.ok()).toBeTruthy();
    return res.json();
  };
  const project = await post("", { name: "Calculator", kind: "script" });
  const add = async (content: string, revision: number) => {
    const res = await page.request.put(
      "/api/projects/" + project.id + "/files",
      {
        headers: { "X-NeuroForge": "1" },
        data: { path: "main.py", content, revision, approved: true },
      },
    );
    expect(res.ok()).toBeTruthy();
    await page.evaluate((id) => (localStorage.nfProject = id), project.id);
    await page.reload();
    await page.getByRole("button", { name: "Run", exact: true }).click();
  };
  await add(
    "def attendance(present, total):\n    return round(present / total * 100, 2)\nprint_example = False\nif __name__ == '__main__':\n    print(attendance(18, 20))",
    0,
  );
  await page.getByLabel("Total classes").fill("50");
  await page.getByLabel("Classes attended").fill("51");
  const calc = page.getByRole("button", { name: "Calculate attendance" });
  await expect(calc).toBeDisabled();
  await page.getByLabel("Classes attended").fill("35");
  await calc.click();
  await expect(page.locator(".percentage")).toContainText("70.0%", {
    timeout: 55000,
  });
  await page.getByRole("button", { name: "Full screen" }).click();
  await expect(page.locator(".preview")).toHaveClass(/wide/);
  await add('print("Welcome " + input("Name? "))', 1);
  await page.getByRole("button", { name: "Run script" }).click();
  await expect(page.locator(".preview pre")).toContainText("Name?", {
    timeout: 45000,
  });
  await page.getByLabel("Live input").fill("Ada");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.locator(".preview pre")).toContainText("Welcome Ada");
});
