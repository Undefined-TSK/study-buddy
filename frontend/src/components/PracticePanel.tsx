import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import {
  AlertCircle,
  Calculator,
  CheckCircle2,
  ClipboardList,
  LoaderCircle,
  MessageCircle,
  RefreshCw,
  Send,
  Sparkles,
  XCircle,
} from "lucide-react";
import { api, getErrorMessage } from "../api";
import type {
  ErrorRecord,
  ErrorType,
  ExplainResponse,
  MockExamGenerateResponse,
  MockExamSubmitResponse,
  Topic,
  TopicMastery,
  TutoringTurnResponse,
  VerifyResponse,
} from "../types";
import { useAsyncResource } from "../useAsyncResource";
import { useToast } from "./Toast";

interface PracticePanelProps {
  spaceId: string;
}

interface ChatMessage {
  id: number;
  role: "coach" | "student";
  text: string;
}

interface TutorState {
  sessionId: string | null;
  busy: boolean;
  finished: boolean;
  solved: boolean;
  messages: ChatMessage[];
  reply: string;
}

interface VerifyStepDraft {
  expression: string;
  claimed: string;
}

type ErrorFilter = "open" | "resolved" | "all";

const ERROR_TYPE_LABELS: Record<ErrorType, string> = {
  concept: "概念理解",
  calculation: "计算错误",
  reading: "审题偏差",
  unanswered: "未作答",
};

function emptyTutor(): TutorState {
  return { sessionId: null, busy: false, finished: false, solved: false, messages: [], reply: "" };
}

