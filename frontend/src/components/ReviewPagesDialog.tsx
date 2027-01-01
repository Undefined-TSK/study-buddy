import { useEffect, useState } from "react";
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  LoaderCircle,
  RefreshCw,
} from "lucide-react";
import { api, getErrorMessage, reviewImageUrl } from "../api";
import type { Document, IngestionReport, RiskPageDetail } from "../types";
import { Dialog } from "./Dialog";

interface ReviewPagesDialogProps {
  document: Document | null;
  onClose: () => void;
}

const STATUS_LABELS: Record<RiskPageDetail["status"], string> = {
  ready_text: "文本正常",
  needs_ocr: "需要 OCR",
  needs_advanced_parse: "需要高级解析",
  blank: "空白页",
};

const REASON_LABELS: Record<string, string> = {
  bad_character_ratio_exceeded: "异常字符比例过高",
  private_use_area: "含公式或嵌入字体字符，无法可靠识别",
  replacement_character: "存在无法识别的替换字符",
  control_or_format: "存在异常控制或格式字符",
  no_visible_content: "页面没有可提取文字",
  low_visible_text_with_page_image: "页面以图片为主，需要 OCR",
  insufficient_visible_text: "可提取文字过少，版面可能较复杂",
  unreliable_table_structure: "表格结构不可靠",
};

function resolveRiskPages(report: IngestionReport | null): RiskPageDetail[] {
  if (!report) return [];
  const details = report.risk_page_details ?? [];
  if (details.length > 0) return details;
  return report.risk_pages.map((pageNumber) => ({
    page_number: pageNumber,
    status: "needs_advanced_parse",
    reasons: [],
  }));
}

function getReasonLabels(page: RiskPageDetail) {
  const labels = page.reasons.map((reason) => {
    if (REASON_LABELS[reason]) return REASON_LABELS[reason];
    if (reason.startsWith("table_detection_failed")) return "表格检测失败";
    return "未通过文本质量检查";
  });
  return Array.from(new Set(labels));
}

export function ReviewPagesDialog({ document, onClose }: ReviewPagesDialogProps) {
  const documentId = document?.id ?? null;
  const [report, setReport] = useState<IngestionReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [index, setIndex] = useState(0);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [failedKey, setFailedKey] = useState<string | null>(null);

  useEffect(() => {
    if (!documentId) {
      setReport(null);
      setError(null);
      setLoading(false);
      setIndex(0);
      setLoadedKey(null);
      setFailedKey(null);
      return;
    }
    let active = true;
    setReport(null);
    setError(null);
    setLoading(true);
    setIndex(0);
    setLoadedKey(null);
    setFailedKey(null);
    api
      .getDocumentIngestion(documentId)
      .then((result) => {
        if (active) setReport(result);
      })
      .catch((loadError: unknown) => {
        if (active) setError(getErrorMessage(loadError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [documentId, reloadKey]);

  const pages = resolveRiskPages(report);
  const current = pages[index] ?? null;
  // 以「文档 + 重载轮次 + 页码」为键判断加载态，翻页时骨架立即出现，不依赖 effect 的时序。
  const imageKey =
    document && current ? `${document.id}:${reloadKey}:${current.page_number}` : null;
  const imageLoading = imageKey !== null && loadedKey !== imageKey;
  const imageFailed = imageKey !== null && failedKey === imageKey;

  useEffect(() => {
    if (!document || pages.length === 0) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        setIndex((value) => Math.max(0, value - 1));
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        setIndex((value) => Math.min(pages.length - 1, value + 1));
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [document, pages.length]);

  const emptyMessage =
    document?.status === "stored" || document?.status === "parsing"
      ? "资料仍在解析中，完成后可查看待复核页。"
      : "这份资料当前没有待复核页。";

  return (
    <Dialog
      open={document !== null}
      title="待复核页"
      description={
        document
          ? `“${document.name}”中未通过文本质量检查的页面已排除在检索之外。这里只查看原页图像，不修改解析结果。`
          : undefined
      }
      onClose={onClose}
      wide
    >
      {loading ? (
        <div className="review-state" role="status">
          <LoaderCircle className="spin" size={22} aria-hidden="true" />
          正在读取待复核页…
        </div>
      ) : error ? (
        <div className="review-state" role="alert">
          <AlertCircle size={22} aria-hidden="true" />
          <p>{error}</p>
          <button
            type="button"
            className="button button--secondary"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            <RefreshCw size={16} aria-hidden="true" />
            重新加载
          </button>
        </div>
      ) : pages.length === 0 ? (
        <div className="review-state">{emptyMessage}</div>
      ) : current && document ? (
        <div className="review-viewer">
          <div className="review-toolbar">
            <div className="review-counter">
              <strong>文档第 {current.page_number} 页</strong>
              <span>
                第 {index + 1} / {pages.length} 张待复核页
              </span>
            </div>
            <div className="review-nav">
              <button
                type="button"
                className="button button--small button--secondary"
                onClick={() => setIndex((value) => Math.max(0, value - 1))}
                disabled={index === 0}
              >
                <ChevronLeft size={16} aria-hidden="true" />
                上一页
              </button>
              <button
                type="button"
                className="button button--small button--secondary"
                onClick={() => setIndex((value) => Math.min(pages.length - 1, value + 1))}
                disabled={index >= pages.length - 1}
              >
                下一页
                <ChevronRight size={16} aria-hidden="true" />
              </button>
            </div>
          </div>
          <div className="review-reason">
            <span className="status-chip status-chip--warn">
              {STATUS_LABELS[current.status]}
            </span>
            <p>
              隔离原因：
              {getReasonLabels(current).join("；") || "未通过文本质量检查"}
            </p>
          </div>
          <div className="review-image-frame" aria-busy={imageLoading}>
            {imageFailed ? (
              <div className="review-image-error" role="alert">
                该页图像暂时无法读取，请重新解析这份资料后再试。
              </div>
            ) : (
              <>
                {imageLoading && (
                  <div className="review-image-skeleton" role="status">
                    <span className="review-image-skeleton__sheet" aria-hidden="true">
                      <span className="review-image-skeleton__line" />
                      <span className="review-image-skeleton__line" />
                      <span className="review-image-skeleton__line review-image-skeleton__line--short" />
                    </span>
                    <span className="review-image-skeleton__label">
                      <LoaderCircle className="spin" size={16} aria-hidden="true" />
                      正在加载页面图像…
                    </span>
                  </div>
                )}
                <img
                  key={current.page_number}
                  className={imageLoading ? "review-image--loading" : undefined}
                  src={reviewImageUrl(document.id, current.page_number)}
                  alt={`${document.name} 第 ${current.page_number} 页待复核页图像`}
                  onLoad={() => setLoadedKey(imageKey)}
                  onError={() => setFailedKey(imageKey)}
                />
              </>
            )}
          </div>
        </div>
      ) : (
        <div className="review-state">没有可查看的待复核页。</div>
      )}
      <div className="dialog-actions">
        <button type="button" className="button button--secondary" onClick={onClose}>
          关闭
        </button>
      </div>
    </Dialog>
  );
}
