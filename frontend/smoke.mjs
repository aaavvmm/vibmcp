import { chromium } from "playwright-core";
import { createServer } from "vite";
import { spawn } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
const tmp = mkdtempSync(join(tmpdir(), "vib-test-"));
const backend = spawn(
  process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python",
  ["-m", "uvicorn", "vibmcp.api:app", "--port", "18746"],
  {
    cwd: "..",
    stdio: "inherit",
    env: {
      ...process.env,
      VIBMCP_OUT: tmp,
      VIBMCP_KB_INDEX: join(tmp, "index"),
    },
  },
);
let server, browser;
try {
  const url = "http://127.0.0.1:18746";
  for (let i = 0; i < 90; i++) {
    if (backend.exitCode !== null) throw Error("API failed");
    if (
      await fetch(url + "/healthz")
        .then((r) => r.ok)
        .catch(() => false)
    )
      break;
    await new Promise((r) => setTimeout(r, 1000));
  }
  server = await createServer({
    configFile: false,
    server: { host: "127.0.0.1", proxy: { "/v1": url, "/healthz": url } },
  });
  await server.listen();
  browser = await chromium.launch({ channel: "msedge", headless: true });
  const page = await browser.newPage();
  page.on("pageerror", (e) => console.error(e));
  await page.goto(server.resolvedUrls.local[0]);
  const click = (name) => page.getByRole("button", { name }).click();
  await click("开始诊断");
  await page.getByText("内圈故障 · BPFI").waitFor();
  await page.locator(".spectrum").waitFor();
  await page.locator("summary").first().click();
  await page.locator("details[open]").getByText(/kb_故障特征频率/).waitFor();
  const link = await page.getByText("导出诊断报告").getAttribute("href");
  if (!decodeURIComponent(link).includes("[1] kb_故障特征频率"))
    throw Error("missing source");
  await click("查阅手册");
  await page.locator("section h3").first().waitFor();
  await click("历史记录");
  await page.locator(".job").first().click();
  await page.getByText("内圈故障 · BPFI").waitFor();
  await page.locator(".spectrum").waitFor();
  await page.setViewportSize({ width: 375, height: 810 });
  await click("诊断工作台");
  await page.locator("input[type=file]").setInputFiles({
    name: "bad.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("1,2"),
  });
  await page.getByRole("alert").waitFor();
  if (
    await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)
  )
    throw Error("mobile overflow");
  console.log("PASS diagnosis, manual, history, CSV rejection, mobile width");
} finally {
  await browser?.close();
  await server?.close();
  backend.kill();
}
