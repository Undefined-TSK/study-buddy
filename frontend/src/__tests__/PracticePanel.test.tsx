import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PracticePanel } from "../components/PracticePanel";
import { ToastProvider } from "../components/Toast";
import { makeErrorRecord, makeMastery, makeTopic } from "../test/fixtures";

vi.mock("../api", () => ({
  api: {
    getTopics: vi.fn(),
    getMastery: vi.fn(),
    getErrors: vi.fn(),
    retryError: vi.fn(),
    explainTopic: vi.fn(),
    startTutoring: vi.fn(),
    replyTutoring: vi.fn(),
    finishTutoring: vi.fn(),
    verifySteps: vi.fn(),
    generateMockExam: vi.fn(),
    submitMockExam: vi.fn(),
  },
  getErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "操作未完成，请稍后重试。",
}));

const { api } = await import("../api");
const mockedApi = vi.mocked(api, true);

const emptyPage = { items: [], limit: 100, offset: 0, total: 0 };

function renderPanel() {
  return render(
    <ToastProvider>
      <PracticePanel spaceId="space-1" />
    </ToastProvider>,
  );
}

function setupBase() {
  mockedApi.getTopics.mockResolvedValue({ ...emptyPage, items: [makeTopic()] });
  mockedApi.getMastery.mockResolvedValue({ ...emptyPage, items: [makeMastery()] });
  mockedApi.getErrors.mockResolvedValue({ ...emptyPage, items: [makeErrorRecord()] });
}

