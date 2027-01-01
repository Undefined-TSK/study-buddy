import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { makeSpace } from "../test/fixtures";

vi.mock("../api", () => ({
  api: {
    getSpaces: vi.fn(),
    getSpace: vi.fn(),
    createSpace: vi.fn(),
    renameSpace: vi.fn(),
    renameAgent: vi.fn(),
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
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
    delete document.documentElement.dataset.motion;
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
    expect(await screen.findByRole("heading", { level: 1, name: "线性代数" })).toBeTruthy();
    expect(window.location.search).toBe("?space=space-9");
  });
});

describe("空间工作台智能体与设置", () => {
  beforeEach(() => {
    window.history.replaceState(null, "", "/?space=space-1");
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
    delete document.documentElement.dataset.motion;
    const space = makeSpace({
      id: "space-1",
      name: "高等数学 A",
      agent: {
        ...makeSpace().agent,
        display_name: "高等数学 A",
      },
    });
    mockedApi.getSpaces.mockResolvedValue({ ...emptyPage, total: 1, items: [space] });
    mockedApi.getSpace.mockResolvedValue(space);
    mockedApi.getTopics.mockResolvedValue(emptyPage);
    mockedApi.getDocuments.mockResolvedValue({ ...emptyPage, limit: 50 });
  });

  it("智能体默认与空间同名，可单独改名且卡片不再显示下一步标签", async () => {
    render(<App />);
    expect(
      await screen.findByRole("heading", { level: 2, name: "高等数学 A" }),
    ).toBeTruthy();
    expect(screen.queryByText(/下一步：/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "修改智能体名称" }));
    const input = (await screen.findByLabelText("智能体名称")) as HTMLInputElement;
    expect(input.value).toBe("高等数学 A");

    mockedApi.renameAgent.mockResolvedValue({
      ...makeSpace().agent,
      display_name: "高数小搭子",
    });
    fireEvent.change(input, { target: { value: " 高数小搭子 " } });
    fireEvent.click(screen.getByRole("button", { name: "保存名称" }));

    await waitFor(() =>
      expect(mockedApi.renameAgent).toHaveBeenCalledWith("space-1", "高数小搭子"),
    );
    expect(await screen.findByRole("heading", { level: 2, name: "高数小搭子" })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "高等数学 A" })).toBeTruthy();
  });

  it("设置支持切换主题与减少动效，并写入 localStorage 持久化", async () => {
    window.history.replaceState(null, "", "/");
    mockedApi.getSpaces.mockResolvedValue(emptyPage);
    const { unmount } = render(<App />);
    expect(await screen.findByText("还没有学习空间")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "设置" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("radio", { name: /深色/ }));
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("dark"));
    fireEvent.click(within(dialog).getByRole("radio", { name: /^减少动效/ }));
    await waitFor(() => expect(document.documentElement.dataset.motion).toBe("reduced"));

    expect(JSON.parse(window.localStorage.getItem("study-buddy:appearance") ?? "{}")).toEqual({
      theme: "dark",
      motion: "reduced",
    });

    unmount();
    delete document.documentElement.dataset.theme;
    delete document.documentElement.dataset.motion;
    render(<App />);
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("dark"));
    expect(document.documentElement.dataset.motion).toBe("reduced");
  });
});
