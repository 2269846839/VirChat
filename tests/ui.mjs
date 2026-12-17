import { chromium, expect } from "@playwright/test";
import { mkdirSync } from "node:fs";
mkdirSync("tmp", { recursive: true });
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
  });
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  const click = (text) =>
    page.getByText(text, { exact: true }).first().click({ timeout: 3000 });
  const close = () => page.keyboard.press("Escape");
  await page.goto("http://127.0.0.1:18983/");
  await page.waitForSelector(".line", { timeout: 5000 });
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: "tmp/desktop.png" });
  const input = page.locator(".composer textarea");
  for (const [name, pair] of [
    ["动作", "**"],
    ["内心独白", "【】"],
    ["台词", "“”"],
  ]) {
    const button = page.getByRole("button", { name, exact: true });
    await input.fill("");
    await button.click();
    await expect(input).toBeFocused();
    await page.keyboard.insertText("雨停了");
    await expect(input).toHaveValue(pair[0] + "雨停了" + pair[1]);
    await input.fill("她说雨停了。");
    await input.evaluate((el) => el.setSelectionRange(2, 5));
    await button.click();
    await expect(input).toHaveValue(
      "她说" + pair[0] + "雨停了" + pair[1] + "。",
    );
    expect(
      await input.evaluate((el) => [el.selectionStart, el.selectionEnd]),
    ).toEqual([3, 6]);
  }
  await input.fill("");
  for (const width of [320, 375, 390, 840, 1121, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(
      await page
        .locator(".composer .row")
        .evaluate((el) => el.scrollWidth <= el.clientWidth),
    ).toBeTruthy();
  }
  await click("故事记忆");
  await page
    .getByPlaceholder("压缩后自动整理关键经历和未解决的约定。")
    .fill("测试剧情");
  await click("保存记忆");
  await expect(page.locator("dialog")).not.toBeVisible();
  await click("故事记忆");
  await expect(page.locator("dialog textarea").first()).toHaveValue("测试剧情");
  await close();
  await click("角色库");
  await page.getByTitle("编辑角色").click();
  await page.locator("summary").first().click();
  await expect(page.locator(".box")).toHaveCount(2);
  await close();
  await click("模型与预设");
  const local = page.getByLabel("本地模型", { exact: true });
  await expect(local).toHaveValue("qwen3.5:9b");
  const recommended = page.getByRole("checkbox", { name: "使用推荐参数" });
  const adaptive = page.getByRole("checkbox", { name: "按场景调整回复长度" });
  await expect(adaptive).toBeChecked();
  await recommended.check();
  await adaptive.uncheck();
  const output = page.getByLabel("回复上限");
  await expect(output).toBeDisabled();
  await expect(output).toHaveValue("1024");
  await local.selectOption("qwen3:8b");
  await expect(output).toHaveValue("640");
  await page.getByLabel("本机配置预设").selectOption("4060ti-8-32-light");
  await expect(output).toHaveValue("384");
  await click("保存并使用");
  await expect(page.locator("dialog")).not.toBeVisible();
  await expect(page.locator(".meter")).toContainText("4,096");
  await click("模型与预设");
  await expect(recommended).toBeChecked();
  await expect(adaptive).not.toBeChecked();
  await adaptive.check();
  await recommended.uncheck();
  await expect(output).toHaveValue("1024");
  await local.selectOption("qwen3.5:9b");
  await page.getByLabel("本机配置预设").selectOption("4060ti-8-32");
  await recommended.check();
  await page.screenshot({ path: "tmp/models-local.png" });
  await click("在线 API");
  await expect(adaptive).toBeChecked();
  await expect(page.getByLabel("在线模型")).toHaveValue("deepseek-flash");
  await page.getByLabel("API Key", { exact: true }).fill("fake-ui-key");
  await page.getByLabel("API 厂商").selectOption("qwen");
  await expect(page.getByLabel("API Key", { exact: true })).toHaveValue("");
  await expect(page.getByLabel("在线模型")).toHaveValue("qwen-plus");
  await page.screenshot({ path: "tmp/models-online.png" });
  await page.getByLabel("API Key", { exact: true }).fill("fake-for-ui-testing");
  await click("保存并使用");
  await expect(page.locator(".model")).toContainText("qwen-plus");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByTitle("模型与预设").click();
  await expect(adaptive).toBeChecked();
  await expect(page.getByText("已保存", { exact: true })).toBeVisible();
  await expect(page.getByLabel("API Key", { exact: true })).toHaveValue("");
  await page.screenshot({ path: "tmp/models-phone.png" });
  await page.getByTitle("删除厂商密钥").click();
  await click("确认删除");
  await expect(page.getByText("已保存", { exact: true })).not.toBeVisible();
  await click("本地 Ollama");
  await expect(local).toHaveValue("qwen3.5:9b");
  await recommended.uncheck();
  await click("保存并使用");
  await expect(page.locator(".model")).toContainText("qwen3.5:9b");
  await close();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "tmp/mobile.png" });
  await page.getByTitle("菜单").click();
  await click("新建会话");
  await page.getByLabel("会话名称").fill("独立剧情");
  await click("开始故事");
  await expect(page.locator(".title")).toContainText("独立剧情");
  await page.getByTitle("故事记忆").click();
  await expect(page.locator("dialog textarea").first()).toHaveValue("");
  await close();
  await page.getByTitle("下一版").click();
  await expect(page.locator(".prose")).toContainText("橘猫");
  await page.getByTitle("创建分支").click();
  await click("确认");
  await expect(page.locator(".title")).toContainText("分支");
  const created = await page.request.post("http://127.0.0.1:18983/api/card", {
    headers: { "x-virchat": "1" },
    data: { name: "沈清秋" },
  });
  expect(created.ok()).toBeTruthy();
  await page.reload();
  await page.getByTitle("菜单").click();
  await click("新建会话");
  await click("新建群聊");
  await page.locator("dialog .cast-strip").last().getByText("沈清秋").click();
  await page.locator("dialog .cast-strip").last().getByText("林晚晴").click();
  await page.getByLabel("公共开场").fill("雨夜的咖啡厅");
  await click("开始故事");
  await page.locator(".composer").getByText("林晚晴").click();
  await expect(input).toHaveAttribute("placeholder", /林晚晴/);
  await click("现场");
  await page.getByLabel("地点").fill("靠窗");
  await click("保存现场");
  await expect(page.locator("dialog")).not.toBeVisible();
  await click("现场");
  await expect(page.getByLabel("地点")).toHaveValue("靠窗");
  await close();
  const director = page.getByRole("button", { name: "表演导演" });
  await expect(director).toHaveAttribute("aria-pressed", "true");
  await director.click();
  await expect(director).toHaveAttribute("aria-pressed", "false");
  const laya = page.getByRole("button", { name: "Laya 辅助" });
  if (await laya.count()) {
    await laya.click();
    await expect(laya).toHaveAttribute("aria-pressed", "true");
    await page.reload();
    await expect(laya).toHaveAttribute("aria-pressed", "true");
    await laya.click();
    await expect(laya).toHaveAttribute("aria-pressed", "false");
  }
  await click("自动接话");
  await expect(input).toHaveAttribute("placeholder", /自动/);
  expect(errors).toEqual([]);
  console.log("desktop & mobile passed");
} finally {
  await browser.close();
}
