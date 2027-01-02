// 由 scripts/generate-contract.mjs 依据 contracts/openapi.json 生成，请勿手改。
// 重新生成：npm run contract

export type AgentAskRequest = {
  message: string;
};

export type AgentAskResponse = {
  answer: string;
  citations: AgentCitation[];
  warnings: string[];
};

export type AgentCitation = {
  document_id: string | null;
  document_name: string | null;
  excerpt: string;
  page: number;
};

export type AgentNameRequest = {
  display_name: string;
};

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

export type Citation = {
  document_id: string | null;
  excerpt: string;
  page: number;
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

export type ErrorRecordList = {
  items: ErrorRecordResponse[];
  limit: number;
  offset: number;
  total: number;
};

export type ErrorRecordResponse = {
  error_type: "concept" | "calculation" | "reading" | "unanswered";
  first_seen_at: string;
  id: string;
  last_seen_at: string;
  occurrence_count: number;
  practice_item_id: string;
  prompt: string | null;
  resolved_at: string | null;
  space_id: string;
  status: "open" | "resolved";
  topic_id: string | null;
  topic_title: string | null;
};

export type ErrorResponse = {
  error: ErrorBody;
};

export type ErrorRetryRequest = {
  grading?: "auto" | "llm" | "self";
  is_correct: boolean;
  user_answer?: string | null;
};

export type ErrorRetryResponse = {
  error: ErrorRecordResponse;
  item: PracticeItemResponse;
  mastery: TopicMasteryResponse | null;
};

export type ExplainRequest = {
  source_task_id?: string | null;
  topic_id: string;
};

export type ExplainResponse = {
  page_refs: number[];
  sections: ExplainSection[];
  session_id: string;
  title: string;
  topic_id: string;
  warnings: string[];
};

export type ExplainSection = {
  citations: Citation[];
  content: string;
  heading: string;
};

export type FlashcardGenerateRequest = {
  topic_ids?: string[] | null;
};

export type FlashcardGenerateResponse = {
  created: number;
  total: number;
  warnings: string[];
};

export type FlashcardList = {
  items: FlashcardResponse[];
  limit: number;
  offset: number;
  total: number;
};

export type FlashcardResponse = {
  back: string;
  created_at: string;
  due_on: string;
  front: string;
  id: string;
  interval_days: number;
  lapses: number;
  last_reviewed_at: string | null;
  space_id: string;
  topic_id: string | null;
  topic_title: string | null;
};

export type FlashcardReviewRequest = {
  remembered: boolean;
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
  risk_page_details: RiskPageDetail[];
  risk_pages: number[];
  status: "stored" | "parsing" | "ready" | "partial_ready" | "needs_review" | "failed";
  status_counts: Record<string, number>;
  vector_count: number;
  warnings: string[];
};

export type MasteryList = {
  items: TopicMasteryResponse[];
  limit: number;
  offset: number;
  total: number;
};

export type MockExamAnswer = {
  item_id: string;
  user_answer?: string;
};

export type MockExamGenerateRequest = {
  question_count?: number;
  source_task_id?: string | null;
};

export type MockExamGenerateResponse = {
  question_count: number;
  questions: MockExamQuestion[];
  session_id: string | null;
  warnings: string[];
};

export type MockExamQuestion = {
  item_id: string;
  page_refs: number[];
  prompt: string;
  source_excerpt: string;
  topic_id: string;
  topic_title: string;
};

export type MockExamQuestionResult = {
  expected_answer: string | null;
  is_correct: boolean;
  item_id: string;
  prompt: string;
  topic_id: string | null;
  topic_title: string | null;
  user_answer: string | null;
};

export type MockExamSubmitRequest = {
  answers?: MockExamAnswer[];
};

export type MockExamSubmitResponse = {
  correct_count: number;
  created_errors: number;
  mastery: TopicMasteryResponse[];
  results: MockExamQuestionResult[];
  session_id: string;
  status: "active" | "finished" | "abandoned";
  total_count: number;
  total_score: number;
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

export type PracticeItemResponse = {
  created_at: string;
  duration_seconds: number | null;
  error_type: "concept" | "calculation" | "reading" | "unanswered" | null;
  expected_answer: string | null;
  grading: "auto" | "llm" | "self";
  id: string;
  is_correct: boolean | null;
  prompt: string;
  session_id: string;
  space_id: string;
  topic_id: string | null;
  user_answer: string | null;
  verify_payload: Record<string, unknown> | null;
};

export type PracticeItemSubmission = {
  duration_seconds?: number | null;
  error_type?: "concept" | "calculation" | "reading" | "unanswered" | null;
  expected_answer?: string | null;
  grading?: "auto" | "llm" | "self";
  is_correct?: boolean | null;
  prompt: string;
  topic_id?: string | null;
  user_answer?: string | null;
};

export type PracticeSessionCreateRequest = {
  kind: "explain" | "verify" | "quiz" | "flashcard";
  source_task_id?: string | null;
  topic_id?: string | null;
};

export type PracticeSessionResponse = {
  finished_at: string | null;
  id: string;
  kind: "explain" | "verify" | "quiz" | "flashcard";
  source_task_id: string | null;
  space_id: string;
  started_at: string;
  status: "active" | "finished" | "abandoned";
  topic_id: string | null;
};

export type PracticeSubmitRequest = {
  finish?: boolean;
  items: PracticeItemSubmission[];
};

export type PracticeSubmitResponse = {
  created_errors: number;
  items: PracticeItemResponse[];
  mastery: TopicMasteryResponse[];
  resolved_errors: number;
  session_id: string;
  status: "active" | "finished" | "abandoned";
};

export type RiskPageDetail = {
  page_number: number;
  reasons: string[];
  status: "ready_text" | "needs_ocr" | "needs_advanced_parse" | "blank";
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

export type TopicMasteryResponse = {
  correct_count: number;
  last_practiced_at: string | null;
  mastery_score: number;
  practice_count: number;
  space_id: string;
  topic_id: string;
  topic_title: string;
  updated_at: string;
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

export type TutoringFinishResponse = {
  finalized_item: PracticeItemResponse | null;
  finished_at: string;
  mastery: TopicMasteryResponse | null;
  session_id: string;
  status: "active" | "finished" | "abandoned";
};

export type TutoringReplyRequest = {
  message: string;
};

export type TutoringSessionCreateRequest = {
  source_task_id?: string | null;
  topic_id: string;
};

export type TutoringTurnResponse = {
  can_advance: boolean;
  message: string;
  revealed_answer: boolean;
  session_id: string;
  solved: boolean;
  turn: number;
};

export type VerifiedStep = {
  claimed_result: string;
  computed_result: string;
  expression: string;
  index: number;
  is_correct: boolean;
};

export type VerifyRequest = {
  source_task_id?: string | null;
  steps: VerifyStep[];
  topic_id?: string | null;
};

export type VerifyResponse = {
  expected_result: string | null;
  first_error_step: number | null;
  is_correct: boolean;
  message: string;
  session_id: string;
  steps: VerifiedStep[];
};

export type VerifyStep = {
  claimed_result: string;
  expression: string;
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
  "/api/spaces/{space_id}/agent",
  "/api/spaces/{space_id}/agent/ask",
  "/api/spaces/{space_id}/documents",
  "/api/spaces/{space_id}/errors",
  "/api/spaces/{space_id}/errors/{error_id}/retry",
  "/api/spaces/{space_id}/explain",
  "/api/spaces/{space_id}/flashcards",
  "/api/spaces/{space_id}/flashcards/due",
  "/api/spaces/{space_id}/flashcards/generate",
  "/api/spaces/{space_id}/flashcards/{card_id}/review",
  "/api/spaces/{space_id}/mastery",
  "/api/spaces/{space_id}/mock-exams/generate",
  "/api/spaces/{space_id}/mock-exams/{session_id}/submit",
  "/api/spaces/{space_id}/plan",
  "/api/spaces/{space_id}/practice/sessions",
  "/api/spaces/{space_id}/practice/sessions/{session_id}/submit",
  "/api/spaces/{space_id}/profile",
  "/api/spaces/{space_id}/tasks",
  "/api/spaces/{space_id}/tasks/{task_id}",
  "/api/spaces/{space_id}/topics",
  "/api/spaces/{space_id}/topics/analyze",
  "/api/spaces/{space_id}/tutoring/sessions",
  "/api/spaces/{space_id}/tutoring/sessions/{session_id}/finish",
  "/api/spaces/{space_id}/tutoring/sessions/{session_id}/reply",
  "/api/spaces/{space_id}/verify"
] as const;
