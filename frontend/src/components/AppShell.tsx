import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import {
  AlertCircle,
  ChevronRight,
  FileText,
  FolderOpen,
  Menu,
  Plus,
  RefreshCw,
  Settings,
  X,
} from "lucide-react";
import type { Space } from "../types";

function BrandGlyph({ size = 23 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <path
        d="M6.5 9.8c3.2-.8 6.4 0 9.5 2.1 3.1-2.1 6.3-2.9 9.5-2.1v11.4c-3.2-.6-6.4.2-9.5 2.3-3.1-2.1-6.3-2.9-9.5-2.3V9.8Z"
        fill="currentColor"
      />
      <path d="M16 11.9v11.6" stroke="var(--ink)" strokeWidth="1.3" strokeLinecap="round" />
      <path
        d="M25 13.5h-6.2a1.8 1.8 0 0 0-1.8 1.8v2.8a1.8 1.8 0 0 0 1.8 1.8h2l2 1.6v-1.6h2.2a1.8 1.8 0 0 0 1.8-1.8v-2.8a1.8 1.8 0 0 0-1.8-1.8Z"
        fill="var(--accent)"
        stroke="currentColor"
        strokeWidth="1"
      />
    </svg>
  );
}

interface AppShellProps {
  spaces: Space[];
  loading: boolean;
  error: string | null;
  selectedSpaceId: string | null;
  onSelect: (id: string) => void;
  onCreate: () => void;
  onOpenSettings: () => void;
  onRetry: () => void;
  children: ReactNode;
}

export function AppShell({
  spaces,
  loading,
  error,
  selectedSpaceId,
  onSelect,
  onCreate,
  onOpenSettings,
  onRetry,
  children,
}: AppShellProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const totalDocuments = spaces.reduce((total, space) => total + space.document_count, 0);
  const summary = loading
    ? "正在加载空间…"
    : error
      ? "空间列表暂不可用"
      : spaces.length === 0
        ? "还没有空间，新建后开始整理资料。"
        : `共 ${spaces.length} 个空间，${totalDocuments} 份资料`;

  useEffect(() => {
    if (!drawerOpen) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [drawerOpen]);

  const createSpace = () => {
    setDrawerOpen(false);
    onCreate();
  };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">跳到主内容</a>
      {drawerOpen && (
        <button
          type="button"
          className="drawer-scrim"
          aria-label="关闭空间导航"
          onClick={() => setDrawerOpen(false)}
        />
      )}
      <aside
        id="space-navigation"
        className={`sidebar${drawerOpen ? " sidebar--open" : ""}`}
        aria-label="学习空间导航"
      >
        <div className="brand-row">
          <div className="brand-mark" aria-hidden="true"><BrandGlyph /></div>
          <div className="brand-copy">
            <strong>Study Buddy</strong>
            <span>你的学习搭子</span>
          </div>
          <button
            type="button"
            className="icon-button drawer-close"
            aria-label="关闭空间导航"
            onClick={() => setDrawerOpen(false)}
          >
            <X size={20} aria-hidden="true" />
          </button>
        </div>

        <button type="button" className="button button--primary new-space-button" onClick={createSpace}>
          <Plus size={18} aria-hidden="true" />
          新建空间
        </button>

        <div className="sidebar-section-heading">
          <span>我的学习空间</span>
          {!loading && !error && <span className="count-label">{spaces.length}</span>}
        </div>

        <nav className="space-nav" aria-label="空间列表" aria-busy={loading}>
          {loading ? (
            <div className="space-skeletons" aria-label="正在加载空间列表">
              {[0, 1, 2].map((item) => <div className="space-skeleton" key={item} />)}
            </div>
          ) : error ? (
            <div className="sidebar-state" role="alert">
              <AlertCircle size={20} aria-hidden="true" />
              <p>{error}</p>
              <button type="button" className="text-button" onClick={onRetry}>
                <RefreshCw size={15} aria-hidden="true" />重新加载
              </button>
            </div>
          ) : spaces.length === 0 ? (
            <div className="sidebar-state sidebar-state--empty">
              <FolderOpen size={25} aria-hidden="true" />
              <p>还没有学习空间</p>
              <span>为一门课程建立第一张书桌。</span>
            </div>
          ) : (
            <ul className="space-list">
              {spaces.map((space) => {
                const selected = selectedSpaceId === space.id;
                return (
                  <li key={space.id}>
                    <button
                      type="button"
                      className={`space-link${selected ? " space-link--active" : ""}`}
                      aria-current={selected ? "page" : undefined}
                      title={space.name}
                      onClick={() => {
                        onSelect(space.id);
                        setDrawerOpen(false);
                      }}
                    >
                      <span className="space-link__marker" aria-hidden="true" />
                      <span className="space-link__copy">
                        <strong>{space.name}</strong>
                        <span><FileText size={13} aria-hidden="true" />{space.document_count} 份资料</span>
                      </span>
                      <ChevronRight className="space-link__arrow" size={17} aria-hidden="true" />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </nav>

        <button
          type="button"
          className="sidebar-settings"
          onClick={() => {
            setDrawerOpen(false);
            onOpenSettings();
          }}
        >
          <Settings size={17} aria-hidden="true" />
          设置
        </button>

        <div className="sidebar-summary" aria-live="polite">
          {summary}
        </div>
      </aside>

      <div className="main-shell">
        <header className="mobile-header">
          <button
            type="button"
            className="icon-button"
            aria-label="打开空间导航"
            aria-controls="space-navigation"
            aria-expanded={drawerOpen}
            onClick={() => setDrawerOpen(true)}
          >
            <Menu size={22} aria-hidden="true" />
          </button>
          <div className="mobile-brand"><BrandGlyph size={19} />Study Buddy</div>
          <button type="button" className="icon-button" aria-label="新建空间" onClick={createSpace}>
            <Plus size={21} aria-hidden="true" />
          </button>
        </header>
        <main id="main-content" className="main-content">{children}</main>
      </div>
    </div>
  );
}
