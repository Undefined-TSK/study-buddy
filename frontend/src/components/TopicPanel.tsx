import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  LoaderCircle,
  RefreshCw,
  ScanSearch,
  Sparkles,
} from "lucide-react";
import { api, getErrorMessage } from "../api";
import type { Topic } from "../types";
import { useToast } from "./Toast";

interface TopicPanelProps {
  spaceId: string;
  documentCount: number;
  onCountChange?: (count: number) => void;
}

export function TopicPanel({ spaceId, documentCount, onCountChange }: TopicPanelProps) {
  const { notify } = useToast();
  const [topics, setTopics] = useState<Topic[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [reloadKey, setReloadKey] = useState(0);

  const loadTopics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const page = await api.getTopics(spaceId);
      setTopics(page.items);
    } catch (loadError) {
      const message = getErrorMessage(loadError);
      setError(message);
      notify(message, "error");
    } finally {
      setLoading(false);
    }
  }, [spaceId, notify]);

  useEffect(() => {
    void loadTopics();
  }, [loadTopics, reloadKey]);

  useEffect(() => {
    onCountChange?.(topics.length);
  }, [topics, onCountChange]);

  const handleAnalyze = async () => {
    if (analyzing) return;
    setAnalyzing(true);
    setWarnings([]);
    try {
      const result = await api.analyzeTopics(spaceId, 20);
      setWarnings(result.warnings);
      await loadTopics();
      notify(
        `考点分析完成：新增 ${result.created} 条，更新 ${result.updated} 条（${result.source === "llm" ? "模型归纳" : "本地归纳"}）`,
      );
    } catch (analyzeError) {
      const message = getErrorMessage(analyzeError);
      setWarnings([message]);
      notify(message, "error");
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <section className="panel-section" aria-labelledby="topics-title" aria-busy={loading || analyzing}>
      <div className="section-heading">
        <div>
          <span className="eyebrow">EXAM POINTS</span>
          <h2 id="topics-title">
            考点归纳 <span className="title-count">{topics.length}</span>
          </h2>
          <p>从已入库的资料里提取可复习单元，保留页码出处；这是考点统计，不是押题。</p>
        </div>
        <button
          type="button"
          className="button button--primary"
          onClick={() => void handleAnalyze()}
          disabled={analyzing || documentCount === 0}
          title={documentCount === 0 ? "先上传并解析资料" : "根据资料重新归纳考点"}
        >
          {analyzing ? (
            <LoaderCircle className="spin" size={17} aria-hidden="true" />
          ) : (
            <ScanSearch size={17} aria-hidden="true" />
          )}
          {analyzing ? "正在归纳…" : "分析考点"}
        </button>
      </div>

      {warnings.length > 0 && (
        <ul className="warning-list" role="status">
          {warnings.map((warning) => (
            <li key={warning}>
              <AlertCircle size={15} aria-hidden="true" />
              {warning}
            </li>
          ))}
        </ul>
      )}

      {loading ? (
        <div className="document-skeletons" aria-label="正在加载考点">
          {[0, 1, 2].map((item) => (
            <div className="document-skeleton" key={item} />
          ))}
        </div>
      ) : error ? (
        <div className="content-state content-state--error" role="alert">
          <AlertCircle size={28} aria-hidden="true" />
          <h3>考点列表暂时无法加载</h3>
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
      ) : topics.length === 0 ? (
        <div className="content-state content-state--empty">
          <div className="empty-file-icon" aria-hidden="true">
            <Sparkles size={28} />
          </div>
          <h3>还没有考点</h3>
          <p>
            {documentCount === 0
              ? "先上传 PDF 资料，解析完成后即可归纳考点。"
              : "资料已上传，点击「分析考点」开始归纳。"}
          </p>
        </div>
      ) : (
        <ul className="topic-list">
          {topics.map((topic) => (
            <li className="topic-row" key={topic.id}>
              <div className="topic-head">
                <h3>{topic.title}</h3>
                <span className="topic-weight" title="权重反映资料中的篇幅与强调程度，不代表考试概率">
                  {topic.weight}
                </span>
              </div>
              <div className="topic-bar" aria-hidden="true">
                <span style={{ width: `${Math.min(100, Math.max(6, topic.weight))}%` }} />
              </div>
              <div className="topic-meta">
                {topic.chapter && <span>{topic.chapter}</span>}
                {topic.page_refs.length > 0 && (
                  <span>出处：第 {topic.page_refs.slice(0, 6).join("、")} 页</span>
                )}
                <span className="status-chip status-chip--neutral">
                  {topic.source === "llm" ? "模型归纳" : "本地归纳"}
                </span>
              </div>
              {topic.evidence && (
                <p className="topic-evidence" title={topic.evidence}>
                  {topic.evidence}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
