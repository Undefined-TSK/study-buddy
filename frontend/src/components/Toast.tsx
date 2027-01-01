import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

type ToastTone = "success" | "error" | "info";

interface ToastItem {
  id: number;
  message: string;
  tone: ToastTone;
}

interface ToastContextValue {
  notify: (message: string, tone?: ToastTone) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

// 同屏最多 3 条，避免连续提示把页面右下角的主操作按钮压住；多出来的折叠成计数提示。
const MAX_VISIBLE = 3;
// 待读数上限：计数提示要反映真实待读条数，但状态不能无限堆积。
const MAX_QUEUED = 12;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const nextId = useRef(0);
  const timers = useRef<number[]>([]);

  const dismiss = useCallback((id: number) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const notify = useCallback((message: string, tone: ToastTone = "success") => {
    const id = ++nextId.current;
    setToasts((current) => [...current, { id, message, tone }].slice(-MAX_QUEUED));
    const timer = window.setTimeout(() => dismiss(id), 4500);
    timers.current.push(timer);
  }, [dismiss]);

  useEffect(() => {
    const activeTimers = timers.current;
    return () => activeTimers.forEach((timer) => window.clearTimeout(timer));
  }, []);

  const visibleToasts = toasts.slice(-MAX_VISIBLE);
  const hiddenCount = toasts.length - visibleToasts.length;

  return (
    <ToastContext.Provider value={{ notify }}>
      {children}
      <div className="toast-viewport" aria-label="操作通知">
        {hiddenCount > 0 && <p className="toast-overflow-note">还有 {hiddenCount} 条通知</p>}
        {visibleToasts.map((toast) => {
          const Icon = toast.tone === "success" ? CheckCircle2 : toast.tone === "error" ? AlertCircle : Info;
          return (
            <div
              className={`toast toast--${toast.tone}`}
              key={toast.id}
              role={toast.tone === "error" ? "alert" : "status"}
            >
              <Icon size={19} aria-hidden="true" />
              <span>{toast.message}</span>
              <button type="button" aria-label="关闭通知" onClick={() => dismiss(toast.id)}>
                <X size={17} aria-hidden="true" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) throw new Error("useToast 必须在 ToastProvider 内使用");
  return context;
}
