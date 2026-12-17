import { chromium, expect } from "@playwright/test";
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage({
    viewport: { width: 1366, height: 768 },
  });
  page.on("pageerror", console.error);
  page.on("console", (m) => {
    if (m.type() === "error") console.error(m.text());
  });
  await page.goto("http://127.0.0.1:18983/");
  await page.getByTitle("模型与预设").click();
  await page.getByRole("checkbox", { name: "使用推荐参数" }).check();
  await page.getByText("保存并使用", { exact: true }).click();
  await expect(page.locator("dialog")).not.toBeVisible();
  await page.getByText("新建会话", { exact: true }).click();
  await page.getByLabel("会话名称").fill("本地推理测试");
  await page.getByText("开始故事", { exact: true }).click();
  await expect(page.locator(".title")).toContainText("本地推理测试");
  async function run(action) {
    await action();
    await expect(page.locator('[title="停止生成"]')).toHaveCount(0, {
      timeout: 120000,
    });
    if (await page.locator("[role=alert]").count())
      throw Error(await page.locator("[role=alert]").innerText());
  }
  for (const [i, text] of [
    "还记得那把蓝伞吗？我们约好周六六点去南门拍照，改成周日上午九点在北门见吧。请简短回答。",
    "谢谢。我想先喝口咖啡。",
  ].entries()) {
    await page.locator(".composer textarea").fill(text);
    await run(() => page.getByTitle("发送").click());
    console.log(await page.locator(".prose").last().innerText());
    await expect(page.locator(".line")).toHaveCount(3 + i * 2);
  }
  await page.getByTitle("故事记忆").click();
  await run(() => page.getByText("立即压缩").click());
  await page.getByTitle("故事记忆").click();
  console.log(
    await page
      .locator("dialog textarea")
      .evaluateAll((xs) => xs.map((x) => x.value)),
  );
  await expect(page.locator("dialog textarea").nth(1)).not.toHaveValue("");
  await page.getByText("压缩记录", { exact: true }).click();
  await page.getByText("查看分段摘要", { exact: true }).click();
  await expect(page.locator(".segment-history p")).toHaveCount(2);
  console.log(
    "两段摘要",
    await page.locator(".segment-history p").allInnerTexts(),
  );
  await page.screenshot({ path: "tmp/compression.png" });
  await page.keyboard.press("Escape");
  await page
    .locator(".composer textarea")
    .fill("我们刚才改约的时间和地点是什么？");
  await run(() => page.getByTitle("发送").click());
  console.log(await page.locator(".prose").last().innerText());
  await page.screenshot({ path: "tmp/result.png" });
  const reply = await page.locator(".prose").last().innerText();
  expect(reply).toMatch(/(?:周|星期|礼拜)[日天]/);
  expect(reply).toMatch(/(?:九|9)(?:点|时|:|：)/);
  expect(reply).toContain("北门");
  expect(
    reply.indexOf("南门") === -1 ||
      reply.indexOf("北门") < reply.indexOf("南门"),
  ).toBeTruthy();
} finally {
  await browser.close();
}
