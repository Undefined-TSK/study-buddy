import { expect, test } from "@playwright/test";
import type { APIRequestContext } from "@playwright/test";
import { PRACTICE_PDF_LINES, buildPdf } from "./pdf";

// 练习与抽背卡都靠真实后端：通过接口建空间、上传并解析 PDF、归纳考点，再只从界面走各面板流程。
async function createSpaceWithTopic(request: APIRequestContext, spaceName: string) {
  const created = await request.post("/api/spaces", { data: { name: spaceName } });
  expect(created.status()).toBe(201);
  const space = await created.json();

  const uploaded = await request.post(`/api/spaces/${space.id}/documents`, {
    multipart: {
      file: {
        name: "practice.pdf",
        mimeType: "application/pdf",
        buffer: buildPdf(PRACTICE_PDF_LINES),
      },
      name: "练习资料",
    },
  });
  expect(uploaded.status()).toBe(201);
  const document = await uploaded.json();

  await expect
    .poll(
      async () => {
        const response = await request.get(`/api/documents/${document.id}`);
        return (await response.json()).status;
      },
      { timeout: 60_000 },
    )
    .toBe("ready");

  const analyzed = await request.post(`/api/spaces/${space.id}/topics/analyze`, {
    data: { max_topics: 20 },
  });
  expect(analyzed.status()).toBe(200);
  const topics = await analyzed.json();
  expect(topics.created).toBeGreaterThan(0);
  return space;
}

test("练习面板：讲透、讲题、验算、错题本与模拟卷走通", async ({ page, request }) => {
  const space = await createSpaceWithTopic(request, "E2E 练习空间");

  await page.goto(`/?space=${space.id}`);
  await page.getByRole("tab", { name: "练习" }).click();
  await expect(page.getByRole("heading", { name: "练习与掌握度" })).toBeVisible();
  await expect(page.getByLabel("当前考点")).toContainText("Definite Integral");

  await page.getByRole("button", { name: "讲透这个考点" }).click();
  const explainResult = page.getByRole("article", { name: "考点讲解结果" });
  await expect(explainResult).toBeVisible();
  await expect(explainResult).toContainText("1.1 Definite Integral（出处：第 1 页）");
  await expect(explainResult).toContainText("未配置大模型");

  await page.getByRole("button", { name: "开始讲题" }).click();
  const chatLog = page.getByRole("log", { name: "讲题对话记录" });
  await expect(chatLog).toContainText("请先用自己的话说说");
  await page.getByLabel("我的思路").fill("1.1 Definite Integral");
  await page.getByRole("button", { name: "发送" }).click();
  await expect(chatLog).toContainText("思路对了");
  await expect(
    page.getByText("思路已答对，可以结束本次讲题并进入下一个考点。"),
  ).toBeVisible();
  await page.getByRole("button", { name: "结束讲题" }).click();
  await expect(chatLog).toContainText("本次讲题已结束，该考点掌握度更新为 100。");
  await expect(page.getByText("已判 1 条，答对 1 条")).toBeVisible();

  await page.getByLabel("第 1 步表达式").fill("1+2");
  await page.getByLabel("第 1 步结果").fill("4");
  await page.getByRole("button", { name: "开始验算" }).click();
  const verifyResult = page.getByRole("article", { name: "验算结果" });
  await expect(verifyResult).toContainText("第 1 步计算有误：1+2 应为 3，你写的是 4。");
  await expect(verifyResult).toContainText("应为 3");

  const errorRow = page.locator("li.error-row").filter({ hasText: "计算错误" });
  await expect(errorRow).toContainText("待攻克");
  await expect(errorRow).toContainText("出现 1 次");
  await errorRow.getByRole("button", { name: "重练答对了" }).click();
  await expect(page.getByText("还没有待攻克的错题。")).toBeVisible();

  await page.getByLabel("题目数量").fill("1");
  await page.getByRole("button", { name: "生成模拟卷" }).click();
  const question = page.locator(".exam-question");
  await expect(question).toContainText("第 1 题：Definite Integral");
  await expect(question).toContainText("填空：1.1 ____");
  await expect(question).toContainText("出处：第 1 页");
  await page.getByLabel("第 1 题作答").fill("Definite Integral");
  await page.getByRole("button", { name: "提交模拟卷" }).click();
  await expect(page.locator(".practice-banner").filter({ hasText: "得分 100 分" })).toContainText(
    "答对 1/1 题",
  );
  await expect(page.getByText("已判 4 条，答对 3 条")).toBeVisible();
});

test("抽背卡面板：从考点生成、翻面自评并持久化复习结果", async ({ page, request }) => {
  const space = await createSpaceWithTopic(request, "E2E 抽背卡空间");

  await page.goto(`/?space=${space.id}`);
  await page.getByRole("tab", { name: "抽背卡" }).click();
  await expect(page.getByRole("heading", { name: "互动抽背卡" })).toBeVisible();
  await expect(page.getByText("还没有抽背卡")).toBeVisible();
  await expect(page.getByText(/今日待复习/)).toContainText("卡片总数 0 张");

  await page.getByRole("button", { name: "从考点生成抽背卡" }).click();
  const card = page.getByRole("article", { name: "当前抽背卡" });
  await expect(card).toContainText("「Definite Integral」的核心内容是什么？");
  await expect(card.locator(".flashcard__back")).toHaveCount(0);

  await card.getByRole("button", { name: "显示答案" }).click();
  await expect(card.locator(".flashcard__back")).toContainText("1.1 Definite Integral");
  await expect(card).toContainText("关联考点：Definite Integral");

  await card.getByRole("button", { name: "记得" }).click();
  await expect(page.getByText("今天没有到期的卡片")).toBeVisible();
  await expect(page.getByText(/今日待复习/)).toContainText("卡片总数 1 张");

  await page.reload();
  await page.getByRole("tab", { name: "抽背卡" }).click();
  await expect(page.getByText("今天没有到期的卡片")).toBeVisible();
  await expect(page.getByText(/今日待复习/)).toContainText("卡片总数 1 张");
});
