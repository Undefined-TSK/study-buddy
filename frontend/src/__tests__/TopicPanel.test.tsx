import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/Toast";
import { TopicPanel } from "../components/TopicPanel";
import { makeTopic } from "../test/fixtures";

vi.mock("../api", () => ({
  api: { getTopics: vi.fn(), analyzeTopics: vi.fn() },
  getErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "操作未完成，请稍后重试。",
}));

const { api } = await import("../api");
const mockedApi = vi.mocked(api, true);

const emptyPage = { items: [], limit: 60, offset: 0, total: 0 };

function renderPanel(documentCount = 2) {
  return render(
    <ToastProvider>
      <TopicPanel spaceId="space-1" documentCount={documentCount} />
    </ToastProvider>,
  );
}

// 章节名在不同考点间会重复，按行收窄后再断言。
function getTopicRow(title: string): HTMLElement {
  const row = screen.getByRole("heading", { name: title, level: 3 }).closest("li");
  if (!row) throw new Error(`未找到考点行：${title}`);
  return row;
}

describe("TopicPanel", () => {
  it("渲染考点：标题、权重、章节、页码出处、归纳来源与证据原文", async () => {
    mockedApi.getTopics.mockResolvedValue({
      ...emptyPage,
      total: 2,
      items: [
        makeTopic(),
        makeTopic({
          id: "topic-2",
          title: "换元积分法",
          weight: 61,
          page_refs: [9],
          evidence: "",
          source: "llm",
        }),
      ],
    });

    renderPanel();

    expect(await screen.findByText("定积分的定义")).toBeTruthy();

    const localRow = within(getTopicRow("定积分的定义"));
    expect(localRow.getByText("82")).toBeTruthy();
    expect(localRow.getByText("第五章 定积分")).toBeTruthy();
    expect(localRow.getByText("出处：第 3、4、5、6、7 页")).toBeTruthy();
    expect(localRow.getByText("本地归纳")).toBeTruthy();
    expect(localRow.getByText(/设函数 f\(x\) 在区间/)).toBeTruthy();

    const llmRow = within(getTopicRow("换元积分法"));
    expect(llmRow.getByText("61")).toBeTruthy();
    expect(llmRow.getByText("出处：第 9 页")).toBeTruthy();
    expect(llmRow.getByText("模型归纳")).toBeTruthy();
    // 没有证据原文时不渲染空的证据段落。
    expect(llmRow.queryByTitle(/设函数/)).toBeNull();
  });

  it("没有资料时空态提示先上传 PDF，分析按钮不可点", async () => {
    mockedApi.getTopics.mockResolvedValue(emptyPage);

    renderPanel(0);

    expect(await screen.findByText("还没有考点")).toBeTruthy();
    expect(screen.getByText("先上传 PDF 资料，解析完成后即可归纳考点。")).toBeTruthy();
    const analyzeButton = screen.getByRole("button", { name: "分析考点" }) as HTMLButtonElement;
    expect(analyzeButton.disabled).toBe(true);
    expect(analyzeButton.title).toBe("先上传并解析资料");
  });

  it("资料已入库但还没分析时，空态提示去点「分析考点」", async () => {
    mockedApi.getTopics.mockResolvedValue(emptyPage);

    renderPanel(2);

    expect(await screen.findByText("还没有考点")).toBeTruthy();
    expect(screen.getByText("资料已上传，点击「分析考点」开始归纳。")).toBeTruthy();
    expect((screen.getByRole("button", { name: "分析考点" }) as HTMLButtonElement).disabled).toBe(
      false,
    );
  });
});
