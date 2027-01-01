import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import {
  AlertCircle,
  ExternalLink,
  FileText,
  FileUp,
  Image as ImageIcon,
  LoaderCircle,
  PencilLine,
  RefreshCw,
  Trash2,
  Upload,
} from "lucide-react";
import { api, documentContentUrl, getErrorMessage, reviewImageUrl } from "../api";
import type { Document, DocumentStatus, Space } from "../types";
import { Dialog } from "./Dialog";
import { useToast } from "./Toast";

interface DocumentsPanelProps {
  space: Space;
  onDocumentCountChange: (count: number) => void;
}

const dateFormatter = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric",
  month: "long",
  day: "numeric",
});

const STATUS_META: Record<DocumentStatus, { label: string; tone: string }> = {
  stored: { label: "待解析", tone: "neutral" },
  parsing: { label: "解析中", tone: "active" },
  ready: { label: "已入库", tone: "ok" },
  partial_ready: { label: "部分入库", tone: "warn" },
  needs_review: { label: "需复核", tone: "warn" },
  failed: { label: "解析失败", tone: "danger" },
};

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "日期未知" : dateFormatter.format(date);
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function DocumentsPanel({ space, onDocumentCountChange }: DocumentsPanelProps) {
  const { notify } = useToast();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const [renamingDocument, setRenamingDocument] = useState<Document | null>(null);
  const [documentName, setDocumentName] = useState("");
  const [documentSaving, setDocumentSaving] = useState(false);
  const [documentRenameError, setDocumentRenameError] = useState<string | null>(null);

  const [deletingDocument, setDeletingDocument] = useState<Document | null>(null);
  const [documentDeleting, setDocumentDeleting] = useState(false);
  const [documentDeleteError, setDocumentDeleteError] = useState<string | null>(null);

  const loadDocuments = useCallback(
    async (silent = false) => {
      if (!silent) {
        setLoading(true);
        setLoadError(null);
      }
      try {
        const page = await api.getDocuments(space.id);
        setDocuments(page.items);
      } catch (error) {
        const message = getErrorMessage(error);
        setLoadError(message);
        if (!silent) notify(message, "error");
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [space.id, notify],
  );

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments, reloadKey]);

  const parsing = documents.some((item) => item.status === "parsing");
  useEffect(() => {
    if (!parsing) return;
    const timer = window.setTimeout(() => void loadDocuments(true), 2500);
    return () => window.clearTimeout(timer);
  }, [parsing, documents, loadDocuments]);

  const handleUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || uploading) return;
    if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      const message = "仅支持上传 PDF 文件。";
      setUploadError(message);
      notify(message, "error");
      return;
    }

    setUploading(true);
    setUploadError(null);
    try {
      const name = file.name.replace(/\.pdf$/i, "").trim() || file.name;
      const uploaded = await api.uploadDocument(space.id, file, name);
      setDocuments((current) => [uploaded, ...current]);
      onDocumentCountChange(space.document_count + 1);
      notify(`PDF“${uploaded.name}”已上传，正在后台解析`);
    } catch (error) {
      const message = getErrorMessage(error);
      setUploadError(message);
      notify(message, "error");
    } finally {
      setUploading(false);
    }
  };

  const handleReparse = async (document: Document) => {
    try {
      const updated = await api.reparseDocument(document.id);
      setDocuments((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      notify("已重新排队解析");
    } catch (error) {
      notify(getErrorMessage(error), "error");
    }
  };

  const handleRenameDocument = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const name = documentName.trim();
    if (!renamingDocument || !name || documentSaving) return;
    setDocumentSaving(true);
    setDocumentRenameError(null);
    try {
      const updated = await api.renameDocument(renamingDocument.id, name);
      setDocuments((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setRenamingDocument(null);
      notify("资料名称已更新");
    } catch (error) {
      const message = getErrorMessage(error);
      setDocumentRenameError(message);
      notify(message, "error");
    } finally {
      setDocumentSaving(false);
    }
  };

  const handleDeleteDocument = async () => {
    if (!deletingDocument || documentDeleting) return;
    setDocumentDeleting(true);
    setDocumentDeleteError(null);
    try {
      await api.deleteDocument(deletingDocument.id);
      setDocuments((current) => current.filter((item) => item.id !== deletingDocument.id));
      onDocumentCountChange(Math.max(0, space.document_count - 1));
      setDeletingDocument(null);
      notify("PDF 资料已删除");
    } catch (error) {
      const message = getErrorMessage(error);
      setDocumentDeleteError(message);
      notify(message, "error");
    } finally {
      setDocumentDeleting(false);
    }
  };

  return (
    <section
      className="documents-section"
      aria-labelledby="documents-title"
      aria-busy={loading || uploading}
    >
      <div className="section-heading">
        <div>
          <span className="eyebrow">COURSE MATERIALS</span>
          <h2 id="documents-title">
            PDF 资料 <span className="title-count">{space.document_count}</span>
          </h2>
          <p>上传课程讲义、试卷与参考材料；解析只在本地完成，风险页会单独标记。</p>
        </div>
        <button
          type="button"
          className="button button--primary"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
        >
          {uploading ? (
            <LoaderCircle className="spin" size={17} aria-hidden="true" />
          ) : (
            <Upload size={17} aria-hidden="true" />
          )}
          {uploading ? "正在上传…" : "上传 PDF"}
        </button>
      </div>

      <input
        ref={fileInputRef}
        className="visually-hidden"
        type="file"
        accept="application/pdf,.pdf"
        aria-label="选择 PDF 文件"
        disabled={uploading}
        onChange={handleUpload}
      />

      {uploading && (
        <div className="upload-progress" role="status">
          <LoaderCircle className="spin" size={18} aria-hidden="true" />
          正在上传 PDF，请保持当前页面打开…
        </div>
      )}
      {uploadError && (
        <p className="inline-error" role="alert">
          <AlertCircle size={17} aria-hidden="true" />
          {uploadError}
        </p>
      )}
      {parsing && (
        <p className="inline-hint" role="status">
          <LoaderCircle className="spin" size={16} aria-hidden="true" />
          后台正在解析资料，页面会自动刷新状态。
        </p>
      )}

      {loading ? (
        <div className="document-skeletons" aria-label="正在加载 PDF 资料">
          {[0, 1, 2].map((item) => (
            <div className="document-skeleton" key={item} />
          ))}
        </div>
      ) : loadError ? (
        <div className="content-state content-state--error" role="alert">
          <AlertCircle size={28} aria-hidden="true" />
          <h3>资料列表暂时无法加载</h3>
          <p>{loadError}</p>
          <button
            type="button"
            className="button button--secondary"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            <RefreshCw size={16} aria-hidden="true" />
            重新加载
          </button>
        </div>
      ) : documents.length === 0 ? (
        <div className="content-state content-state--empty">
          <div className="empty-file-icon" aria-hidden="true">
            <FileUp size={29} />
          </div>
          <h3>这张书桌还没有资料</h3>
          <p>上传第一份 PDF，建立当前课程的资料夹。</p>
          <button
            type="button"
            className="button button--secondary"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
          >
            <Upload size={16} aria-hidden="true" />
            选择 PDF 文件
          </button>
        </div>
      ) : (
        <ul className="document-list">
          {documents.map((document) => {
            const meta = STATUS_META[document.status];
            return (
              <li className="document-row" key={document.id}>
                <div className="document-icon" aria-hidden="true">
                  <FileText size={24} />
                  <span>PDF</span>
                </div>
                <div className="document-info">
                  <h3 title={document.name}>{document.name}</h3>
                  <p title={document.original_filename}>{document.original_filename}</p>
                  <div className="document-meta">
                    <span>{formatSize(document.size_bytes)}</span>
                    <span>{formatDate(document.created_at)}</span>
                    <span className={`status-chip status-chip--${meta.tone}`}>
                      {document.status === "parsing" && (
                        <LoaderCircle className="spin" size={12} aria-hidden="true" />
                      )}
                      {meta.label}
                    </span>
                    {document.page_count > 0 && <span>{document.page_count} 页</span>}
                    {document.chunk_count > 0 && <span>{document.chunk_count} 段</span>}
                    {document.risk_page_count > 0 && (
                      <span className="status-chip status-chip--warn">
                        {document.risk_page_count} 页待复核
                      </span>
                    )}
                  </div>
                  {document.error_message && (
                    <p className="document-error" role="alert">
                      {document.error_message}
                    </p>
                  )}
                </div>
                <div className="document-actions">
                  <a
                    className="button button--small button--secondary"
                    href={documentContentUrl(document.id)}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={`在新窗口查看 ${document.name}`}
                  >
                    <ExternalLink size={16} aria-hidden="true" />
                    <span>查看</span>
                  </a>
                  {document.risk_page_count > 0 && (
                    <a
                      className="button button--small button--secondary"
                      href={reviewImageUrl(document.id, 1)}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={`查看 ${document.name} 的第 1 页审阅图`}
                    >
                      <ImageIcon size={16} aria-hidden="true" />
                      <span>审阅图</span>
                    </a>
                  )}
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`重新解析 ${document.name}`}
                    title="重新解析"
                    onClick={() => void handleReparse(document)}
                    disabled={document.status === "parsing"}
                  >
                    <RefreshCw size={17} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`重命名 ${document.name}`}
                    title="重命名"
                    onClick={() => {
                      setRenamingDocument(document);
                      setDocumentName(document.name);
                      setDocumentRenameError(null);
                    }}
                  >
                    <PencilLine size={17} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    className="icon-button icon-button--danger"
                    aria-label={`删除 ${document.name}`}
                    title="删除"
                    onClick={() => {
                      setDeletingDocument(document);
                      setDocumentDeleteError(null);
                    }}
                  >
                    <Trash2 size={17} aria-hidden="true" />
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <Dialog
        open={renamingDocument !== null}
        title="重命名 PDF 资料"
        description="仅修改资料在空间中显示的名称，不修改原始文件名。"
        onClose={() => {
          if (!documentSaving) setRenamingDocument(null);
        }}
        closeDisabled={documentSaving}
      >
        <form onSubmit={handleRenameDocument}>
          <div className="form-field">
            <label htmlFor="rename-document-name">资料名称</label>
            <input
              id="rename-document-name"
              data-autofocus
              value={documentName}
              onChange={(event) => setDocumentName(event.target.value)}
              maxLength={120}
              required
              disabled={documentSaving}
              autoComplete="off"
            />
          </div>
          {documentRenameError && (
            <p className="form-message form-message--error" role="alert">
              {documentRenameError}
            </p>
          )}
          <div className="dialog-actions">
            <button
              type="button"
              className="button button--secondary"
              onClick={() => setRenamingDocument(null)}
              disabled={documentSaving}
            >
              取消
            </button>
            <button
              type="submit"
              className="button button--primary"
              disabled={documentSaving || !documentName.trim()}
            >
              {documentSaving && <LoaderCircle className="spin" size={17} aria-hidden="true" />}
              {documentSaving ? "正在保存…" : "保存名称"}
            </button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={deletingDocument !== null}
        title="删除这份 PDF 资料？"
        description={`“${deletingDocument?.name ?? ""}”将从当前空间中删除，删除后无法恢复。`}
        onClose={() => {
          if (!documentDeleting) setDeletingDocument(null);
        }}
        closeDisabled={documentDeleting}
        danger
      >
        {documentDeleteError && (
          <p className="form-message form-message--error" role="alert">
            {documentDeleteError}
          </p>
        )}
        <div className="dialog-actions">
          <button
            type="button"
            className="button button--secondary"
            onClick={() => setDeletingDocument(null)}
            disabled={documentDeleting}
          >
            取消
          </button>
          <button
            type="button"
            className="button button--danger"
            onClick={() => void handleDeleteDocument()}
            disabled={documentDeleting}
          >
            {documentDeleting ? (
              <LoaderCircle className="spin" size={17} aria-hidden="true" />
            ) : (
              <Trash2 size={17} aria-hidden="true" />
            )}
            {documentDeleting ? "正在删除…" : "确认删除"}
          </button>
        </div>
      </Dialog>
    </section>
  );
}
