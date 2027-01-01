import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, LoaderCircle, RefreshCw, Save, UserRound } from "lucide-react";
import { api, getErrorMessage } from "../api";
import type { SelfLevel, SpaceProfile, Topic } from "../types";
import { useToast } from "./Toast";

interface ProfilePanelProps {
  spaceId: string;
}

const LEVELS: { value: SelfLevel; label: string; hint: string }[] = [
  { value: "unknown", label: "暂不判断", hint: "只按资料内容安排" },
  { value: "weak", label: "基础薄弱", hint: "多排基础概念" },
  { value: "medium", label: "一般", hint: "概念与练习均衡" },
  { value: "strong", label: "较稳", hint: "优先难题与综合" },
];

export function ProfilePanel({ spaceId }: ProfilePanelProps) {
  const { notify } = useToast();
  const [profile, setProfile] = useState<SpaceProfile | null>(null);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  const [examDate, setExamDate] = useState("");
  const [dailyMinutes, setDailyMinutes] = useState(60);
  const [level, setLevel] = useState<SelfLevel>("unknown");
  const [weakIds, setWeakIds] = useState<string[]>([]);
  const [notes, setNotes] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [profileResult, topicResult] = await Promise.all([
        api.getProfile(spaceId),
        api.getTopics(spaceId),
      ]);
      setProfile(profileResult);
      setTopics(topicResult.items);
      setExamDate(profileResult.exam_date ?? "");
      setDailyMinutes(profileResult.daily_minutes);
      setLevel(profileResult.self_level);
      setWeakIds(profileResult.weak_topic_ids);
      setNotes(profileResult.notes ?? "");
    } catch (loadError) {
      const message = getErrorMessage(loadError);
      setError(message);
      notify(message, "error");
    } finally {
      setLoading(false);
    }
  }, [spaceId, notify]);

  useEffect(() => {
    void load();
  }, [load, reloadKey]);

  const toggleWeak = (topicId: string) => {
    setWeakIds((current) =>
      current.includes(topicId)
        ? current.filter((id) => id !== topicId)
        : [...current, topicId],
    );
  };

  const handleSave = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (saving) return;
    setSaving(true);
    try {
      const updated = await api.updateProfile(spaceId, {
        exam_date: examDate || null,
        daily_minutes: dailyMinutes,
        self_level: level,
        weak_topic_ids: weakIds,
        notes: notes.trim() || null,
      });
      setProfile(updated);
      notify("空间画像已保存");
    } catch (saveError) {
      notify(getErrorMessage(saveError), "error");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <section className="panel-section" aria-busy="true">
        <div className="document-skeletons" aria-label="正在加载空间画像">
          {[0, 1].map((item) => (
            <div className="document-skeleton" key={item} />
          ))}
        </div>
      </section>
    );
  }

  if (error || !profile) {
    return (
      <section className="panel-section">
        <div className="content-state content-state--error" role="alert">
          <AlertCircle size={28} aria-hidden="true" />
          <h3>空间画像暂时无法加载</h3>
          <p>{error ?? "未知错误"}</p>
          <button
            type="button"
            className="button button--secondary"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            <RefreshCw size={16} aria-hidden="true" />
            重新加载
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="panel-section" aria-labelledby="profile-title">
      <div className="section-heading">
        <div>
          <span className="eyebrow">SPACE PROFILE</span>
          <h2 id="profile-title">空间画像</h2>
          <p>这些信息只属于当前空间，用于排复习优先级，不会跨空间读取。</p>
        </div>
        <span className="profile-badge">
          <UserRound size={16} aria-hidden="true" />
          仅本空间可见
        </span>
      </div>

      <form className="profile-form" onSubmit={handleSave}>
        <div className="profile-grid">
          <div className="form-field">
            <label htmlFor="profile-exam">考试日期</label>
            <input
              id="profile-exam"
              type="date"
              value={examDate}
              onChange={(event) => setExamDate(event.target.value)}
              disabled={saving}
            />
            <span className="field-hint">填写后生成计划会按剩余天数压缩。</span>
          </div>
          <div className="form-field">
            <label htmlFor="profile-minutes">每日可用分钟</label>
            <input
              id="profile-minutes"
              type="number"
              min={15}
              max={720}
              step={15}
              value={dailyMinutes}
              onChange={(event) => setDailyMinutes(Number(event.target.value) || 60)}
              disabled={saving}
            />
            <span className="field-hint">决定每天排几项、每项多久。</span>
          </div>
        </div>

        <fieldset className="level-fieldset">
          <legend>当前基础自评</legend>
          <div className="level-options">
            {LEVELS.map((item) => (
              <label
                key={item.value}
                className={`level-option${level === item.value ? " level-option--active" : ""}`}
              >
                <input
                  type="radio"
                  name="self-level"
                  value={item.value}
                  checked={level === item.value}
                  onChange={() => setLevel(item.value)}
                  disabled={saving}
                />
                <strong>{item.label}</strong>
                <span>{item.hint}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="weak-fieldset">
          <legend>薄弱考点（可多选）</legend>
          {topics.length === 0 ? (
            <p className="field-hint">还没有考点，先去「考点」面板分析一次。</p>
          ) : (
            <div className="weak-options">
              {topics.map((topic) => (
                <label
                  key={topic.id}
                  className={`weak-option${weakIds.includes(topic.id) ? " weak-option--active" : ""}`}
                >
                  <input
                    type="checkbox"
                    checked={weakIds.includes(topic.id)}
                    onChange={() => toggleWeak(topic.id)}
                    disabled={saving}
                  />
                  {topic.title}
                </label>
              ))}
            </div>
          )}
        </fieldset>

        <div className="form-field">
          <label htmlFor="profile-notes">补充说明</label>
          <textarea
            id="profile-notes"
            rows={3}
            maxLength={500}
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            placeholder="例如：极限与连续比较薄，希望多排基础题。"
            disabled={saving}
          />
        </div>

        <div className="profile-actions">
          {profile.updated_at && (
            <span className="field-hint">上次保存：{new Date(profile.updated_at).toLocaleString("zh-CN")}</span>
          )}
          <button type="submit" className="button button--primary" disabled={saving}>
            {saving ? (
              <LoaderCircle className="spin" size={17} aria-hidden="true" />
            ) : (
              <Save size={17} aria-hidden="true" />
            )}
            {saving ? "正在保存…" : "保存画像"}
          </button>
        </div>
      </form>
    </section>
  );
}
