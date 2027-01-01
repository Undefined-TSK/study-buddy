import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  AlertCircle,
  ArrowLeft,
  Bot,
  CalendarDays,
  ClipboardList,
  FileText,
  Fingerprint,
  Layers,
  LoaderCircle,
  PencilLine,
  RefreshCw,
  ScanSearch,
  ShieldCheck,
  Trash2,
  UserRound,
} from "lucide-react";
import { ApiError, api, getErrorMessage } from "../api";
import type { Space } from "../types";
import { Dialog } from "./Dialog";
import { DocumentsPanel } from "./DocumentsPanel";
import { FlashcardsPanel } from "./FlashcardsPanel";
import { PlanPanel } from "./PlanPanel";
import { PracticePanel } from "./PracticePanel";
import { ProfilePanel } from "./ProfilePanel";
import { TopicPanel } from "./TopicPanel";
import { useToast } from "./Toast";

interface SpaceWorkspaceProps {
  spaceId: string;
  onSpaceChange: (space: Space) => void;
  onSpaceDeleted: (spaceId: string) => void;
  onBackToSpaces: () => void;
}

type TabId = "documents" | "topics" | "plan" | "practice" | "flashcards" | "profile";

const TABS: { id: TabId; label: string; icon: typeof FileText }[] = [
  { id: "documents", label: "资料", icon: FileText },
  { id: "topics", label: "考点", icon: ScanSearch },
  { id: "plan", label: "计划", icon: CalendarDays },
  { id: "practice", label: "练习", icon: ClipboardList },
  { id: "flashcards", label: "抽背卡", icon: Layers },
  { id: "profile", label: "画像", icon: UserRound },
];

const dateFormatter = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric",
  month: "long",
  day: "numeric",
});

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "日期未知" : dateFormatter.format(date);
}

