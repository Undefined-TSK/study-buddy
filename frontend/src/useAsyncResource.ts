// 面板共用的「加载 → 成功 / 失败 → 重新加载」样板，避免四个面板各写一份。
import { useCallback, useEffect, useRef, useState } from "react";
import { getErrorMessage } from "./api";

interface AsyncResourceOptions<T> {
  initialData: T;
  onError?: (message: string) => void;
}

export function useAsyncResource<T>(
  fetcher: () => Promise<T>,
  { initialData, onError }: AsyncResourceOptions<T>,
) {
  const [data, setData] = useState(initialData);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const onErrorRef = useRef(onError);
  onErrorRef.current = onError;

  // silent 用于轮询：不闪骨架、不弹通知。
  const refresh = useCallback(
    async (silent = false) => {
      if (!silent) {
        setLoading(true);
        setError(null);
      }
      try {
        setData(await fetcher());
      } catch (loadError) {
        const message = getErrorMessage(loadError);
        setError(message);
        if (!silent) onErrorRef.current?.(message);
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [fetcher],
  );

  useEffect(() => {
    void refresh();
  }, [refresh, reloadKey]);

  const reload = useCallback(() => setReloadKey((key) => key + 1), []);

  return { data, setData, loading, error, refresh, reload };
}