export function PracticePanel({ spaceId }: PracticePanelProps) {
  const { notify } = useToast();
  const messageSeq = useRef(0);

  const loadTopics = useCallback(async () => (await api.getTopics(spaceId)).items, [spaceId]);
  const {
    data: topics,
    loading: topicsLoading,
    error: topicsError,
    reload: reloadTopics,
  } = useAsyncResource<Topic[]>(loadTopics, {
    initialData: [],
    onError: (message) => notify(message, "error"),
  });

  const [topicId, setTopicId] = useState("");
  useEffect(() => {
    if (topics.length === 0) {
      if (topicId) setTopicId("");
      return;
    }
    if (!topics.some((topic) => topic.id === topicId)) setTopicId(topics[0].id);
  }, [topics, topicId]);
  const activeTopicId = topics.some((topic) => topic.id === topicId)
    ? topicId
    : (topics[0]?.id ?? "");

  const [mastery, setMastery] = useState<TopicMastery[]>([]);
  const [masteryLoading, setMasteryLoading] = useState(true);
  const refreshMastery = useCallback(async () => {
    try {
      setMastery((await api.getMastery(spaceId, { limit: 60 })).items);
    } catch (error) {
      notify(getErrorMessage(error), "error");
    } finally {
      setMasteryLoading(false);
    }
  }, [spaceId, notify]);

  const [errorFilter, setErrorFilter] = useState<ErrorFilter>("open");
  const [errorRecords, setErrorRecords] = useState<ErrorRecord[]>([]);
  const refreshErrors = useCallback(
    async (filter: ErrorFilter) => {
      try {
        const page = await api.getErrors(spaceId, {
          limit: 100,
          status: filter === "all" ? undefined : filter,
        });
        setErrorRecords(page.items);
      } catch (error) {
        notify(getErrorMessage(error), "error");
      }
    },
    [spaceId, notify],
  );

  useEffect(() => {
    void refreshMastery();
  }, [refreshMastery]);

  useEffect(() => {
    void refreshErrors(errorFilter);
  }, [refreshErrors, errorFilter]);

  const [explainResult, setExplainResult] = useState<ExplainResponse | null>(null);
  const [explainBusy, setExplainBusy] = useState(false);

  const [tutor, setTutor] = useState<TutorState>(emptyTutor);

  const [verifySteps, setVerifySteps] = useState<VerifyStepDraft[]>([
    { expression: "", claimed: "" },
  ]);
  const [verifyResult, setVerifyResult] = useState<VerifyResponse | null>(null);
  const [verifyError, setVerifyError] = useState<string | null>(null);
  const [verifyBusy, setVerifyBusy] = useState(false);

  const [retryingId, setRetryingId] = useState<string | null>(null);

  const [examCount, setExamCount] = useState(5);
  const [exam, setExam] = useState<MockExamGenerateResponse | null>(null);
  const [examAnswers, setExamAnswers] = useState<Record<string, string>>({});
  const [examResult, setExamResult] = useState<MockExamSubmitResponse | null>(null);
  const [examWarnings, setExamWarnings] = useState<string[]>([]);
  const [examBusy, setExamBusy] = useState(false);

  const handleTopicChange = (value: string) => {
    if (tutor.busy) return;
    setTopicId(value);
    setExplainResult(null);
    setVerifyResult(null);
    setVerifyError(null);
    const openSessionId = tutor.sessionId && !tutor.finished ? tutor.sessionId : null;
    setTutor(emptyTutor());
    if (!openSessionId) return;
    void (async () => {
      try {
        await api.finishTutoring(spaceId, openSessionId);
        await Promise.all([refreshMastery(), refreshErrors(errorFilter)]);
      } catch (error) {
        notify(getErrorMessage(error), "error");
      }
    })();
  };

  const handleExplain = async () => {
    if (!activeTopicId || explainBusy) return;
    setExplainBusy(true);
    try {
      setExplainResult(await api.explainTopic(spaceId, { topic_id: activeTopicId }));
    } catch (error) {
      notify(getErrorMessage(error), "error");
    } finally {
      setExplainBusy(false);
    }
  };

  const handleStartTutoring = async () => {
    if (!activeTopicId || tutor.busy) return;
    setTutor({ ...emptyTutor(), busy: true });
    try {
      const turn: TutoringTurnResponse = await api.startTutoring(spaceId, {
        topic_id: activeTopicId,
      });
      setTutor({
        sessionId: turn.session_id,
        busy: false,
        finished: false,
        solved: turn.solved,
        messages: [{ id: ++messageSeq.current, role: "coach", text: turn.message }],
        reply: "",
      });
    } catch (error) {
      setTutor(emptyTutor());
      notify(getErrorMessage(error), "error");
    }
  };

  const handleReplyTutoring = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const sessionId = tutor.sessionId;
    const text = tutor.reply.trim();
    if (!sessionId || !text || tutor.busy || tutor.finished) return;
    setTutor((current) => ({
      ...current,
      busy: true,
      reply: "",
      messages: [
        ...current.messages,
        { id: ++messageSeq.current, role: "student", text },
      ],
    }));
    try {
      const turn = await api.replyTutoring(spaceId, sessionId, { message: text });
      setTutor((current) =>
        current.sessionId !== sessionId
          ? current
          : {
              ...current,
              busy: false,
              solved: turn.solved,
              messages: [
                ...current.messages,
                { id: ++messageSeq.current, role: "coach", text: turn.message },
              ],
            },
      );
    } catch (error) {
      setTutor((current) => ({ ...current, busy: false }));
      notify(getErrorMessage(error), "error");
    }
  };

  const handleFinishTutoring = async () => {
    const sessionId = tutor.sessionId;
    if (!sessionId || tutor.busy || tutor.finished) return;
    setTutor((current) => ({ ...current, busy: true }));
    try {
      const result = await api.finishTutoring(spaceId, sessionId);
      const summary = result.mastery
        ? `本次讲题已结束，该考点掌握度更新为 ${result.mastery.mastery_score}。`
        : "本次讲题已结束。";
      setTutor((current) => ({
        ...current,
        busy: false,
        finished: true,
        solved: false,
        messages: [
          ...current.messages,
          { id: ++messageSeq.current, role: "coach", text: summary },
        ],
      }));
      await Promise.all([refreshMastery(), refreshErrors(errorFilter)]);
      notify("本次讲题已记录");
    } catch (error) {
      setTutor((current) => ({ ...current, busy: false }));
      notify(getErrorMessage(error), "error");
    }
  };

  const updateStep = (index: number, key: keyof VerifyStepDraft, value: string) => {
    setVerifySteps((current) =>
      current.map((step, cursor) => (cursor === index ? { ...step, [key]: value } : step)),
    );
  };

  const addStep = () => {
    setVerifySteps((current) =>
      current.length >= 10 ? current : [...current, { expression: "", claimed: "" }],
    );
  };

  const removeStep = (index: number) => {
    setVerifySteps((current) =>
      current.length <= 1 ? current : current.filter((_, cursor) => cursor !== index),
    );
  };

  const handleVerify = async () => {
    if (verifyBusy) return;
    const steps = verifySteps
      .filter((step) => step.expression.trim() && step.claimed.trim())
      .map((step) => ({
        expression: step.expression.trim(),
        claimed_result: step.claimed.trim(),
      }));
    if (steps.length === 0) {
      setVerifyError("请至少填写一步表达式与结果。");
      return;
    }
    setVerifyBusy(true);
    setVerifyError(null);
    setVerifyResult(null);
    try {
      const result = await api.verifySteps(spaceId, {
        steps,
        topic_id: activeTopicId || null,
      });
      setVerifyResult(result);
      if (activeTopicId) {
        await Promise.all([refreshMastery(), refreshErrors(errorFilter)]);
      }
    } catch (error) {
      const message = getErrorMessage(error);
      setVerifyError(message);
      notify(message, "error");
    } finally {
      setVerifyBusy(false);
    }
  };

  const handleRetry = async (record: ErrorRecord, isCorrect: boolean) => {
    if (retryingId) return;
    setRetryingId(record.id);
    try {
      const result = await api.retryError(spaceId, record.id, { is_correct: isCorrect });
      notify(
        isCorrect
          ? "已标记为攻克，错题状态转为已解决"
          : `仍计入错题，累计出现 ${result.error.occurrence_count} 次`,
      );
      await Promise.all([refreshErrors(errorFilter), refreshMastery()]);
    } catch (error) {
      notify(getErrorMessage(error), "error");
    } finally {
      setRetryingId(null);
    }
  };

  const handleGenerateExam = async () => {
    if (examBusy) return;
    setExamBusy(true);
    setExamWarnings([]);
    setExamResult(null);
    setExamAnswers({});
    try {
      const result = await api.generateMockExam(spaceId, { question_count: examCount });
      setExam(result);
      setExamWarnings(result.warnings);
      if (!result.session_id) {
        notify(result.warnings[0] ?? "当前无法生成模拟卷", "info");
      } else {
        notify(`已生成 ${result.question_count} 道模拟题`);
      }
    } catch (error) {
      notify(getErrorMessage(error), "error");
    } finally {
      setExamBusy(false);
    }
  };

  const handleSubmitExam = async () => {
    const sessionId = exam?.session_id;
    if (!exam || !sessionId || examBusy) return;
    setExamBusy(true);
    try {
      const result = await api.submitMockExam(spaceId, sessionId, {
        answers: exam.questions.map((question) => ({
          item_id: question.item_id,
          user_answer: examAnswers[question.item_id] ?? "",
        })),
      });
      setExamResult(result);
      await Promise.all([refreshMastery(), refreshErrors(errorFilter)]);
      notify(`模拟卷已批改：得分 ${result.total_score} 分`);
    } catch (error) {
      notify(getErrorMessage(error), "error");
    } finally {
      setExamBusy(false);
    }
  };

  if (topicsLoading) {
    return (
      <section className="panel-section" aria-busy="true">
        <div className="document-skeletons" aria-label="正在加载练习数据">
          {[0, 1, 2].map((item) => (
            <div className="document-skeleton" key={item} />
          ))}
        </div>
      </section>
    );
  }

  if (topicsError) {
    return (
      <section className="panel-section">
        <div className="content-state content-state--error" role="alert">
          <AlertCircle size={28} aria-hidden="true" />
          <h3>练习面板暂时无法加载</h3>
          <p>{topicsError}</p>
          <button type="button" className="button button--secondary" onClick={reloadTopics}>
            <RefreshCw size={16} aria-hidden="true" />
            重新加载
          </button>
        </div>
      </section>
    );
  }

  const noTopicsHint = <p className="field-hint">还没有考点，先去「考点」面板分析一次。</p>;

  return (
    <section
      className="panel-section practice-panel"
      aria-labelledby="practice-title"
      aria-busy={masteryLoading}
    >
      <div className="section-heading">
        <div>
          <span className="eyebrow">PRACTICE LOOP</span>
          <h2 id="practice-title">练习与掌握度</h2>
          <p>练习判错自动进错题本；错题与讲题结果共同更新考点掌握度，数据只属于当前空间。</p>
        </div>
      </div>

      <div className="practice-topic-bar form-field form-field--inline">
        <label htmlFor="practice-topic">当前考点</label>
        <select
          id="practice-topic"
          value={activeTopicId}
          onChange={(event) => handleTopicChange(event.target.value)}
          disabled={topics.length === 0 || tutor.busy}
        >
          {topics.length === 0 ? (
            <option value="">暂无考点</option>
          ) : (
            topics.map((topic) => (
              <option key={topic.id} value={topic.id}>
                {topic.title}
              </option>
            ))
          )}
        </select>
        <span className="field-hint">讲透、讲题与验算默认使用这个考点。</span>
      </div>

      <div className="practice-stack">
        <section className="practice-block" aria-labelledby="mastery-title">
          <div className="practice-block__head">
            <h3 id="mastery-title">掌握度概览</h3>
            <button
              type="button"
              className="button button--secondary"
              onClick={() => void refreshMastery()}
              aria-label="刷新掌握度"
            >
              <RefreshCw size={15} aria-hidden="true" />
              刷新
            </button>
          </div>
          {mastery.length === 0 ? (
            <p className="field-hint">完成练习或讲题后，这里会出现各考点掌握度。</p>
          ) : (
            <ul className="mastery-list">
              {mastery.map((item) => (
                <li className="mastery-row" key={item.topic_id}>
                  <div className="mastery-row__head">
                    <strong>{item.topic_title}</strong>
                    <span className="mastery-score">{item.mastery_score}</span>
                  </div>
                  <div className="topic-bar" aria-hidden="true">
                    <span
                      style={{
                        width: `${Math.min(100, Math.max(4, item.mastery_score))}%`,
                      }}
                    />
                  </div>
                  <span className="field-hint">
                    已判 {item.practice_count} 条 · 答对 {item.correct_count} 条
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="practice-block" aria-labelledby="explain-title">
          <h3 id="explain-title">用大白话讲透</h3>
          <p className="field-hint">
            一次只讲一个考点，结论落到资料页码出处；资料不足或没有出处时会直接说明。
          </p>
          {topics.length === 0 ? (
            noTopicsHint
          ) : (
            <div className="practice-controls">
              <button
                type="button"
                className="button button--primary"
                onClick={() => void handleExplain()}
                disabled={!activeTopicId || explainBusy}
              >
                {explainBusy ? (
                  <LoaderCircle className="spin" size={17} aria-hidden="true" />
                ) : (
                  <Sparkles size={17} aria-hidden="true" />
                )}
                {explainBusy ? "正在整理…" : "讲透这个考点"}
              </button>
            </div>
          )}
          {explainResult && (
            <article className="practice-result" aria-label="考点讲解结果">
              <header className="practice-result__head">
                <h4>{explainResult.title}</h4>
                {explainResult.page_refs.length > 0 && (
                  <span className="status-chip status-chip--neutral">
                    出处：第 {explainResult.page_refs.join("、")} 页
                  </span>
                )}
              </header>
              {explainResult.warnings.length > 0 && (
                <ul className="warning-list" role="status">
                  {explainResult.warnings.map((warning) => (
                    <li key={warning}>
                      <AlertCircle size={15} aria-hidden="true" />
                      {warning}
                    </li>
                  ))}
                </ul>
              )}
              {explainResult.sections.length === 0 ? (
                <p className="field-hint">暂无可展示的讲解分段。</p>
              ) : (
                explainResult.sections.map((section, index) => (
                  <section className="explain-section" key={`${section.heading}-${index}`}>
                    <h4>{section.heading}</h4>
                    <p>{section.content}</p>
                    {section.citations.length > 0 && (
                      <ul className="citation-list">
                        {section.citations.map((citation, citationIndex) => (
                          <li key={`${citation.page}-${citationIndex}`}>
                            第 {citation.page} 页：{citation.excerpt}
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                ))
              )}
            </article>
          )}
        </section>

        <section className="practice-block" aria-labelledby="tutoring-title">
          <h3 id="tutoring-title">1v1 讲题私教</h3>
          <p className="field-hint">
            先要你的思路，卡住时给提示；连续两次卡住才给完整解答，不代写作业。
          </p>
          {topics.length === 0 ? (
            noTopicsHint
          ) : (
            <div className="practice-controls">
              <button
                type="button"
                className="button button--primary"
                onClick={() => void handleStartTutoring()}
                disabled={!activeTopicId || tutor.busy}
              >
                {tutor.busy && !tutor.sessionId ? (
                  <LoaderCircle className="spin" size={17} aria-hidden="true" />
                ) : (
                  <MessageCircle size={17} aria-hidden="true" />
                )}
                {tutor.sessionId ? "重新开始讲题" : "开始讲题"}
              </button>
              {tutor.sessionId && !tutor.finished && (
                <button
                  type="button"
                  className="button button--secondary"
                  onClick={() => void handleFinishTutoring()}
                  disabled={tutor.busy}
                >
                  <CheckCircle2 size={17} aria-hidden="true" />
                  结束讲题
                </button>
              )}
            </div>
          )}
          {tutor.messages.length > 0 && (
            <div className="tutor-chat" role="log" aria-label="讲题对话记录">
              {tutor.messages.map((message) => (
                <p
                  key={message.id}
                  className={`tutor-message tutor-message--${message.role}`}
                >
                  <span className="tutor-message__role">
                    {message.role === "coach" ? "私教" : "我"}
                  </span>
                  {message.text}
                </p>
              ))}
              {tutor.solved && !tutor.finished && (
                <p className="inline-hint">思路已答对，可以结束本次讲题并进入下一个考点。</p>
              )}
              {tutor.finished && <p className="inline-hint">本次讲题已结束。</p>}
            </div>
          )}
          {tutor.sessionId && !tutor.finished && (
            <form className="tutor-reply" onSubmit={handleReplyTutoring}>
              <div className="form-field">
                <label htmlFor="tutor-reply">我的思路</label>
                <textarea
                  id="tutor-reply"
                  rows={2}
                  maxLength={500}
                  value={tutor.reply}
                  onChange={(event) =>
                    setTutor((current) => ({ ...current, reply: event.target.value }))
                  }
                  placeholder="想到多少说多少；不知道也可以直接说。"
                  disabled={tutor.busy}
                />
              </div>
              <button
                type="submit"
                className="button button--primary"
                disabled={tutor.busy || !tutor.reply.trim()}
              >
                {tutor.busy ? (
                  <LoaderCircle className="spin" size={17} aria-hidden="true" />
                ) : (
                  <Send size={17} aria-hidden="true" />
                )}
                发送
              </button>
            </form>
          )}
        </section>

        <section className="practice-block" aria-labelledby="verify-title">
          <h3 id="verify-title">高数验算</h3>
          <p className="field-hint">
            只对可解析的数值计算式做独立验算；方程、证明题会明确拒绝，不做完整解题。
          </p>
          <div className="verify-steps">
            {verifySteps.map((step, index) => (
              <div className="verify-step-row" key={index}>
                <div className="form-field">
                  <label htmlFor={`verify-expr-${index}`}>第 {index + 1} 步表达式</label>
                  <input
                    id={`verify-expr-${index}`}
                    value={step.expression}
                    onChange={(event) => updateStep(index, "expression", event.target.value)}
                    placeholder="例如：1+2*3"
                    disabled={verifyBusy}
                  />
                </div>
                <div className="form-field">
                  <label htmlFor={`verify-claimed-${index}`}>第 {index + 1} 步结果</label>
                  <input
                    id={`verify-claimed-${index}`}
                    value={step.claimed}
                    onChange={(event) => updateStep(index, "claimed", event.target.value)}
                    placeholder="例如：7"
                    disabled={verifyBusy}
                  />
                </div>
                {verifySteps.length > 1 && (
                  <button
                    type="button"
                    className="button button--secondary"
                    onClick={() => removeStep(index)}
                    disabled={verifyBusy}
                    aria-label={`删除第 ${index + 1} 步`}
                  >
                    <XCircle size={16} aria-hidden="true" />
                    删除
                  </button>
                )}
              </div>
            ))}
          </div>
          <div className="practice-controls">
            <button
              type="button"
              className="button button--secondary"
              onClick={addStep}
              disabled={verifyBusy || verifySteps.length >= 10}
            >
              添加一步
            </button>
            <button
              type="button"
              className="button button--primary"
              onClick={() => void handleVerify()}
              disabled={verifyBusy}
            >
              {verifyBusy ? (
                <LoaderCircle className="spin" size={17} aria-hidden="true" />
              ) : (
                <Calculator size={17} aria-hidden="true" />
              )}
              {verifyBusy ? "正在验算…" : "开始验算"}
            </button>
          </div>
          {verifyError && (
            <p className="form-message form-message--error" role="alert">
              {verifyError}
            </p>
          )}
          {verifyResult && (
            <article className="practice-result" aria-label="验算结果">
              <p
                className={`practice-banner ${
                  verifyResult.is_correct
                    ? "practice-banner--ok"
                    : "practice-banner--error"
                }`}
                role="status"
              >
                {verifyResult.message}
              </p>
              <ol className="verify-result-list">
                {verifyResult.steps.map((step) => (
                  <li
                    key={step.index}
                    className={step.is_correct ? "" : "verify-result-item--wrong"}
                  >
                    <span>
                      第 {step.index} 步：{step.expression} = {step.claimed_result}
                    </span>
                    <span
                      className={`status-chip ${
                        step.is_correct ? "status-chip--ok" : "status-chip--danger"
                      }`}
                    >
                      {step.is_correct ? "正确" : `应为 ${step.computed_result}`}
                    </span>
                  </li>
                ))}
              </ol>
            </article>
          )}
        </section>

        <section className="practice-block" aria-labelledby="errors-title">
          <div className="practice-block__head">
            <h3 id="errors-title">错题本</h3>
            <div className="form-field form-field--inline">
              <label htmlFor="error-filter">错题状态</label>
              <select
                id="error-filter"
                value={errorFilter}
                onChange={(event) => setErrorFilter(event.target.value as ErrorFilter)}
              >
                <option value="open">待攻克</option>
                <option value="resolved">已解决</option>
                <option value="all">全部</option>
              </select>
            </div>
          </div>
          {errorRecords.length === 0 ? (
            <p className="field-hint">
              {errorFilter === "open" ? "还没有待攻克的错题。" : "没有符合条件的错题。"}
            </p>
          ) : (
            <ul className="error-list">
              {errorRecords.map((record) => (
                <li key={record.id} className="error-row">
                  <div className="error-row__head">
                    <strong>{record.topic_title ?? "未关联考点"}</strong>
                    <span
                      className={`status-chip ${
                        record.status === "resolved"
                          ? "status-chip--ok"
                          : "status-chip--danger"
                      }`}
                    >
                      {record.status === "resolved" ? "已解决" : "待攻克"}
                    </span>
                  </div>
                  <div className="error-row__meta">
                    <span>{ERROR_TYPE_LABELS[record.error_type]}</span>
                    <span>出现 {record.occurrence_count} 次</span>
                  </div>
                  {record.prompt && <p className="error-row__prompt">{record.prompt}</p>}
                  {record.status === "open" && (
                    <div className="practice-controls">
                      <button
                        type="button"
                        className="button button--secondary"
                        onClick={() => void handleRetry(record, true)}
                        disabled={retryingId === record.id}
                      >
                        重练答对了
                      </button>
                      <button
                        type="button"
                        className="button button--secondary"
                        onClick={() => void handleRetry(record, false)}
                        disabled={retryingId === record.id}
                      >
                        还是答错
                      </button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="practice-block" aria-labelledby="exam-title">
          <h3 id="exam-title">自制本校模拟卷</h3>
          <p className="field-hint">
            题目只从本空间已入库资料出，每题带考点与页码；提交后自动批改，判错自动进错题本。
          </p>
          <div className="exam-toolbar">
            <div className="form-field form-field--inline">
              <label htmlFor="exam-count">题目数量</label>
              <input
                id="exam-count"
                type="number"
                min={1}
                max={30}
                value={examCount}
                onChange={(event) =>
                  setExamCount(Math.min(30, Math.max(1, Number(event.target.value) || 1)))
                }
                disabled={examBusy}
              />
            </div>
            <button
              type="button"
              className="button button--primary"
              onClick={() => void handleGenerateExam()}
              disabled={examBusy}
            >
              {examBusy ? (
                <LoaderCircle className="spin" size={17} aria-hidden="true" />
              ) : (
                <ClipboardList size={17} aria-hidden="true" />
              )}
              {examBusy ? "正在出题…" : "生成模拟卷"}
            </button>
          </div>
          {examWarnings.length > 0 && (
            <ul className="warning-list" role="status">
              {examWarnings.map((warning) => (
                <li key={warning}>
                  <AlertCircle size={15} aria-hidden="true" />
                  {warning}
                </li>
              ))}
            </ul>
          )}
          {exam && exam.questions.length > 0 && (
            <div className="exam-paper">
              <ol className="exam-questions">
                {exam.questions.map((question, index) => {
                  const result = examResult?.results.find(
                    (item) => item.item_id === question.item_id,
                  );
                  return (
                    <li key={question.item_id} className="exam-question">
                      <div className="exam-question__head">
                        <strong>
                          第 {index + 1} 题 · {question.topic_title}
                        </strong>
                        <span className="status-chip status-chip--neutral">
                          出处：第 {question.page_refs.join("、")} 页
                        </span>
                      </div>
                      <p className="exam-question__prompt">{question.prompt}</p>
                      <p className="field-hint">原文摘录：{question.source_excerpt}</p>
                      <div className="form-field">
                        <label htmlFor={`exam-answer-${question.item_id}`}>
                          第 {index + 1} 题作答
                        </label>
                        <input
                          id={`exam-answer-${question.item_id}`}
                          value={examAnswers[question.item_id] ?? ""}
                          onChange={(event) =>
                            setExamAnswers((current) => ({
                              ...current,
                              [question.item_id]: event.target.value,
                            }))
                          }
                          placeholder="填写空缺内容"
                          disabled={examBusy || Boolean(examResult)}
                        />
                      </div>
                      {result && (
                        <div className="exam-question__result">
                          <span
                            className={`status-chip ${
                              result.is_correct
                                ? "status-chip--ok"
                                : "status-chip--danger"
                            }`}
                          >
                            {result.is_correct ? "正确" : "错误"}
                          </span>
                          {!result.is_correct && (
                            <span className="field-hint">
                              参考答案：{result.expected_answer ?? "（无）"}
                            </span>
                          )}
                        </div>
                      )}
                    </li>
                  );
                })}
              </ol>
              {examResult ? (
                <p
                  className={`practice-banner ${
                    examResult.correct_count === examResult.total_count
                      ? "practice-banner--ok"
                      : "practice-banner--error"
                  }`}
                  role="status"
                >
                  得分 {examResult.total_score} 分 · 答对 {examResult.correct_count}/
                  {examResult.total_count} 题
                </p>
              ) : (
                <div className="practice-controls">
                  <button
                    type="button"
                    className="button button--primary"
                    onClick={() => void handleSubmitExam()}
                    disabled={examBusy || !exam.session_id}
                  >
                    {examBusy ? (
                      <LoaderCircle className="spin" size={17} aria-hidden="true" />
                    ) : (
                      <CheckCircle2 size={17} aria-hidden="true" />
                    )}
                    提交模拟卷
                  </button>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </section>
  );
}
