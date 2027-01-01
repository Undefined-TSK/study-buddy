import { useCallback, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  LoaderCircle,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { api, getErrorMessage } from "../api";
import type { Flashcard } from "../types";
import { useAsyncResource } from "../useAsyncResource";
import { useToast } from "./Toast";

interface FlashcardsPanelProps {
  spaceId: string;
}

interface FlashcardBundle {
  total: number;
  dueTotal: number;
  due: Flashcard[];
}

export function FlashcardsPanel({ spaceId }: FlashcardsPanelProps) {
  const { notify } = useToast();
  const [generating, setGenerating] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [revealed, setRevealed] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);

  const loadBundle = useCallback(async (): Promise<FlashcardBundle> => {
    const [duePage, allPage] = await Promise.all([
      api.getDueFlashcards(spaceId, { limit: 100 }),
      api.getFlashcards(spaceId, { limit: 1 }),
    ]);
    return { total: allPage.total, dueTotal: duePage.total, due: duePage.items };
  }, [spaceId]);

  const { data, loading, error, refresh, reload } = useAsyncResource<FlashcardBundle>(
    loadBundle,
    {
      initialData: { total: 0, dueTotal: 0, due: [] },
      onError: (message) => notify(message, "error"),
    },
  );

  const current = data.due[0] ?? null;

  const handleGenerate = async () => {
    if (generating) return;
    setGenerating(true);
    try {
      const result = await api.generateFlashcards(spaceId, {});
      setWarnings(result.warnings);
      await refresh(true);
      notify(
        result.created > 0
          ? `已生成 ${result.created} 张抽背卡（共 ${result.total} 张）`
          : (result.warnings[0] ?? "抽背卡已是最新"),
      );
    } catch (generateError) {
      const message = getErrorMessage(generateError);
      setWarnings([message]);
      notify(message, "error");
    } finally {
      setGenerating(false);
    }
  };

  const handleReview = async (remembered: boolean) => {
    if (!current || reviewing) return;
    setReviewing(true);
    try {
      const updated = await api.reviewFlashcard(spaceId, current.id, { remembered });
      setRevealed(false);
      setWarnings([]);
      await refresh(true);
      notify(
        remembered
          ? `记住了，下次复习：${updated.due_on}`
          : `忘记了，明天再复习：${updated.due_on}`,
      );
    } catch (reviewError) {
      notify(getErrorMessage(reviewError), "error");
    } finally {
      setReviewing(false);
    }
  };

  return (
    <section
      className="panel-section"
      aria-labelledby="flashcards-title"
      aria-busy={loading || generating || reviewing}
    >
      <div className="section-heading">
        <div>
          <span className="eyebrow">REVIEW CARDS</span>
          <h2 id="flashcards-title">互动抽背卡</h2>
          <p>从考点一键生成正反面卡片；自评只调整复习间隔，不改动掌握度。</p>
        </div>
        <button
          type="button"
          className="button button--primary"
          onClick={() => void handleGenerate()}
          disabled={generating}
        >
          {generating ? (
            <LoaderCircle className="spin" size={17} aria-hidden="true" />
          ) : (
            <Sparkles size={17} aria-hidden="true" />
          )}
          {generating ? "正在生成…" : "从考点生成抽背卡"}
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
        <div className="document-skeletons" aria-label="正在加载抽背卡">
          {[0, 1].map((item) => (
            <div className="document-skeleton" key={item} />
          ))}
        </div>
      ) : error ? (
        <div className="content-state content-state--error" role="alert">
          <AlertCircle size={28} aria-hidden="true" />
          <h3>抽背卡暂时无法加载</h3>
          <p>{error}</p>
          <button type="button" className="button button--secondary" onClick={reload}>
            <RefreshCw size={16} aria-hidden="true" />
            重新加载
          </button>
        </div>
      ) : (
        <>
          <p className="field-hint">
            今日待复习 <strong>{data.dueTotal}</strong> 张 · 卡片总数{" "}
            <strong>{data.total}</strong> 张
          </p>
          {current ? (
            <article className="flashcard" aria-label="当前抽背卡">
              <span className="eyebrow">正面</span>
              <h3 className="flashcard__front">{current.front}</h3>
              {revealed ? (
                <>
                  <div className="flashcard__back">
                    <span className="eyebrow">背面</span>
                    <p>{current.back}</p>
                    {current.topic_title && (
                      <p className="field-hint">关联考点：{current.topic_title}</p>
                    )}
                  </div>
                  <div className="flashcard__actions">
                    <button
                      type="button"
                      className="button button--secondary"
                      onClick={() => void handleReview(false)}
                      disabled={reviewing}
                    >
                      忘记
                    </button>
                    <button
                      type="button"
                      className="button button--primary"
                      onClick={() => void handleReview(true)}
                      disabled={reviewing}
                    >
                      记得
                    </button>
                  </div>
                </>
              ) : (
                <button
                  type="button"
                  className="button button--secondary"
                  onClick={() => setRevealed(true)}
                >
                  显示答案
                </button>
              )}
            </article>
          ) : (
            <div className="content-state content-state--empty">
              <div className="empty-file-icon" aria-hidden="true">
                <BookOpen size={28} />
              </div>
              <h3>{data.total === 0 ? "还没有抽背卡" : "今天没有到期的卡片"}</h3>
              <p>
                {data.total === 0
                  ? "先分析考点，再点击「从考点生成抽背卡」。"
                  : "按间隔复习，到期后会重新出现在这里。"}
              </p>
            </div>
          )}
        </>
      )}
    </section>
  );
}
