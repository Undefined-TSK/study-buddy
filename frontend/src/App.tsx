import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { ArrowRight, BookOpen, FileText, LoaderCircle, Plus } from "lucide-react";
import { api, getErrorMessage } from "./api";
import type { Space } from "./types";
import { useSpaceRoute } from "./useSpaceRoute";
import { AppShell } from "./components/AppShell";
import { Dialog } from "./components/Dialog";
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

  return (
    <>
      <AppShell
        spaces={spaces}
        loading={loading}
        error={loadError}
        selectedSpaceId={selectedSpaceId}
        onSelect={openSpace}
        onCreate={openCreate}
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
              <span className="eyebrow">ACADEMIC DESK · 课程学习空间</span>
              <h1>{spaces.length === 0 && !loading ? "从第一间学习空间开始。" : "为一门课，留一张安静的书桌。"}</h1>
              <p>选择或新建学习空间，集中管理课程 PDF 资料，并查看这门课的一对一专属 Agent。</p>
              <button type="button" className="button button--primary" onClick={openCreate}>
                <Plus size={18} aria-hidden="true" />
                新建学习空间
                <ArrowRight size={17} aria-hidden="true" />
              </button>
            </div>
            <div className="index-card-scene" aria-hidden="true">
              <div className="index-card index-card--back" />
              <div className="index-card index-card--front">
                <div className="index-card__top"><BookOpen size={25} /><span>COURSE DESK</span></div>
                <strong>课程资料，各就其位。</strong>
                <div className="index-card__rule" />
                <div className="index-card__meta"><FileText size={17} />PDF COLLECTION</div>
                <span className="index-card__number">01</span>
              </div>
            </div>
          </section>
        )}
      </AppShell>

      <Dialog
        open={createOpen}
        title="新建学习空间"
        description="用课程名称命名，例如“高等数学 A”。系统会为空间建立专属 Agent。"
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
    </>
  );
}

export default function App() {
  return <ToastProvider><AppContent /></ToastProvider>;
}
