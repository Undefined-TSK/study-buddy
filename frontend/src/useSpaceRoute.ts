// 空间深链接：URL 查询参数 ?space=<id> 是「当前空间」的唯一来源。
// 刷新、复制链接、浏览器前进后退都走这里，组件不直接碰 history。
// 用查询参数而不是路径，是因为静态产物只有 / 一个入口，深路径刷新拿不到 index.html。
import { useCallback, useEffect, useState } from "react";

const SPACE_QUERY_KEY = "space";

function readSpaceIdFromUrl(): string | null {
  const value = new URLSearchParams(window.location.search).get(SPACE_QUERY_KEY);
  const spaceId = value?.trim();
  return spaceId ? spaceId : null;
}

function writeSpaceIdToUrl(spaceId: string | null, mode: "push" | "replace") {
  const url = new URL(window.location.href);
  if (spaceId) url.searchParams.set(SPACE_QUERY_KEY, spaceId);
  else url.searchParams.delete(SPACE_QUERY_KEY);

  const state = { [SPACE_QUERY_KEY]: spaceId };
  if (mode === "replace" || url.href === window.location.href) {
    window.history.replaceState(state, "", url);
    return;
  }
  window.history.pushState(state, "", url);
}

export function useSpaceRoute() {
  const [spaceId, setSpaceId] = useState<string | null>(readSpaceIdFromUrl);

  useEffect(() => {
    const syncFromUrl = () => setSpaceId(readSpaceIdFromUrl());
    window.addEventListener("popstate", syncFromUrl);
    return () => window.removeEventListener("popstate", syncFromUrl);
  }, []);

  // 进入某个空间：新开一条历史记录，后退能回到上一个空间或欢迎页。
  const openSpace = useCallback((id: string) => {
    if (readSpaceIdFromUrl() !== id) writeSpaceIdToUrl(id, "push");
    setSpaceId(id);
  }, []);

  // 回到欢迎页：replace 用于「空间已删除 / 链接失效」，避免后退又回到打不开的空间。
  const clearSpace = useCallback((mode: "push" | "replace" = "push") => {
    if (readSpaceIdFromUrl() !== null) writeSpaceIdToUrl(null, mode);
    setSpaceId(null);
  }, []);

  return { spaceId, openSpace, clearSpace };
}
