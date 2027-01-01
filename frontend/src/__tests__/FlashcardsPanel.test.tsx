import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FlashcardsPanel } from "../components/FlashcardsPanel";
import { ToastProvider } from "../components/Toast";
import { makeFlashcard } from "../test/fixtures";

vi.mock("../api", () => ({
  api: {
    generateFlashcards: vi.fn(),
    getFlashcards: vi.fn(),
    getDueFlashcards: vi.fn(),
    reviewFlashcard: vi.fn(),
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
      <FlashcardsPanel spaceId="space-1" />
    </ToastProvider>,
  );
}

describe("FlashcardsPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApi.getFlashcards.mockResolvedValue({ ...emptyPage, items: [makeFlashcard()], total: 1 });
    mockedApi.getDueFlashcards.mockResolvedValue({
      ...emptyPage,
      items: [makeFlashcard()],
      total: 120,
    });
  });

  it("展示到期卡片，显示答案后可以自评记得并刷新卡片", async () => {
    mockedApi.reviewFlashcard.mockResolvedValue(
      makeFlashcard({ due_on: "2027-01-03", interval_days: 2, last_reviewed_at: "2027-01-01T09:00:00Z" }),
    );

    renderPanel();

    expect(await screen.findByText("定积分的几何意义是什么？")).toBeTruthy();
    expect(screen.getByText(/今日待复习/).textContent).toContain("120");
    expect(screen.getByText(/卡片总数/).textContent).toContain("1");
    expect(screen.queryByText("曲边梯形的面积（带符号）。")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "显示答案" }));
    expect(screen.getByText("曲边梯形的面积（带符号）。")).toBeTruthy();

    mockedApi.getFlashcards.mockResolvedValue({ ...emptyPage, items: [makeFlashcard()], total: 1 });
    mockedApi.getDueFlashcards.mockResolvedValue({ ...emptyPage, items: [], total: 0 });
    fireEvent.click(screen.getByRole("button", { name: "记得" }));

    await waitFor(() =>
      expect(mockedApi.reviewFlashcard).toHaveBeenCalledWith("space-1", "card-1", {
        remembered: true,
      }),
    );
    expect(await screen.findByText("今天没有到期的卡片")).toBeTruthy();
  });

  it("没有卡片时提示先生成，点击生成后调用生成接口", async () => {
    mockedApi.getFlashcards.mockResolvedValue(emptyPage);
    mockedApi.getDueFlashcards.mockResolvedValue(emptyPage);
    mockedApi.generateFlashcards.mockResolvedValue({
      created: 3,
      total: 3,
      warnings: [],
    });

    renderPanel();

    expect(await screen.findByText("还没有抽背卡")).toBeTruthy();
    mockedApi.getFlashcards.mockResolvedValue({ ...emptyPage, items: [makeFlashcard()], total: 3 });
    mockedApi.getDueFlashcards.mockResolvedValue({ ...emptyPage, items: [makeFlashcard()], total: 3 });
    fireEvent.click(screen.getByRole("button", { name: "从考点生成抽背卡" }));

    await waitFor(() => expect(mockedApi.generateFlashcards).toHaveBeenCalledWith("space-1", {}));
    expect(await screen.findByText("定积分的几何意义是什么？")).toBeTruthy();
  });
});
