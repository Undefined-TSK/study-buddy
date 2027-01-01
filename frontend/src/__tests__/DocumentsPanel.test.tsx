import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DocumentsPanel } from "../components/DocumentsPanel";
import { ToastProvider } from "../components/Toast";
import { makeDocument, makeIngestionReport, makeSpace } from "../test/fixtures";

vi.mock("../api", () => ({
  api: {
    getDocuments: vi.fn(),
    uploadDocument: vi.fn(),
    renameDocument: vi.fn(),
    deleteDocument: vi.fn(),
    reparseDocument: vi.fn(),
    getDocumentIngestion: vi.fn(),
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
  const space = makeSpace({ document_count: options.documentCount ?? 4 });
  return render(
    <ToastProvider>
      <DocumentsPanel space={space} onDocumentCountChange={() => {}} />
    </ToastProvider>,
  );
}

// 同一类文案在多条资料上重复出现，必须先在行内收窄再断言，
// 否则 getByText 会同时命中多行而报错。
function getDocumentRow(name: string): HTMLElement {
  const row = screen.getByRole("heading", { name, level: 3 }).closest("li");
  if (!row) throw new Error(`未找到资料行：${name}`);
  return row;
}

describe("DocumentsPanel", () => {
  it("渲染资料列表：统一待复核状态、未纳入检索说明、页数与入库段数、失败原因", async () => {
    mockedApi.getDocuments.mockResolvedValue({
      ...emptyPage,
      total: 4,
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
          status: "needs_review",
          page_count: 25,
          chunk_count: 0,
          risk_page_count: 25,
        }),
        makeDocument({
          id: "doc-4",
          name: "损坏文件",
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
    expect(readyRow.getByText("共 20 页")).toBeTruthy();
    expect(readyRow.getByText("已入库 3 段")).toBeTruthy();
    expect(readyRow.queryByText(/未纳入检索/)).toBeNull();

    const partialRow = within(getDocumentRow("四级模拟卷"));
    expect(partialRow.getByText("待复核")).toBeTruthy();
    expect(partialRow.getByText("17 页未纳入检索")).toBeTruthy();
    expect(partialRow.queryByText("部分入库")).toBeNull();
    expect(partialRow.queryByText("需复核")).toBeNull();

    const reviewRow = within(getDocumentRow("扫描讲义"));
    expect(reviewRow.getByText("待复核")).toBeTruthy();
    expect(reviewRow.getByText("25 页未纳入检索")).toBeTruthy();
    expect(reviewRow.getByText("共 25 页")).toBeTruthy();
    expect(reviewRow.queryByText(/已入库 \d+ 段/)).toBeNull();

    const failedRow = within(getDocumentRow("损坏文件"));
    expect(failedRow.getByText("解析失败")).toBeTruthy();
    expect(failedRow.getByText("InvalidPDF: 文件头不是 %PDF")).toBeTruthy();
    // page_count / chunk_count 为 0 时不渲染「共 0 页」「已入库 0 段」这类噪音。
    expect(failedRow.queryByText(/共 \d+ 页/)).toBeNull();
  });

  it("待复核页查看器按真实风险页翻页并显示隔离原因，不请求第 1 页", async () => {
    mockedApi.getDocuments.mockResolvedValue({
      ...emptyPage,
      total: 1,
      items: [
        makeDocument({
          id: "doc-2",
          name: "高数讲义",
          status: "partial_ready",
          risk_page_count: 2,
        }),
      ],
    });
    mockedApi.getDocumentIngestion.mockResolvedValue(
      makeIngestionReport({
        document_id: "doc-2",
        status: "partial_ready",
        risk_pages: [3, 7],
        risk_page_details: [
          {
            page_number: 3,
            status: "needs_advanced_parse",
            reasons: ["bad_character_ratio_exceeded", "private_use_area"],
          },
          {
            page_number: 7,
            status: "needs_ocr",
            reasons: ["low_visible_text_with_page_image"],
          },
        ],
      }),
    );

    renderPanel();

    expect(await screen.findByText("高数讲义")).toBeTruthy();
    fireEvent.click(
      screen.getByRole("button", { name: "查看 高数讲义 的待复核页，共 2 页" }),
    );

    expect(await screen.findByRole("heading", { name: "待复核页" })).toBeTruthy();
    expect(await screen.findByText("文档第 3 页")).toBeTruthy();
    expect(
      screen.getByText(/隔离原因：异常字符比例过高；含公式或嵌入字体字符，无法可靠识别/),
    ).toBeTruthy();
    expect(mockedApi.getDocumentIngestion).toHaveBeenCalledWith("doc-2");
    expect(screen.queryByText("文档第 1 页")).toBeNull();
    const pageThreeImage = screen.getByRole("img", { name: "高数讲义 第 3 页待复核页图像" });
    expect(pageThreeImage.getAttribute("src")).toBe("/api/documents/doc-2/review/3");
    // 图片加载完成前由页面草图骨架占位，加载完成后骨架移除且图片不再隐藏。
    expect(screen.getByText("正在加载页面图像…")).toBeTruthy();
    expect(pageThreeImage.className).toBe("review-image--loading");
    fireEvent.load(pageThreeImage);
    await waitFor(() => expect(screen.queryByText("正在加载页面图像…")).toBeNull());
    expect(pageThreeImage.className).toBe("");

    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(await screen.findByText("文档第 7 页")).toBeTruthy();
    // 翻页后新图片会重新进入加载态，骨架重新出现，避免页面高度跳变。
    expect(await screen.findByText("正在加载页面图像…")).toBeTruthy();
    fireEvent.load(screen.getByRole("img", { name: "高数讲义 第 7 页待复核页图像" }));
    await waitFor(() => expect(screen.queryByText("正在加载页面图像…")).toBeNull());
    expect(
      (screen.getByRole("button", { name: "下一页" }) as HTMLButtonElement).disabled,
    ).toBe(true);
    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(await screen.findByText("文档第 3 页")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "下一页" }));

    expect(await screen.findByText("文档第 7 页")).toBeTruthy();
    expect(screen.getByText(/隔离原因：页面以图片为主，需要 OCR/)).toBeTruthy();
    expect(
      screen
        .getByRole("img", { name: "高数讲义 第 7 页待复核页图像" })
        .getAttribute("src"),
    ).toBe("/api/documents/doc-2/review/7");
    expect(
      (screen.getByRole("button", { name: "下一页" }) as HTMLButtonElement).disabled,
    ).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "上一页" }));
    expect(await screen.findByText("文档第 3 页")).toBeTruthy();
  });

  it("待复核页查看器支持失败重试、详情缺失回退与图片失败提示", async () => {
    mockedApi.getDocuments.mockResolvedValue({
      ...emptyPage,
      total: 1,
      items: [
        makeDocument({
          id: "doc-2",
          name: "高数讲义",
          status: "partial_ready",
          risk_page_count: 1,
        }),
      ],
    });
    mockedApi.getDocumentIngestion
      .mockRejectedValueOnce(new Error("读取失败"))
      .mockResolvedValueOnce(
        makeIngestionReport({
          document_id: "doc-2",
          risk_pages: [5],
          risk_page_details: [],
        }),
      );

    renderPanel();

    expect(await screen.findByText("高数讲义")).toBeTruthy();
    fireEvent.click(
      screen.getByRole("button", { name: "查看 高数讲义 的待复核页，共 1 页" }),
    );

    expect(await screen.findByText("读取失败")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "重新加载" }));

    expect(await screen.findByText("文档第 5 页")).toBeTruthy();
    expect(screen.getByText(/隔离原因：未通过文本质量检查/)).toBeTruthy();
    expect(mockedApi.getDocumentIngestion).toHaveBeenCalledTimes(2);

    fireEvent.error(
      screen.getByRole("img", { name: "高数讲义 第 5 页待复核页图像" }),
    );
    expect(
      await screen.findByText("该页图像暂时无法读取，请重新解析这份资料后再试。"),
    ).toBeTruthy();
  });

  it("待复核页为空时显示空态", async () => {
    mockedApi.getDocuments.mockResolvedValue({
      ...emptyPage,
      total: 1,
      items: [
        makeDocument({
          id: "doc-2",
          name: "高数讲义",
          status: "partial_ready",
          risk_page_count: 1,
        }),
      ],
    });
    mockedApi.getDocumentIngestion.mockResolvedValue(
      makeIngestionReport({ document_id: "doc-2", risk_pages: [], risk_page_details: [] }),
    );

    renderPanel();

    expect(await screen.findByText("高数讲义")).toBeTruthy();
    fireEvent.click(
      screen.getByRole("button", { name: "查看 高数讲义 的待复核页，共 1 页" }),
    );
    expect(await screen.findByText("这份资料当前没有待复核页。")).toBeTruthy();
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
