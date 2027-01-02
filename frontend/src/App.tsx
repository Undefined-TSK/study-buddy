import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { ArrowRight, BookOpen, FileText, LoaderCircle, Plus } from "lucide-react";
import { api, getErrorMessage } from "./api";
import {
  applyAppearance,
  readAppearance,
  writeAppearance,
} from "./appearance";
import type { AppearancePreferences } from "./appearance";
import type { Space } from "./types";
import { useSpaceRoute } from "./useSpaceRoute";
import { AppShell } from "./components/AppShell";
import { Dialog } from "./components/Dialog";
import { SettingsDialog } from "./components/SettingsDialog";
import { SpaceWorkspace } from "./components/SpaceWorkspace";
import { ToastProvider, useToast } from "./components/Toast";

function AppContent() {
  const { notify } = useToast();
  const [spaces, setSpaces] = useState<Space[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  // 当前空间以 URL 为准：刷新、粘贴链接、前进后退都由 useSpaceRoute 统一同步。
  const { spaceId: selectedSpaceId, openSpace, clearSpace } = useSpaceRoute();
  const [createOpen, setCreateOpen] = useState(false);
  const [createName, setCreateName] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const createInputRef = useRef<HTMLInputElement>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [appearance, setAppearance] = useState<AppearancePreferences>(() => readAppearance());

  useEffect(() => {
    applyAppearance(appearance);
  }, [appearance]);

  const handleAppearanceChange = useCallback((next: AppearancePreferences) => {
    setAppearance(next);
    writeAppearance(next);
  }, []);

  const loadSpaces = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const page = await api.getSpaces();
      setSpaces(page.items);
    } catch (error) {
      const message = getErrorMessage(error);
      setLoadError(message);
      notify(message, "error");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    void loadSpaces();
  }, [loadSpaces]);

  const openCreate = () => {
    setCreateName("");
    setCreateError(null);
    setCreateOpen(true);
  };

  const handleCreate = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const name = createName.trim();
    if (!name) {
      // 自定义提示要真正显示：表单已 noValidate，原生 required 气泡不再抢先。
      setCreateError("请输入空间名称。");
      createInputRef.current?.focus();
      return;
    }
    if (creating) return;

    setCreating(true);
    setCreateError(null);
    try {
      const created = await api.createSpace(name);
      setSpaces((current) => [created, ...current]);
      openSpace(created.id);
      setCreateOpen(false);
      notify(`学习空间“${created.name}”已创建`);
    } catch (error) {
      const message = getErrorMessage(error);
      setCreateError(message);
      notify(message, "error");
    } finally {
      setCreating(false);
    }
  };

  const handleSpaceChange = useCallback((updated: Space) => {
    setSpaces((current) => current.map((space) => space.id === updated.id ? updated : space));
  }, []);

  const handleSpaceDeleted = useCallback((spaceId: string) => {
    setSpaces((current) => current.filter((space) => space.id !== spaceId));
    // 被删空间的那条历史记录直接换掉，后退不会再打开一个已不存在的空间。
    if (spaceId === selectedSpaceId) clearSpace("replace");
  }, [clearSpace, selectedSpaceId]);

  const totalDocuments = spaces.reduce((total, space) => total + space.document_count, 0);
  const summaryTitle = loading
    ? "正在加载学习空间…"
    : loadError
      ? "暂无法读取空间列表"
      : spaces.length === 0
        ? "准备好第一门课程"
        : `${spaces.length} 个学习空间`;
  const summaryMeta = loading
    ? "请稍候"
    : loadError
      ? "请看左侧提示"
      : spaces.length === 0
        ? "新建空间后上传课程资料"
        : `共 ${totalDocuments} 份 PDF 资料`;

  return (
    <>
      <AppShell
        spaces={spaces}
        loading={loading}
        error={loadError}
        selectedSpaceId={selectedSpaceId}
        onSelect={openSpace}
        onCreate={openCreate}
        onOpenSettings={() => setSettingsOpen(true)}
        onRetry={() => void loadSpaces()}
      >
        {selectedSpaceId ? (
          <SpaceWorkspace
            key={selectedSpaceId}
            spaceId={selectedSpaceId}
            onSpaceChange={handleSpaceChange}
            onSpaceDeleted={handleSpaceDeleted}
            onBackToSpaces={() => clearSpace("replace")}
          />
        ) : (
          <section className="welcome-panel">
            <div className="welcome-copy">
              <h1>{spaces.length === 0 && !loading ? "从第一间学习空间开始。" : "为一门课，留一张安静的书桌。"}</h1>
              <p>选择或新建学习空间，上传课程资料，向你的专属学习搭子提问。</p>
              <button type="button" className="button button--primary" onClick={openCreate}>
                <Plus size={18} aria-hidden="true" />
                新建学习空间
                <ArrowRight size={17} aria-hidden="true" />
              </button>
            </div>
            <div className="index-card-scene">
              <div className="index-card index-card--back" aria-hidden="true" />
              <div className="index-card index-card--front">
                <div className="index-card__top"><BookOpen size={25} /><span>空间概览</span></div>
                <strong>{summaryTitle}</strong>
                <div className="index-card__meta">
                  <FileText size={17} aria-hidden="true" />
                  {summaryMeta}
                </div>
              </div>
            </div>
          </section>
        )}
      </AppShell>

      <Dialog
        open={createOpen}
        title="新建学习空间"
        description="用课程名称命名，例如“高等数学 A”。"
        onClose={() => { if (!creating) setCreateOpen(false); }}
        closeDisabled={creating}
      >
        <form onSubmit={handleCreate} noValidate>
          <div className="form-field">
            <label htmlFor="create-space-name">空间名称</label>
            <input
              id="create-space-name"
              data-autofocus
              ref={createInputRef}
              value={createName}
              onChange={(event) => {
                setCreateName(event.target.value);
                if (createError) setCreateError(null);
              }}
              placeholder="输入课程名称"
              maxLength={60}
              disabled={creating}
              autoComplete="off"
            />
            <span className="field-hint">名称将用于空间识别与删除确认。</span>
          </div>
          {createError && <p className="form-message form-message--error" role="alert">{createError}</p>}
          <div className="dialog-actions">
            <button type="button" className="button button--secondary" onClick={() => setCreateOpen(false)} disabled={creating}>取消</button>
            <button type="submit" className="button button--primary" disabled={creating}>
              {creating ? <LoaderCircle className="spin" size={17} aria-hidden="true" /> : <Plus size={17} aria-hidden="true" />}
              {creating ? "正在创建…" : "创建空间"}
            </button>
          </div>
        </form>
      </Dialog>

      <SettingsDialog
        open={settingsOpen}
        preferences={appearance}
        onChange={handleAppearanceChange}
        onClose={() => setSettingsOpen(false)}
      />
    </>
  );
}

export default function App() {
  return <ToastProvider><AppContent /></ToastProvider>;
}
