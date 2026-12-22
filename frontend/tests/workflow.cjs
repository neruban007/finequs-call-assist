// Run from the repository root after building the UI. Uses isolated local data.
const { chromium } = require("playwright-core");
const { spawn } = require("node:child_process");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const { mkdtempSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const { once } = require("node:events");

async function workflow(mode) {
  const dir = mkdtempSync(join(tmpdir(), "finequs-"));
  const api = "http://127.0.0.1:18031";
  const dev = process.argv.includes("--dev");
  const origin = dev ? "http://127.0.0.1:18032" : api;
  let vite;
  const pin = crypto.randomInt(100000, 999999).toString();
  const server = spawn(
    process.platform === "win32"
      ? ".venv/Scripts/python.exe"
      : ".venv/bin/python",
    [
      "-m",
      "uvicorn",
      "backend.main:app",
      "--port",
      "18031",
      "--no-proxy-headers",
    ],
    {
      windowsHide: true,
      env: {
        ...process.env,
        APP_PIN: pin,
        SESSION_SECRET: crypto.randomBytes(32).toString("hex"),
        SQLITE_PATH: join(dir, "test.db"),
        STORAGE: "sqlite",
        APP_ORIGIN: origin,
        AI_MODE: mode,
        GEMINI_API_KEY: "",
      },
    },
  );
  let browser;
  try {
    if (dev) {
      const { createServer } = await import("vite");
      vite = await createServer({
        root: "frontend",
        cacheDir: join(dir, "cache"),
        server: { port: 18032, proxy: { "/api": api } },
      });
      await vite.listen();
    }
    for (let attempt = 0; attempt < 60; attempt++) {
      assert.equal(server.exitCode, null);
      try {
        if ((await fetch(api + "/api/auth/session")).status === 401) break;
      } catch {
        /* Wait for Uvicorn. */
      }
      await new Promise((resolve) => setTimeout(resolve, 150));
    }
    browser = await chromium.launch({ channel: "msedge" });
    const page = await browser.newPage({
      timezoneId: "America/New_York",
      viewport: { width: 1366, height: 900 },
    });
    page.setDefaultTimeout(8000);
    const get = (s) => page.locator(s);
    const click = (name) =>
      page.getByRole("button", { name, exact: true }).click();
    const calls = async (n) =>
      page.waitForFunction(
        (n) =>
          document.querySelector(".stat:last-child strong")?.textContent ===
          String(n),
        n,
      );
    const select = async (index) => {
      const row = get(".lead").nth(index);
      const name = await row.locator(".person strong").textContent();
      await row.click();
      assert.equal(await get(".profile h1").textContent(), name);
    };
    const dialogs = [];
    page.on("dialog", async (d) => {
      dialogs.push(d.type());
      await d.dismiss();
    });
    await page.route("**/api/leads?view=all", (route) => route.abort(), {
      times: 1,
    });
    await page.goto(origin);
    await click("Use dark theme");
    await get("#pin").fill(pin);
    await get("#pin").press("Enter");
    await calls(0);
    await select(1);
    await get("textarea").fill("temporary");
    await get("textarea").fill("");
    await select(0);
    assert.deepEqual(dialogs, []);
    await get("input[value=answered]").check();
    const notes =
      "Customer is interested in a personal loan and requested a callback tomorrow at 10 AM.";
    await get("textarea").fill(notes);
    await get(".lead").nth(1).click();
    assert.deepEqual(dialogs, ["confirm"]);
    await calls(0);
    const generate = () => click("Generate AI Suggestion");
    if (mode === "mock") {
      await page.getByText(/Mock AI/).waitFor();
      await page.route(
        "**/ai/analyze",
        async (route) => {
          const response = await route.fetch();
          await page.waitForTimeout(350);
          await route.fulfill({ response });
        },
        { times: 1 },
      );
      await generate();
      await get("textarea").fill("Changed draft");
      await page.waitForTimeout(600);
      assert.equal(await get(".review input").count(), 0);
      await get("textarea").fill(notes);
      await generate();
      await click("Discard");
      assert.equal(await get(".manual input").first().inputValue(), "");
      await generate();
      await get(".review input[type=time]").waitFor();
      for (const width of [390, 1366]) {
        await page.setViewportSize({ width, height: 900 });
        assert.equal(
          await page.evaluate(() => document.body.scrollWidth),
          width,
        );
      }
      assert.equal(await get(".review input[type=time]").inputValue(), "10:00");
      await get(".review input").first().fill("Reviewed summary");
      await get(".review select").selectOption("medium");
      await click("Accept suggestion");
      assert.equal(
        await get(".manual input").first().inputValue(),
        "Reviewed summary",
      );
      assert.equal(await get(".review-fields select").inputValue(), "medium");
    } else {
      await generate();
      await page.getByText(/key is missing/).waitFor();
    }
    assert.equal(await get("textarea").inputValue(), notes);
    await calls(0);
    await click("Save Call");
    await calls(1);
    await get(".timeline").getByText(notes, { exact: true }).waitFor();
    if (mode === "mock")
      await get(".timeline")
        .getByText(/Reviewed summary/)
        .waitFor();
    await select(1);
    await get("input[value=no_answer]").check();
    await click("Save & Next Lead");
    await calls(2);
    await click("Logout");
    await get("#pin").waitFor();
    await page.reload();
    await page.getByRole("button", { name: "Use light theme" }).waitFor();
    console.log(
      mode,
      "fresh login, selection, draft protection, review/fallback, history, counts and theme passed",
    );
  } finally {
    await browser?.close();
    await vite?.close();
    if (server.exitCode === null) {
      const stopped = once(server, "exit");
      server.kill();
      await stopped;
    }
    rmSync(dir, { recursive: true, force: true });
  }
}
workflow("mock")
  .then(() => workflow("real"))
  .catch((error) => {
    console.error(error);
    process.exitCode = 1;
  });
