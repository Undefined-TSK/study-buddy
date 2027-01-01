import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import {
  AlertCircle,
  CalendarDays,
  Check,
  Circle,
  LoaderCircle,
  RefreshCw,
  Wand2,
} from "lucide-react";
import { api, getErrorMessage } from "../api";
import type { StudyTask } from "../types";
import { useToast } from "./Toast";

interface PlanPanelProps {
  spaceId: string;
  topicCount: number;
}

const dayFormatter = new Intl.DateTimeFormat("zh-CN", {
  month: "long",
  day: "numeric",
  weekday: "short",
});

function todayISO() {
  const now = new Date();
  const offset = now.getTimezoneOffset();
  return new Date(now.getTime() - offset * 60_000).toISOString().slice(0, 10);
}

function formatDay(value: string) {
  const date = new Date(`${value}T00:00:00`);
  return Number.isNaN(date.getTime()) ? value : dayFormatter.format(date);
}

export function PlanPanel({ spaceId, topicCount }: PlanPanelProps) {
  const { notify } = useToast();
  const [tasks, setTasks] = useState<StudyTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [days, setDays] = useState(7);
  const [startDate, setStartDate] = useState(todayISO);
  const [generating, setGenerating] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [reloadKey, setReloadKey] = useState(0);

  const loadTasks = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const page = await api.getTasks(spaceId);
      setTasks(page.items);
    } catch (loadError) {
      const message = getErrorMessage(loadError);
      setError(message);
      notify(message, "error");
    } finally {
      setLoading(false);
    }
  }, [spaceId, notify]);

  useEffect(() => {
    void loadTasks();
  }, [loadTasks, reloadKey]);

  const grouped = useMemo(() => {
    const buckets = new Map<string, StudyTask[]>();
    for (const task of tasks) {
      const bucket = buckets.get(task.scheduled_on) ?? [];
      bucket.push(task);
      buckets.set(task.scheduled_on, bucket);
    }
    return [...buckets.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [tasks]);

  const doneCount = tasks.filter((task) => task.status === "done").length;

  const handleGenerate = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (generating) return;
    setGenerating(true);
    setWarnings([]);
    try {
      const result = await api.generatePlan(spaceId, { days, start_date: startDate });
      setWarnings(result.warnings);
      await loadTasks();
      notify(
        result.created > 0
          ? `已生成 ${result.created} 条复习任务（${result.start_date} 至 ${result.end_date}）`
          : "计划已是最新，没有新增任务",
      );
    } catch (generateError) {
      const message = getErrorMessage(generateError);
      setWarnings([message]);
      notify(message, "error");
    } finally {
      setGenerating(false);
    }
  };

  const toggleTask = async (task: StudyTask) => {
    const next = task.status === "done" ? "pending" : "done";
    try {
      const updated = await api.updateTask(spaceId, task.id, next);
      setTasks((current) => current.map((item) => (item.id === updated.id ? updated : item)));
    } catch (toggleError) {
      notify(getErrorMessage(toggleError), "error");
    }
  };

  return (
    <section className="panel-section" aria-labelledby="plan-title" aria-busy={loading || generating}>
      <div className="section-heading">
        <div>
          <span className="eyebrow">DAILY PLAN</span>
          <h2 id="plan-title">
            每日复习清单
            {tasks.length > 0 && (
              <span className="title-count">
                {doneCount}/{tasks.length}
              </span>
            )}
          </h2>
          <p>按考点权重与每日可用时间排期；同一考点会按间隔重复出现。</p>
        </div>
      </div>

      <form className="plan-form" onSubmit={handleGenerate}>
        <div className="form-field form-field--inline">
          <label htmlFor="plan-days">计划天数</label>
          <input
            id="plan-days"
            type="number"
            min={1}
            max={60}
            value={days}
            onChange={(event) => setDays(Number(event.target.value) || 1)}
            disabled={generating}
          />
        </div>
        <div className="form-field form-field--inline">
          <label htmlFor="plan-start">开始日期</label>
          <input
            id="plan-start"
            type="date"
            value={startDate}
            onChange={(event) => setStartDate(event.target.value)}
            disabled={generating}
          />
        </div>
        <button
          type="submit"
          className="button button--primary"
          disabled={generating || topicCount === 0}
          title={topicCount === 0 ? "先分析考点" : "生成或补齐复习任务"}
        >
          {generating ? (
            <LoaderCircle className="spin" size={17} aria-hidden="true" />
          ) : (
            <Wand2 size={17} aria-hidden="true" />
          )}
          {generating ? "正在生成…" : "生成计划"}
        </button>
      </form>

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
        <div className="document-skeletons" aria-label="正在加载复习任务">
          {[0, 1, 2].map((item) => (
            <div className="document-skeleton" key={item} />
          ))}
        </div>
      ) : error ? (
        <div className="content-state content-state--error" role="alert">
          <AlertCircle size={28} aria-hidden="true" />
          <h3>复习清单暂时无法加载</h3>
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
      ) : grouped.length === 0 ? (
        <div className="content-state content-state--empty">
          <div className="empty-file-icon" aria-hidden="true">
            <CalendarDays size={28} />
          </div>
          <h3>还没有复习清单</h3>
          <p>
            {topicCount === 0
              ? "先在「考点」里分析出考点，再生成每日计划。"
              : "设置天数与开始日期，点击「生成计划」。"}
          </p>
        </div>
      ) : (
        <div className="plan-days">
          {grouped.map(([day, dayTasks]) => (
            <section className="plan-day" key={day} aria-label={`${formatDay(day)}的复习任务`}>
              <h3 className="plan-day__title">
                {formatDay(day)}
                <span>{dayTasks.length} 项</span>
              </h3>
              <ul className="task-list">
                {dayTasks.map((task) => (
                  <li key={task.id}>
                    <button
                      type="button"
                      className={`task-row${task.status === "done" ? " task-row--done" : ""}`}
                      aria-pressed={task.status === "done"}
                      onClick={() => void toggleTask(task)}
                    >
                      <span className="task-icon" aria-hidden="true">
                        {task.status === "done" ? <Check size={16} /> : <Circle size={16} />}
                      </span>
                      <span className="task-title">{task.title}</span>
                      <span className="task-duration">{task.duration_minutes} 分钟</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </section>
  );
}