describe("PracticePanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setupBase();
  });

  it("展示掌握度，并能讲透考点且标出页码出处与告警", async () => {
    mockedApi.explainTopic.mockResolvedValue({
      session_id: "session-1",
      topic_id: "topic-1",
      title: "定积分的定义",
      page_refs: [3, 4],
      warnings: ["未配置模型，当前为资料摘录式讲解。"],
      sections: [
        {
          heading: "一句话讲透",
          content: "定积分就是求曲边梯形的面积。",
          citations: [{ document_id: "doc-1", page: 3, excerpt: "设函数 f(x) 在区间 [a, b] 上有界" }],
        },
      ],
    });

    renderPanel();

    expect(await screen.findByText("75")).toBeTruthy();
    expect(screen.getByText("已判 4 条 · 答对 3 条")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "讲透这个考点" }));

    expect(
      await screen.findByRole("heading", { name: "定积分的定义", level: 4 }),
    ).toBeTruthy();
    expect(screen.getByText("定积分就是求曲边梯形的面积。")).toBeTruthy();
    expect(mockedApi.explainTopic).toHaveBeenCalledWith("space-1", { topic_id: "topic-1" });
    expect(screen.getByText("出处：第 3、4 页")).toBeTruthy();
    expect(screen.getByText("未配置模型，当前为资料摘录式讲解。")).toBeTruthy();
    expect(screen.getByText(/第 3 页：设函数 f\(x\)/)).toBeTruthy();
  });

  it("1v1 讲题：发送思路收到回复，结束后刷新掌握度与错题", async () => {
    mockedApi.startTutoring.mockResolvedValue({
      session_id: "tutor-1",
      message: "先说说你打算从哪一步入手？",
      turn: 1,
      solved: false,
      revealed_answer: false,
      can_advance: false,
    });
    mockedApi.replyTutoring.mockResolvedValue({
      session_id: "tutor-1",
      message: "方向对了，再想想积分上限。",
      turn: 2,
      solved: false,
      revealed_answer: false,
      can_advance: false,
    });
    mockedApi.finishTutoring.mockResolvedValue({
      session_id: "tutor-1",
      status: "finished",
      finished_at: "2027-01-01T09:00:00Z",
      finalized_item: null,
      mastery: makeMastery({ mastery_score: 80 }),
    });

    renderPanel();
    await screen.findByText("75");

    fireEvent.click(screen.getByRole("button", { name: "开始讲题" }));
    expect(await screen.findByText("先说说你打算从哪一步入手？")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("我的思路"), {
      target: { value: "先求原函数" },
    });
    fireEvent.click(screen.getByRole("button", { name: "发送" }));
    expect(await screen.findByText("方向对了，再想想积分上限。")).toBeTruthy();
    expect(mockedApi.replyTutoring).toHaveBeenCalledWith("space-1", "tutor-1", {
      message: "先求原函数",
    });

    mockedApi.getMastery.mockResolvedValue({
      ...emptyPage,
      items: [makeMastery({ mastery_score: 80 })],
    });
    fireEvent.click(screen.getByRole("button", { name: "结束讲题" }));

    expect(await screen.findByText("本次讲题已结束，该考点掌握度更新为 80。")).toBeTruthy();
    expect(mockedApi.finishTutoring).toHaveBeenCalledWith("space-1", "tutor-1");
    expect(mockedApi.getMastery).toHaveBeenCalledTimes(2);
    expect(mockedApi.getErrors).toHaveBeenCalledTimes(2);
  });

  it("讲题中途切换考点会先结束服务端会话并清空对话", async () => {
    mockedApi.getTopics.mockResolvedValue({
      ...emptyPage,
      items: [makeTopic(), makeTopic({ id: "topic-2", title: "定积分基本公式" })],
    });
    mockedApi.startTutoring.mockResolvedValue({
      session_id: "tutor-1",
      message: "先说说你打算从哪一步入手？",
      turn: 1,
      solved: false,
      revealed_answer: false,
      can_advance: false,
    });
    mockedApi.finishTutoring.mockResolvedValue({
      session_id: "tutor-1",
      status: "finished",
      finished_at: "2027-01-01T09:00:00Z",
      finalized_item: null,
      mastery: null,
    });

    renderPanel();
    await screen.findByText("75");
    fireEvent.click(screen.getByRole("button", { name: "开始讲题" }));
    expect(await screen.findByText("先说说你打算从哪一步入手？")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("当前考点"), { target: { value: "topic-2" } });

    await waitFor(() =>
      expect(mockedApi.finishTutoring).toHaveBeenCalledWith("space-1", "tutor-1"),
    );
    expect(screen.queryByText("先说说你打算从哪一步入手？")).toBeNull();
    expect((screen.getByLabelText("当前考点") as HTMLSelectElement).value).toBe("topic-2");
  });

  it("高数验算：提交分步表达式，突出显示错在哪一步", async () => {
    mockedApi.verifySteps.mockResolvedValue({
      session_id: "verify-1",
      is_correct: false,
      first_error_step: 2,
      expected_result: "6",
      message: "第 2 步计算有误：2+3 应为 5，你写的是 6。",
      steps: [
        {
          index: 1,
          expression: "1+2",
          claimed_result: "3",
          computed_result: "3",
          is_correct: true,
        },
        {
          index: 2,
          expression: "2+3",
          claimed_result: "6",
          computed_result: "5",
          is_correct: false,
        },
      ],
    });

    renderPanel();
    await screen.findByText("75");

    fireEvent.change(screen.getByLabelText("第 1 步表达式"), {
      target: { value: "1+2" },
    });
    fireEvent.change(screen.getByLabelText("第 1 步结果"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "添加一步" }));
    fireEvent.change(screen.getByLabelText("第 2 步表达式"), {
      target: { value: "2+3" },
    });
    fireEvent.change(screen.getByLabelText("第 2 步结果"), { target: { value: "6" } });
    fireEvent.click(screen.getByRole("button", { name: "开始验算" }));

    expect(await screen.findByText("第 2 步计算有误：2+3 应为 5，你写的是 6。")).toBeTruthy();
    expect(mockedApi.verifySteps).toHaveBeenCalledWith("space-1", {
      steps: [
        { expression: "1+2", claimed_result: "3" },
        { expression: "2+3", claimed_result: "6" },
      ],
      topic_id: "topic-1",
    });
    expect(screen.getByText("正确")).toBeTruthy();
    expect(screen.getByText("应为 5")).toBeTruthy();
  });

  it("错题本：按状态筛选，重练答对后调用重练接口并刷新列表", async () => {
    mockedApi.retryError.mockResolvedValue({
      item: {
        id: "item-2",
        space_id: "space-1",
        session_id: "session-2",
        topic_id: "topic-1",
        prompt: "计算定积分 ∫₀¹ x² dx",
        expected_answer: null,
        user_answer: null,
        is_correct: true,
        grading: "self",
        error_type: null,
        duration_seconds: null,
        verify_payload: null,
        created_at: "2027-01-01T08:00:00Z",
      },
      error: makeErrorRecord({ status: "resolved", resolved_at: "2027-01-01T09:00:00Z" }),
      mastery: makeMastery(),
    });

    renderPanel();

    expect(await screen.findByText("计算定积分 ∫₀¹ x² dx")).toBeTruthy();
    expect(screen.getByText("计算错误")).toBeTruthy();
    expect(screen.getByText("出现 2 次")).toBeTruthy();
    expect(mockedApi.getErrors).toHaveBeenCalledWith("space-1", { limit: 100, status: "open" });

    fireEvent.change(screen.getByLabelText("错题状态"), { target: { value: "all" } });
    await waitFor(() =>
      expect(mockedApi.getErrors).toHaveBeenLastCalledWith("space-1", { limit: 100 }),
    );

    fireEvent.click(screen.getByRole("button", { name: "重练答对了" }));
    await waitFor(() =>
      expect(mockedApi.retryError).toHaveBeenCalledWith("space-1", "error-1", {
        is_correct: true,
      }),
    );
  });

  it("自制模拟卷：生成后作答提交，显示得分与参考答案", async () => {
    mockedApi.generateMockExam.mockResolvedValue({
      session_id: "exam-1",
      question_count: 1,
      warnings: [],
      questions: [
        {
          item_id: "q-1",
          topic_id: "topic-1",
          topic_title: "定积分的定义",
          prompt: "定积分的几何意义是曲边梯形的____。",
          source_excerpt: "定积分表示曲边梯形的面积。",
          page_refs: [3],
        },
      ],
    });
    mockedApi.submitMockExam.mockResolvedValue({
      session_id: "exam-1",
      status: "finished",
      total_count: 1,
      correct_count: 0,
      total_score: 0,
      created_errors: 1,
      mastery: [makeMastery({ mastery_score: 50 })],
      results: [
        {
          item_id: "q-1",
          topic_id: "topic-1",
          topic_title: "定积分的定义",
          prompt: "定积分的几何意义是曲边梯形的____。",
          user_answer: "周长",
          expected_answer: "面积",
          is_correct: false,
        },
      ],
    });

    renderPanel();
    await screen.findByText("75");

    fireEvent.click(screen.getByRole("button", { name: "生成模拟卷" }));
    expect(await screen.findByText("定积分的几何意义是曲边梯形的____。")).toBeTruthy();
    expect(screen.getByText("出处：第 3 页")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("第 1 题作答"), { target: { value: "周长" } });
    fireEvent.click(screen.getByRole("button", { name: "提交模拟卷" }));

    expect(await screen.findByText(/^得分 0 分/)).toBeTruthy();
    expect(screen.getByText("参考答案：面积")).toBeTruthy();
    expect(mockedApi.submitMockExam).toHaveBeenCalledWith("space-1", "exam-1", {
      answers: [{ item_id: "q-1", user_answer: "周长" }],
    });
  });
});
