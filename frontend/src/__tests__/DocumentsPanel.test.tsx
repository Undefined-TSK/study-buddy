import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DocumentsPanel } from "../components/DocumentsPanel";
import { ToastProvider } from "../components/Toast";
import { makeDocument, makeSpace } from "../test/fixtures";

vi.mock("../api", () => ({
  api: {
    getDocuments: vi.fn(),
    uploadDocument: vi.fn(),
    renameDocument: vi.fn(),
    deleteDocument: vi.fn(),
    reparseDocument: vi.fn(),
  },
  getErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "操作未完成，请稍后重试。",
  documentContentUrl: (id: string) => `/api/documents/${id}/content`,
  reviewImageUrl: (id: string, page: number) => `/api/documents/${id}/review/${page}`,
}));

const { api } = await import("../api");
const mockedApi = vi.mocked(api, true);

const emptyPage = { items: [], limit: 50, offset: 0, total: 0 };

function renderPanel(options: { documentCount?: number } = {}) {
  const space = makeSpace({ document_count: options.documentCount ?? 3 });
  return render(
    <ToastProvider>
      <DocumentsPanel space={space} onDocumentCountChange={() => {}} />
    </ToastProvider>,
  );
}

// 「20 页」「3 段」这类文案在多条资料上重复出现，必须先在行内收窄再断言，
// 否则 getByText 会同时命中多行而报错。
function getDocumentRow(name: string): HTMLElement {
  const row = screen.getByRole("heading", { name, level: 3 }).closest("li");
  if (!row) throw new Error(`未找到资料行：${name}`);
  return row;
}

describe("DocumentsPanel", () => {
  it("渲染资料列表：状态徽标、页数、切片段数、待复核页数与失败原因", async () => {
    mockedApi.getDocuments.mockResolvedValue({
      ...emptyPage,
      total: 3,
      items: [
        makeDocument({ id: "doc-1", name: "定积分的概念" }),
        makeDocument({
          id: "doc-2",
          name: "四级模拟卷",
          status: "partial_ready",
          risk_page_count: 17,
        }),
        makeDocument({
          id: "doc-3",
          name: "扫描讲义",
          status: "failed",
          page_count: 0,
          chunk_count: 0,
          error_message: "InvalidPDF: 文件头不是 %PDF",
        }),
      ],
    });

    renderPanel();

    expect(await screen.findByText("定积分的概念")).toBeTruthy();

    const readyRow = within(getDocumentRow("定积分的概念"));
    expect(readyRow.getByText("已入库")).toBeTruthy();
    expect(readyRow.getByText("20 页")).toBeTruthy();
    expect(readyRow.getByText("3 段")).toBeTruthy();

    const partialRow = within(getDocumentRow("四级模拟卷"));
    expect(partialRow.getByText("部分入库")).toBeTruthy();
    expect(partialRow.getByText("17 页待复核")).toBeTruthy();

    const failedRow = within(getDocumentRow("扫描讲义"));
    expect(failedRow.getByText("解析失败")).toBeTruthy();
    expect(failedRow.getByText("InvalidPDF: 文件头不是 %PDF")).toBeTruthy();
    // page_count / chunk_count 为 0 时不渲染「0 页」「0 段」这类噪音。
    expect(failedRow.queryByText(/^\d+ 页$/)).toBeNull();
  });

  it("没有资料时显示空态并给出上传入口", async () => {
    mockedApi.getDocuments.mockResolvedValue(emptyPage);

    renderPanel({ documentCount: 0 });

    expect(await screen.findByText("这张书桌还没有资料")).toBeTruthy();
    expect(screen.getByRole("button", { name: "选择 PDF 文件" })).toBeTruthy();
  });

  it("加载失败显示错误态，点「重新加载」后恢复列表", async () => {
    mockedApi.getDocuments
      .mockRejectedValueOnce(new Error("无法连接服务器"))
      .mockResolvedValueOnce({ ...emptyPage, total: 1, items: [makeDocument()] });

    renderPanel();

    expect(await screen.findByText("资料列表暂时无法加载")).toBeTruthy();
    // 错误文案同时出现在错误态与 Toast 通知里，只在错误态内断言。
    const errorState = screen.getByRole("heading", { name: "资料列表暂时无法加载" })
      .parentElement as HTMLElement;
    expect(within(errorState).getByText("无法连接服务器")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "重新加载" }));

    expect(await screen.findByText("定积分的概念")).toBeTruthy();
    await waitFor(() => expect(screen.queryByText("资料列表暂时无法加载")).toBeNull());
    expect(mockedApi.getDocuments).toHaveBeenCalledTimes(2);
  });

  it("上传非 PDF 文件时给出可读提示且不调用上传接口", async () => {
    mockedApi.getDocuments.mockResolvedValue(emptyPage);
    renderPanel({ documentCount: 0 });
    await screen.findByText("这张书桌还没有资料");

    const input = screen.getByLabelText("选择 PDF 文件");
    const textFile = new File(["hello"], "笔记.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [textFile] } });

    // 同一条提示会在面板内和 Toast 各出现一次，只断言面板内的那一处。
    const panel = within(input.closest("section") as HTMLElement);
    expect(panel.getByText("仅支持上传 PDF 文件。")).toBeTruthy();
    expect(mockedApi.uploadDocument).not.toHaveBeenCalled();
  });
});
