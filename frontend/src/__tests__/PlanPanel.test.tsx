import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PlanPanel } from "../components/PlanPanel";
import { ToastProvider } from "../components/Toast";
import { makeTask } from "../test/fixtures";

vi.mock("../api", () => ({
  api: { getTasks: vi.fn(), generatePlan: vi.fn(), updateTask: vi.fn() },
  getErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "操作未完成，请稍后重试。",
}));

const { api } = await import("../api");
const mockedApi = vi.mocked(api, true);

const emptyPage = { items: [], limit: 100, offset: 0, total: 0 };

function renderPanel(topicCount = 0) {
  return render(
    <ToastProvider>
      <PlanPanel spaceId="space-1" topicCount={topicCount} />
    </ToastProvider>,
  );
}

describe("PlanPanel", () => {
  it("按日期分组渲染复习任务，并标出已完成进度", async () => {
    mockedApi.getTasks.mockResolvedValue({
      ...emptyPage,
      total: 3,
      items: [
        makeTask({ id: "task-1", title: "复习：定积分的定义", scheduled_on: "2027-01-02" }),
        makeTask({
          id: "task-2",
          title: "复习：换元积分法",
          scheduled_on: "2027-01-02",
          duration_minutes: 15,
          status: "done",
        }),
        makeTask({ id: "task-3", title: "复习：反常积分", scheduled_on: "2027-01-03" }),
      ],
    });

    renderPanel(2);

    expect(await screen.findByText("复习：定积分的定义")).toBeTruthy();
    // 进度徽标：3 条任务里 1 条已完成。
    expect(screen.getByText("1/3")).toBeTruthy();

    const firstDay = screen.getByLabelText(/1月2日.*的复习任务/);
    expect(within(firstDay).getByText("2 项")).toBeTruthy();
    expect(within(firstDay).getByText("25 分钟")).toBeTruthy();
    expect(within(firstDay).getByText("15 分钟")).toBeTruthy();
    expect(
      within(firstDay)
        .getByRole("button", { name: /复习：换元积分法/ })
        .getAttribute("aria-pressed"),
    ).toBe("true");
    expect(
      within(firstDay)
        .getByRole("button", { name: /复习：定积分的定义/ })
        .getAttribute("aria-pressed"),
    ).toBe("false");

    const secondDay = screen.getByLabelText(/1月3日.*的复习任务/);
    expect(within(secondDay).getByText("1 项")).toBeTruthy();
    expect(within(secondDay).queryByText("复习：换元积分法")).toBeNull();
  });

  it("没有考点时空态提示先去分析考点，生成按钮不可点", async () => {
    mockedApi.getTasks.mockResolvedValue(emptyPage);

    renderPanel(0);

    expect(await screen.findByText("还没有复习清单")).toBeTruthy();
    expect(screen.getByText("先在「考点」里分析出考点，再生成每日计划。")).toBeTruthy();
    const generateButton = screen.getByRole("button", { name: "生成计划" }) as HTMLButtonElement;
    expect(generateButton.disabled).toBe(true);
    expect(generateButton.title).toBe("先分析考点");
  });

  it("有考点但还没生成计划时，空态提示设置天数后生成", async () => {
    mockedApi.getTasks.mockResolvedValue(emptyPage);

    renderPanel(4);

    expect(await screen.findByText("还没有复习清单")).toBeTruthy();
    expect(screen.getByText("设置天数与开始日期，点击「生成计划」。")).toBeTruthy();
    expect((screen.getByRole("button", { name: "生成计划" }) as HTMLButtonElement).disabled).toBe(
      false,
    );
  });
});
