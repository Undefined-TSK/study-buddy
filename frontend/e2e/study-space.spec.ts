import { expect, test } from "@playwright/test";
import { writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { READY_PDF_LINES, buildPdf } from "./pdf";

// 三条路径都靠真实后端 + 真实解析跑通，不 mock 接口：建空间到已入库是主路径，
// 深链接与坏 id 覆盖「URL 是当前空间唯一来源」这一设计。

test("建空间 → 上传 PDF → 解析到已入库", async ({ page }) => {
  const pdfPath = join(tmpdir(), `e2e-integral-${Date.now()}.pdf`);
  writeFileSync(pdfPath, buildPdf(READY_PDF_LINES));

  await page.goto("/");
  await page.getByRole("button", { name: "新建学习空间" }).click();
  await page.getByLabel("空间名称").fill("E2E 高等数学");
  await page.getByRole("button", { name: "创建空间" }).click();

  await expect(page.getByRole("heading", { level: 1, name: "E2E 高等数学" })).toBeVisible();
  await expect(page).toHaveURL(/\?space=[0-9a-f-]+/);

  await page.getByLabel("选择 PDF 文件").setInputFiles(pdfPath);

  // 资料名默认取文件名（去掉扩展名），所以这里按文件名前缀定位这一行。
  const row = page.locator("li.document-row").filter({ hasText: "e2e-integral-" });
  await expect(row).toBeVisible();
  // stored → parsing → ready 由前端轮询推进，这里只看终态。
  await expect(row.getByText("已入库", { exact: true })).toBeVisible({ timeout: 120_000 });
  await expect(row.getByText(/^共 \d+ 页$/)).toBeVisible();
  await expect(row.getByText(/^已入库 \d+ 段$/)).toBeVisible();
  await expect(row.locator(".document-icon__page")).toBeVisible();
  await expect(row.locator(".document-icon__fold")).toBeVisible();
  await expect(page.getByRole("heading", { name: /PDF 资料/ })).toContainText("1");
});

test("?space=<id> 直达工作台，刷新与前进后退都不丢当前空间", async ({ page, request }) => {
  const spaces = [];
  for (const name of ["空间 A", "空间 B"]) {
    const response = await request.post("/api/spaces", { data: { name } });
    expect(response.status()).toBe(201);
    spaces.push(await response.json());
  }
  const [spaceA, spaceB] = spaces;

  await page.goto(`/?space=${spaceA.id}`);
  await expect(page.getByRole("heading", { level: 1, name: "空间 A" })).toBeVisible();

  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "空间 A" })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`space=${spaceA.id}`));

  await page.getByRole("button", { name: /空间 B/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "空间 B" })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`space=${spaceB.id}`));

  await page.goBack();
  await expect(page.getByRole("heading", { level: 1, name: "空间 A" })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`space=${spaceA.id}`));

  await page.goForward();
  await expect(page.getByRole("heading", { level: 1, name: "空间 B" })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`space=${spaceB.id}`));
});

test("链接里的空间 id 不存在时显示错误态，只能返回空间列表", async ({ page, request }) => {
  await request.post("/api/spaces", { data: { name: "存在的空间" } });

  await page.goto("/?space=00000000-0000-4000-8000-000000000000");

  await expect(page.getByRole("heading", { name: "找不到这个学习空间" })).toBeVisible();
  const state = page.locator(".page-state");
  await expect(state).toContainText("该学习空间不存在或已被删除，请从左侧空间列表重新选择。");
  // 坏 id 不给「重新加载」：重试同一个 id 只会一直失败。
  await expect(state.getByRole("button", { name: "重新加载" })).toHaveCount(0);

  await page.getByRole("button", { name: "返回空间列表" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "为一门课，留一张安静的书桌。" })).toBeVisible();
  await expect(page).not.toHaveURL(/space=/);
});

test("画像「基础自评」键盘 Tab 过去有可见焦点环，鼠标点选不加环", async ({ page, request }) => {
  const created = await request.post("/api/spaces", { data: { name: "焦点检查空间" } });
  const space = await created.json();

  await page.goto(`/?space=${space.id}`);
  await page.getByRole("tab", { name: "画像" }).click();

  // 原生 radio 被 opacity:0 藏起来了，焦点环只能画在 label 上；这里用真键盘一路 Tab 过去。
  const firstOption = page.locator(".level-option").first();
  let reached = false;
  for (let i = 0; i < 40 && !reached; i += 1) {
    await page.keyboard.press("Tab");
    reached = await page.evaluate(() => Boolean(document.activeElement?.closest(".level-option")));
  }
  expect(reached).toBe(true);

  await expect(firstOption).toHaveCSS("outline-width", "3px");
  await expect(firstOption).toHaveCSS("outline-style", "solid");
  await expect(firstOption).not.toHaveCSS("outline-color", "rgba(0, 0, 0, 0)");

  // 鼠标点选不该跟着出焦点环，否则焦点态就没法区分键盘和鼠标。
  const secondOption = page.locator(".level-option").nth(1);
  await secondOption.click();
  await expect(secondOption).toHaveCSS("outline-style", "none");
});

test("智能体默认与空间同名可单独改名，深色与减少动效设置在刷新后保持", async ({ page, request }) => {
  const created = await request.post("/api/spaces", { data: { name: "E2E 外观空间" } });
  const space = await created.json();

  await page.goto(`/?space=${space.id}`);
  await expect(page.getByRole("heading", { level: 2, name: "E2E 外观空间" })).toBeVisible();
  await expect(page.getByText(/下一步：/)).toHaveCount(0);

  await page.getByRole("button", { name: "修改智能体名称" }).click();
  await page.getByRole("textbox", { name: "智能体名称" }).fill("E2E 小助教");
  await page.getByRole("button", { name: "保存名称" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "E2E 小助教" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "E2E 外观空间" })).toBeVisible();

  await page.reload();
  await expect(page.getByRole("heading", { level: 2, name: "E2E 小助教" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "E2E 外观空间" })).toBeVisible();

  await page.getByRole("button", { name: "设置" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: "设置" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "system");
  await expect(page.locator("html")).toHaveAttribute("data-motion", "system");

  await dialog.locator(".settings-option").filter({ has: page.locator('input[value="dark"]') }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await dialog.locator(".settings-option").filter({ has: page.locator('input[value="reduced"]') }).click();
  await expect(page.locator("html")).toHaveAttribute("data-motion", "reduced");
  await dialog.getByRole("button", { name: "完成" }).click();

  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("html")).toHaveAttribute("data-motion", "reduced");
  await page.getByRole("button", { name: "设置" }).click();
  const reopened = page.getByRole("dialog");
  await expect(reopened.locator('input[value="dark"]')).toBeChecked();
  await expect(reopened.locator('input[value="reduced"]')).toBeChecked();
  await reopened.getByRole("button", { name: "完成" }).click();
});
