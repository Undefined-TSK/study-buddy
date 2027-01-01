import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { makeSpace } from "../test/fixtures";

vi.mock("../api", () => ({
  api: {
    getSpaces: vi.fn(),
    getSpace: vi.fn(),
    createSpace: vi.fn(),
    renameSpace: vi.fn(),
    deleteSpace: vi.fn(),
    getDocuments: vi.fn(),
    uploadDocument: vi.fn(),
    renameDocument: vi.fn(),
    deleteDocument: vi.fn(),
    reparseDocument: vi.fn(),
    getDocumentIngestion: vi.fn(),
    getTopics: vi.fn(),
    analyzeTopics: vi.fn(),
    getTasks: vi.fn(),
    generatePlan: vi.fn(),
    updateTask: vi.fn(),
    getProfile: vi.fn(),
    updateProfile: vi.fn(),
  },
  getErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "操作未完成，请稍后重试。",
  documentContentUrl: (id: string) => `/api/documents/${id}/content`,
  reviewImageUrl: (id: string, page: number) => `/api/documents/${id}/review/${page}`,
}));

const { api } = await import("../api");
const mockedApi = vi.mocked(api, true);

const emptyPage = { items: [], limit: 100, offset: 0, total: 0 };

async function openCreateDialog() {
  render(<App />);
  expect(await screen.findByText("还没有学习空间")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "新建学习空间" }));
  return (await screen.findByLabelText("空间名称")) as HTMLInputElement;
}

describe("App 新建空间校验", () => {
  beforeEach(() => {
    // useSpaceRoute 以 URL 为唯一来源，用例之间要把查询参数清掉。
    window.history.replaceState(null, "", "/");
    mockedApi.getSpaces.mockResolvedValue(emptyPage);
    mockedApi.getTopics.mockResolvedValue(emptyPage);
    mockedApi.getDocuments.mockResolvedValue({ ...emptyPage, limit: 50 });
  });

  it("名称为空时给出自定义提示、不调用创建接口，并把焦点放回输入框", async () => {
    const input = await openCreateDialog();
    fireEvent.change(input, { target: { value: "   " } });
    fireEvent.click(screen.getByRole("button", { name: "创建空间" }));

    expect(await screen.findByText("请输入空间名称。")).toBeTruthy();
    expect(mockedApi.createSpace).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(input);

    // 重新输入后提示应消失，避免旧错误一直挂在表单上。
    fireEvent.change(input, { target: { value: "线性代数" } });
    await waitFor(() => expect(screen.queryByText("请输入空间名称。")).toBeNull());
  });

  it("名称合法时调用创建接口，并直接进入新空间", async () => {
    const created = makeSpace({ id: "space-9", name: "线性代数" });
    mockedApi.createSpace.mockResolvedValue(created);
    mockedApi.getSpace.mockResolvedValue(created);

    const input = await openCreateDialog();
    fireEvent.change(input, { target: { value: "  线性代数  " } });
    fireEvent.click(screen.getByRole("button", { name: "创建空间" }));

    await waitFor(() => expect(mockedApi.createSpace).toHaveBeenCalledWith("线性代数"));
    expect(await screen.findByRole("heading", { name: "线性代数" })).toBeTruthy();
    expect(window.location.search).toBe("?space=space-9");
  });
});