export function SpaceWorkspace({
  spaceId,
  onSpaceChange,
  onSpaceDeleted,
  onBackToSpaces,
}: SpaceWorkspaceProps) {
  const { notify } = useToast();
  const [space, setSpace] = useState<Space | null>(null);
  const [spaceLoading, setSpaceLoading] = useState(true);
  const [spaceError, setSpaceError] = useState<string | null>(null);
  // 链接里的空间 id 不存在（或已被删除）时，不给「重试」按钮，只引导回空间列表。
  const [spaceMissing, setSpaceMissing] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [tab, setTab] = useState<TabId>("documents");
  const [topicCount, setTopicCount] = useState(0);

  const [renameOpen, setRenameOpen] = useState(false);
  const [spaceName, setSpaceName] = useState("");
  const [renaming, setRenaming] = useState(false);
  const [renameError, setRenameError] = useState<string | null>(null);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [confirmName, setConfirmName] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setSpaceLoading(true);
    setSpaceError(null);
    setSpaceMissing(false);
    api
      .getSpace(spaceId)
      .then((result) => {
        if (active) setSpace(result);
      })
      .catch((error: unknown) => {
        if (!active) return;
        const missing = error instanceof ApiError && (error.status === 404 || error.code === "SPACE_NOT_FOUND");
        const message = missing
          ? "该学习空间不存在或已被删除，请从左侧空间列表重新选择。"
          : getErrorMessage(error);
        setSpaceMissing(missing);
        setSpaceError(message);
        notify(message, "error");
      })
      .finally(() => {
        if (active) setSpaceLoading(false);
      });
    return () => {
      active = false;
    };
  }, [spaceId, reloadKey, notify]);

  useEffect(() => {
    let active = true;
    api
      .getTopics(spaceId, { limit: 1 })
      .then((page) => {
        if (active) setTopicCount(page.total);
      })
      .catch(() => {
        if (active) setTopicCount(0);
      });
    return () => {
      active = false;
    };
  }, [spaceId, tab]);

  const commitSpace = useCallback(
    (updated: Space) => {
      setSpace(updated);
      onSpaceChange(updated);
    },
    [onSpaceChange],
  );

  const handleDocumentCountChange = (count: number) => {
    if (space) commitSpace({ ...space, document_count: count });
  };

  const handleRenameSpace = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const name = spaceName.trim();
    if (!space || !name || renaming) return;
    setRenaming(true);
    setRenameError(null);
    try {
      const updated = await api.renameSpace(space.id, name);
      commitSpace(updated);
      setRenameOpen(false);
      notify("空间名称已更新");
    } catch (error) {
      const message = getErrorMessage(error);
      setRenameError(message);
      notify(message, "error");
    } finally {
      setRenaming(false);
    }
  };

  const handleDeleteSpace = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!space || confirmName !== space.name || deleting) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.deleteSpace(space.id, confirmName);
      notify(`学习空间“${space.name}”已永久删除`);
      onSpaceDeleted(space.id);
    } catch (error) {
      const message = getErrorMessage(error);
      setDeleteError(message);
      notify(message, "error");
    } finally {
      setDeleting(false);
    }
  };

  if (spaceLoading) {
    return (
      <div className="workspace-loading" aria-label="正在加载学习空间" aria-busy="true">
        <LoaderCircle className="spin" size={28} aria-hidden="true" />
        <p>正在铺开课程书桌…</p>
      </div>
    );
  }

  if (!space) {
    return (
      <section className="page-state" role="alert">
        <AlertCircle size={30} aria-hidden="true" />
        <h1>{spaceMissing ? "找不到这个学习空间" : "无法打开学习空间"}</h1>
        <p>{spaceError ?? "空间不存在或已被删除。"}</p>
        {spaceMissing ? (
          <button type="button" className="button button--secondary" onClick={onBackToSpaces}>
            <ArrowLeft size={17} aria-hidden="true" />
            返回空间列表
          </button>
        ) : (
          <button
            type="button"
            className="button button--secondary"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            <RefreshCw size={17} aria-hidden="true" />
            重新加载
          </button>
        )}
      </section>
    );
  }

  const normalizedAgentId = space.agent.id
    .replace(/[^a-zA-Z0-9]/g, "")
    .slice(0, 8)
    .toUpperCase();

  return (
    <div className="workspace">
      <header className="workspace-header">
        <div>
          <span className="eyebrow">LEARNING SPACE / 学习空间</span>
          <h1>{space.name}</h1>
          <p className="workspace-meta">
            创建于 {formatDate(space.created_at)}
            <span aria-hidden="true">·</span>
            {space.document_count} 份 PDF 资料
            <span aria-hidden="true">·</span>
            {topicCount} 个考点
          </p>
        </div>
        <div className="workspace-actions">
          <button
            type="button"
            className="button button--secondary"
            onClick={() => {
              setSpaceName(space.name);
              setRenameError(null);
              setRenameOpen(true);
            }}
          >
            <PencilLine size={16} aria-hidden="true" />
            重命名
          </button>
          <button
            type="button"
            className="button button--danger-quiet"
            onClick={() => {
              setConfirmName("");
              setDeleteError(null);
              setDeleteOpen(true);
            }}
          >
            <Trash2 size={16} aria-hidden="true" />
            删除空间
          </button>
        </div>
      </header>

      <section className="agent-card" aria-labelledby="agent-title">
        <div className="agent-card__tab">SPACE AGENT · 专属</div>
        <div className="agent-card__icon" aria-hidden="true">
          <Bot size={31} strokeWidth={1.6} />
        </div>
        <div className="agent-card__content">
          <span className="agent-card__kicker">当前空间的课程学习搭档</span>
          <h2 id="agent-title">{space.agent.display_name}</h2>
          <div className="agent-card__details">
            <span title={`完整 Agent ID：${space.agent.id}`}>
              <Fingerprint size={16} aria-hidden="true" />
              AG-{normalizedAgentId || space.agent.id}
            </span>
            <span>
              <ShieldCheck size={16} aria-hidden="true" />
              一对一 / 空间隔离
            </span>
          </div>
        </div>
        <div className="agent-card__folio" aria-hidden="true">
          1 : 1
        </div>
      </section>

      <div className="tab-bar" role="tablist" aria-label="空间功能">
        {TABS.map((item) => {
          const Icon = item.icon;
          const selected = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              id={`tab-${item.id}`}
              aria-selected={selected}
              aria-controls={`panel-${item.id}`}
              className={`tab-button${selected ? " tab-button--active" : ""}`}
              onClick={() => setTab(item.id)}
            >
              <Icon size={17} aria-hidden="true" />
              {item.label}
            </button>
          );
        })}
      </div>

      <div
        className="tab-panel"
        role="tabpanel"
        id={`panel-${tab}`}
        aria-labelledby={`tab-${tab}`}
        tabIndex={0}
      >
        {tab === "documents" && (
          <DocumentsPanel space={space} onDocumentCountChange={handleDocumentCountChange} />
        )}
        {tab === "topics" && (
          <TopicPanel
            spaceId={space.id}
            documentCount={space.document_count}
            onCountChange={setTopicCount}
          />
        )}
        {tab === "plan" && <PlanPanel spaceId={space.id} topicCount={topicCount} />}
        {tab === "practice" && <PracticePanel spaceId={space.id} />}
        {tab === "flashcards" && <FlashcardsPanel spaceId={space.id} />}
        {tab === "profile" && <ProfilePanel spaceId={space.id} />}
      </div>

      <Dialog
        open={renameOpen}
        title="重命名学习空间"
        description="新名称会同步显示在空间列表、专属 Agent 与当前工作台。"
        onClose={() => {
          if (!renaming) setRenameOpen(false);
        }}
        closeDisabled={renaming}
      >
        <form onSubmit={handleRenameSpace}>
          <div className="form-field">
            <label htmlFor="rename-space-name">空间名称</label>
            <input
              id="rename-space-name"
              data-autofocus
              value={spaceName}
              onChange={(event) => setSpaceName(event.target.value)}
              maxLength={60}
              required
              disabled={renaming}
              autoComplete="off"
            />
          </div>
          {renameError && (
            <p className="form-message form-message--error" role="alert">
              {renameError}
            </p>
          )}
          <div className="dialog-actions">
            <button
              type="button"
              className="button button--secondary"
              onClick={() => setRenameOpen(false)}
              disabled={renaming}
            >
              取消
            </button>
            <button
              type="submit"
              className="button button--primary"
              disabled={renaming || !spaceName.trim()}
            >
              {renaming && <LoaderCircle className="spin" size={17} aria-hidden="true" />}
              {renaming ? "正在保存…" : "保存名称"}
            </button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={deleteOpen}
        title="永久删除学习空间？"
        description="此操作不可恢复，空间、专属 Agent、资料、考点与复习清单都会被永久删除。"
        onClose={() => {
          if (!deleting) setDeleteOpen(false);
        }}
        closeDisabled={deleting}
        danger
      >
        <form onSubmit={handleDeleteSpace}>
          <div className="danger-notice">
            <AlertCircle size={20} aria-hidden="true" />
            <p>
              请输入完整空间名称 <strong>{space.name}</strong> 以确认删除。
            </p>
          </div>
          <div className="form-field">
            <label htmlFor="delete-space-confirm">确认空间名称</label>
            <input
              id="delete-space-confirm"
              data-autofocus
              value={confirmName}
              onChange={(event) => setConfirmName(event.target.value)}
              placeholder={space.name}
              required
              disabled={deleting}
              autoComplete="off"
              spellCheck={false}
            />
          </div>
          {deleteError && (
            <p className="form-message form-message--error" role="alert">
              {deleteError}
            </p>
          )}
          <div className="dialog-actions">
            <button
              type="button"
              className="button button--secondary"
              onClick={() => setDeleteOpen(false)}
              disabled={deleting}
            >
              取消
            </button>
            <button
              type="submit"
              className="button button--danger"
              disabled={deleting || confirmName !== space.name}
            >
              {deleting ? (
                <LoaderCircle className="spin" size={17} aria-hidden="true" />
              ) : (
                <Trash2 size={17} aria-hidden="true" />
              )}
              {deleting ? "正在删除…" : "永久删除"}
            </button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
