// 组件测试的固定数据：字段全部对齐 contract.generated.ts，改契约时这里会先报类型错。
import type {
  Document,
  ErrorRecord,
  Flashcard,
  IngestionReport,
  Space,
  SpaceProfile,
  StudyTask,
  Topic,
  TopicMastery,
} from "../types";

const TIMESTAMP = "2027-01-01T08:00:00Z";

export function makeSpace(overrides: Partial<Space> = {}): Space {
  return {
    id: "space-1",
    name: "高等数学 A",
    document_count: 1,
    created_at: TIMESTAMP,
    updated_at: TIMESTAMP,
    agent: {
      id: "agent-1",
      display_name: "高数学习搭子",
      space_id: "space-1",
      config: {},
      created_at: TIMESTAMP,
      updated_at: TIMESTAMP,
    },
    ...overrides,
  };
}

export function makeDocument(overrides: Partial<Document> = {}): Document {
  return {
    id: "doc-1",
    space_id: "space-1",
    name: "定积分的概念",
    original_filename: "5.1 定积分的概念.pdf",
    mime_type: "application/pdf",
    status: "ready",
    size_bytes: 2 * 1024 * 1024,
    page_count: 20,
    chunk_count: 3,
    vector_count: 3,
    risk_page_count: 0,
    error_message: null,
    ingested_at: TIMESTAMP,
    created_at: TIMESTAMP,
    updated_at: TIMESTAMP,
    ...overrides,
  };
}

export function makeTopic(overrides: Partial<Topic> = {}): Topic {
  return {
    id: "topic-1",
    space_id: "space-1",
    title: "定积分的定义",
    chapter: "第五章 定积分",
    weight: 82,
    page_refs: [3, 4, 5, 6, 7],
    evidence: "设函数 f(x) 在区间 [a, b] 上有界，在区间内插入若干分点。",
    source: "local",
    document_ids: ["doc-1"],
    created_at: TIMESTAMP,
    updated_at: TIMESTAMP,
    ...overrides,
  };
}

export function makeTask(overrides: Partial<StudyTask> = {}): StudyTask {
  return {
    id: "task-1",
    space_id: "space-1",
    topic_id: "topic-1",
    title: "复习：定积分的定义",
    scheduled_on: "2027-01-02",
    duration_minutes: 25,
    status: "pending",
    created_at: TIMESTAMP,
    updated_at: TIMESTAMP,
    ...overrides,
  };
}

export function makeProfile(overrides: Partial<SpaceProfile> = {}): SpaceProfile {
  return {
    space_id: "space-1",
    exam_date: "2027-01-20",
    daily_minutes: 90,
    self_level: "weak",
    weak_topic_ids: ["topic-1"],
    notes: "极限与连续比较薄。",
    updated_at: TIMESTAMP,
    ...overrides,
  };
}

export function makeMastery(overrides: Partial<TopicMastery> = {}): TopicMastery {
  return {
    space_id: "space-1",
    topic_id: "topic-1",
    topic_title: "定积分的定义",
    mastery_score: 75,
    practice_count: 4,
    correct_count: 3,
    last_practiced_at: TIMESTAMP,
    updated_at: TIMESTAMP,
    ...overrides,
  };
}

export function makeErrorRecord(overrides: Partial<ErrorRecord> = {}): ErrorRecord {
  return {
    id: "error-1",
    space_id: "space-1",
    topic_id: "topic-1",
    topic_title: "定积分的定义",
    practice_item_id: "item-1",
    error_type: "calculation",
    status: "open",
    prompt: "计算定积分 ∫₀¹ x² dx",
    occurrence_count: 2,
    first_seen_at: TIMESTAMP,
    last_seen_at: TIMESTAMP,
    resolved_at: null,
    ...overrides,
  };
}

export function makeFlashcard(overrides: Partial<Flashcard> = {}): Flashcard {
  return {
    id: "card-1",
    space_id: "space-1",
    topic_id: "topic-1",
    topic_title: "定积分的定义",
    front: "定积分的几何意义是什么？",
    back: "曲边梯形的面积（带符号）。",
    due_on: "2027-01-01",
    interval_days: 1,
    lapses: 0,
    last_reviewed_at: null,
    created_at: TIMESTAMP,
    ...overrides,
  };
}

export function makeIngestionReport(
  overrides: Partial<IngestionReport> = {},
): IngestionReport {
  return {
    document_id: "doc-1",
    status: "ready",
    parser_name: "pymupdf-native-blocks",
    parser_version: "1",
    generated_at: TIMESTAMP,
    page_count: 20,
    status_counts: { ready_text: 20 },
    risk_pages: [],
    risk_page_details: [],
    chunk_count: 3,
    vector_count: 3,
    warnings: [],
    ...overrides,
  };
}
