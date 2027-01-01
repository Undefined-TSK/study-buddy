// 由 scripts/generate-contract.mjs 依据 contracts/openapi.json 生成，请勿手改。
// 重新生成：npm run contract

export type AgentResponse = {
  config: Record<string, unknown>;
  created_at: string;
  display_name: string;
  id: string;
  space_id: string;
  updated_at: string;
};

export type Body_upload_document_api_spaces__space_id__documents_post = {
  file: string;
  name?: string | null;
};

export type DocumentList = {
  items: DocumentResponse[];
  limit: number;
  offset: number;
  total: number;
};

export type DocumentNameRequest = {
  name: string;
};

export type DocumentResponse = {
  chunk_count: number;
  created_at: string;
  error_message: string | null;
  id: string;
  ingested_at: string | null;
  mime_type: string;
  name: string;
  original_filename: string;
  page_count: number;
  risk_page_count: number;
  size_bytes: number;
  space_id: string;
  status: "stored" | "parsing" | "ready" | "partial_ready" | "needs_review" | "failed";
  updated_at: string;
  vector_count: number;
};

export type ErrorBody = {
  code: string;
  details?: Record<string, unknown> | null;
  message: string;
};

export type ErrorResponse = {
  error: ErrorBody;
};

export type HealthResponse = {
  env: string;
  status: "ok" | "degraded";
  vector_stores: Record<string, string>;
  version: string;
};

export type IngestionReport = {
  chunk_count: number;
  document_id: string;
  generated_at: string | null;
  page_count: number;
  parser_name: string;
  parser_version: string;
  risk_pages: number[];
  status: "stored" | "parsing" | "ready" | "partial_ready" | "needs_review" | "failed";
  status_counts: Record<string, number>;
  vector_count: number;
  warnings: string[];
};

export type PlanGenerateRequest = {
  days?: number;
  start_date?: string | null;
};

export type PlanGenerateResponse = {
  created: number;
  end_date: string;
  start_date: string;
  total: number;
  warnings: string[];
};

export type SpaceDeleteRequest = {
  confirm_name: string;
};

export type SpaceList = {
  items: SpaceResponse[];
  limit: number;
  offset: number;
  total: number;
};

export type SpaceNameRequest = {
  name: string;
};

export type SpaceProfileResponse = {
  daily_minutes: number;
  exam_date: string | null;
  notes: string | null;
  self_level: "unknown" | "weak" | "medium" | "strong";
  space_id: string;
  updated_at: string;
  weak_topic_ids: string[];
};

export type SpaceProfileUpdateRequest = {
  daily_minutes?: number;
  exam_date?: string | null;
  notes?: string | null;
  self_level?: "unknown" | "weak" | "medium" | "strong";
  weak_topic_ids?: string[];
};

export type SpaceResponse = {
  agent: AgentResponse;
  created_at: string;
  document_count: number;
  id: string;
  name: string;
  updated_at: string;
};

export type StudyTaskList = {
  items: StudyTaskResponse[];
  limit: number;
  offset: number;
  total: number;
};

export type StudyTaskResponse = {
  created_at: string;
  duration_minutes: number;
  id: string;
  scheduled_on: string;
  space_id: string;
  status: "pending" | "done" | "skipped";
  title: string;
  topic_id: string | null;
  updated_at: string;
};

export type StudyTaskUpdateRequest = {
  status: "pending" | "done" | "skipped";
};

export type TopicAnalyzeRequest = {
  max_topics?: number;
};

export type TopicAnalyzeResponse = {
  created: number;
  source: "local" | "llm";
  total: number;
  updated: number;
  warnings: string[];
};

export type TopicList = {
  items: TopicResponse[];
  limit: number;
  offset: number;
  total: number;
};

export type TopicResponse = {
  chapter: string | null;
  created_at: string;
  document_ids: string[];
  evidence: string | null;
  id: string;
  page_refs: number[];
  source: "local" | "llm";
  space_id: string;
  title: string;
  updated_at: string;
  weight: number;
};

export const apiRoutes = [
  "/api/documents/{document_id}",
  "/api/documents/{document_id}/content",
  "/api/documents/{document_id}/ingestion",
  "/api/documents/{document_id}/reparse",
  "/api/documents/{document_id}/review/{page_number}",
  "/api/health",
  "/api/spaces",
  "/api/spaces/{space_id}",
  "/api/spaces/{space_id}/documents",
  "/api/spaces/{space_id}/plan",
  "/api/spaces/{space_id}/profile",
  "/api/spaces/{space_id}/tasks",
  "/api/spaces/{space_id}/tasks/{task_id}",
  "/api/spaces/{space_id}/topics",
  "/api/spaces/{space_id}/topics/analyze"
] as const;
