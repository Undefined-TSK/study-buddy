import { apiRoutes } from "./contract.generated";
import type {
  Agent,
  Document,
  DocumentList,
  ErrorRecordList,
  ErrorResponse,
  ErrorRetryRequest,
  ErrorRetryResponse,
  ExplainRequest,
  ExplainResponse,
  FlashcardGenerateRequest,
  FlashcardGenerateResponse,
  FlashcardList,
  FlashcardResponse,
  FlashcardReviewRequest,
  IngestionReport,
  MasteryList,
  MockExamGenerateRequest,
  MockExamGenerateResponse,
  MockExamSubmitRequest,
  MockExamSubmitResponse,
  PlanGenerateRequest,
  PlanGenerateResponse,
  Space,
  SpaceList,
  SpaceProfile,
  SpaceProfileUpdateRequest,
  StudyTask,
  StudyTaskList,
  StudyTaskUpdateRequest,
  TaskStatus,
  TopicAnalyzeResponse,
  TopicList,
  TutoringFinishResponse,
  TutoringReplyRequest,
  TutoringSessionCreateRequest,
  TutoringTurnResponse,
  VerifyRequest,
  VerifyResponse,
} from "./types";

export type ApiRoute = (typeof apiRoutes)[number];

export class ApiError extends Error {
  code: string;
  status: number;
  details: unknown;

  constructor(message: string, status: number, code: string, details: unknown = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function buildPath(template: ApiRoute, params: Record<string, string> = {}): string {
  return template.replace(/\{(\w+)\}/g, (_match, key: string) =>
    encodeURIComponent(params[key] ?? ""),
  );
}

function withQuery(path: string, query: Record<string, string | number | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const suffix = search.toString();
  return suffix ? `${path}?${suffix}` : path;
}

function readError(payload: unknown, status: number) {
  const envelope = payload as ErrorResponse | null;
  const body = envelope && typeof envelope === "object" ? envelope.error : undefined;
  return {
    code: body?.code ?? `HTTP_${status}`,
    message: body?.message ?? `请求失败（${status}），请稍后重试。`,
    details: body?.details ?? null,
  };
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(path, { ...options, headers });
  } catch {
    throw new ApiError("无法连接服务器，请确认后端服务已启动后重试。", 0, "NETWORK_ERROR");
  }

  const text = await response.text();
  let payload: unknown = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      if (response.ok) {
        throw new ApiError("服务返回了无法解析的数据，请稍后重试。", response.status, "BAD_RESPONSE");
      }
    }
  }

  if (!response.ok) {
    const error = readError(payload, response.status);
    throw new ApiError(error.message, response.status, error.code, error.details);
  }

  return payload as T;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  body: JSON.stringify(body),
});

export const api = {
  getSpaces: (params: { limit?: number; offset?: number } = {}) =>
    request<SpaceList>(
      withQuery(buildPath("/api/spaces"), { limit: params.limit ?? 100, offset: params.offset ?? 0 }),
    ),

  getSpace: (id: string) => request<Space>(buildPath("/api/spaces/{space_id}", { space_id: id })),

  createSpace: (name: string) =>
    request<Space>(buildPath("/api/spaces"), json({ name })),

  renameSpace: (id: string, name: string) =>
    request<Space>(buildPath("/api/spaces/{space_id}", { space_id: id }), {
      method: "PATCH",
      body: JSON.stringify({ name }),
    }),

  renameAgent: (spaceId: string, displayName: string) =>
    request<Agent>(buildPath("/api/spaces/{space_id}/agent", { space_id: spaceId }), {
      method: "PATCH",
      body: JSON.stringify({ display_name: displayName }),
    }),

  deleteSpace: (id: string, confirmName: string) =>
    request<void>(buildPath("/api/spaces/{space_id}", { space_id: id }), {
      method: "DELETE",
      body: JSON.stringify({ confirm_name: confirmName }),
    }),

  getDocuments: (
    spaceId: string,
    params: { limit?: number; offset?: number } = {},
  ) =>
    request<DocumentList>(
      withQuery(buildPath("/api/spaces/{space_id}/documents", { space_id: spaceId }), {
        limit: params.limit ?? 50,
        offset: params.offset ?? 0,
      }),
    ),

  uploadDocument: (spaceId: string, file: File, name: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("name", name);
    return request<Document>(
      buildPath("/api/spaces/{space_id}/documents", { space_id: spaceId }),
      { method: "POST", body: form },
    );
  },

  renameDocument: (id: string, name: string) =>
    request<Document>(buildPath("/api/documents/{document_id}", { document_id: id }), {
      method: "PATCH",
      body: JSON.stringify({ name }),
    }),

  deleteDocument: (id: string) =>
    request<void>(buildPath("/api/documents/{document_id}", { document_id: id }), {
      method: "DELETE",
    }),

  reparseDocument: (id: string) =>
    request<Document>(buildPath("/api/documents/{document_id}/reparse", { document_id: id }), {
      method: "POST",
    }),

  getDocumentIngestion: (id: string) =>
    request<IngestionReport>(
      buildPath("/api/documents/{document_id}/ingestion", { document_id: id }),
    ),

  getProfile: (spaceId: string) =>
    request<SpaceProfile>(buildPath("/api/spaces/{space_id}/profile", { space_id: spaceId })),

  updateProfile: (spaceId: string, payload: SpaceProfileUpdateRequest) =>
    request<SpaceProfile>(buildPath("/api/spaces/{space_id}/profile", { space_id: spaceId }), {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  getTopics: (spaceId: string, params: { limit?: number; offset?: number } = {}) =>
    request<TopicList>(
      withQuery(buildPath("/api/spaces/{space_id}/topics", { space_id: spaceId }), {
        limit: params.limit ?? 60,
        offset: params.offset ?? 0,
      }),
    ),

  analyzeTopics: (spaceId: string, maxTopics = 20) =>
    request<TopicAnalyzeResponse>(
      buildPath("/api/spaces/{space_id}/topics/analyze", { space_id: spaceId }),
      json({ max_topics: maxTopics }),
    ),

  generatePlan: (spaceId: string, payload: PlanGenerateRequest) =>
    request<PlanGenerateResponse>(buildPath("/api/spaces/{space_id}/plan", { space_id: spaceId }), json(payload)),

  getTasks: (
    spaceId: string,
    params: { start?: string; end?: string; limit?: number; offset?: number } = {},
  ) =>
    request<StudyTaskList>(
      withQuery(buildPath("/api/spaces/{space_id}/tasks", { space_id: spaceId }), {
        start: params.start,
        end: params.end,
        limit: params.limit ?? 100,
        offset: params.offset ?? 0,
      }),
    ),

  updateTask: (spaceId: string, taskId: string, status: TaskStatus) =>
    request<StudyTask>(
      buildPath("/api/spaces/{space_id}/tasks/{task_id}", {
        space_id: spaceId,
        task_id: taskId,
      }),
      { method: "PATCH", body: JSON.stringify({ status } satisfies StudyTaskUpdateRequest) },
    ),

  getMastery: (spaceId: string, params: { limit?: number; offset?: number } = {}) =>
    request<MasteryList>(
      withQuery(buildPath("/api/spaces/{space_id}/mastery", { space_id: spaceId }), {
        limit: params.limit ?? 60,
        offset: params.offset ?? 0,
      }),
    ),

  getErrors: (
    spaceId: string,
    params: {
      limit?: number;
      offset?: number;
      status?: ErrorRecordList["items"][number]["status"];
      topic_id?: string;
    } = {},
  ) =>
    request<ErrorRecordList>(
      withQuery(buildPath("/api/spaces/{space_id}/errors", { space_id: spaceId }), {
        limit: params.limit ?? 100,
        offset: params.offset ?? 0,
        status: params.status,
        topic_id: params.topic_id,
      }),
    ),

  retryError: (spaceId: string, errorId: string, payload: ErrorRetryRequest) =>
    request<ErrorRetryResponse>(
      buildPath("/api/spaces/{space_id}/errors/{error_id}/retry", {
        space_id: spaceId,
        error_id: errorId,
      }),
      json(payload),
    ),

  explainTopic: (spaceId: string, payload: ExplainRequest) =>
    request<ExplainResponse>(
      buildPath("/api/spaces/{space_id}/explain", { space_id: spaceId }),
      json(payload),
    ),

  startTutoring: (spaceId: string, payload: TutoringSessionCreateRequest) =>
    request<TutoringTurnResponse>(
      buildPath("/api/spaces/{space_id}/tutoring/sessions", { space_id: spaceId }),
      json(payload),
    ),

  replyTutoring: (spaceId: string, sessionId: string, payload: TutoringReplyRequest) =>
    request<TutoringTurnResponse>(
      buildPath("/api/spaces/{space_id}/tutoring/sessions/{session_id}/reply", {
        space_id: spaceId,
        session_id: sessionId,
      }),
      json(payload),
    ),

  finishTutoring: (spaceId: string, sessionId: string) =>
    request<TutoringFinishResponse>(
      buildPath("/api/spaces/{space_id}/tutoring/sessions/{session_id}/finish", {
        space_id: spaceId,
        session_id: sessionId,
      }),
      { method: "POST" },
    ),

  verifySteps: (spaceId: string, payload: VerifyRequest) =>
    request<VerifyResponse>(
      buildPath("/api/spaces/{space_id}/verify", { space_id: spaceId }),
      json(payload),
    ),

  generateMockExam: (spaceId: string, payload: MockExamGenerateRequest) =>
    request<MockExamGenerateResponse>(
      buildPath("/api/spaces/{space_id}/mock-exams/generate", { space_id: spaceId }),
      json(payload),
    ),

  submitMockExam: (spaceId: string, sessionId: string, payload: MockExamSubmitRequest) =>
    request<MockExamSubmitResponse>(
      buildPath("/api/spaces/{space_id}/mock-exams/{session_id}/submit", {
        space_id: spaceId,
        session_id: sessionId,
      }),
      json(payload),
    ),

  generateFlashcards: (spaceId: string, payload: FlashcardGenerateRequest) =>
    request<FlashcardGenerateResponse>(
      buildPath("/api/spaces/{space_id}/flashcards/generate", { space_id: spaceId }),
      json(payload),
    ),

  getFlashcards: (spaceId: string, params: { limit?: number; offset?: number } = {}) =>
    request<FlashcardList>(
      withQuery(buildPath("/api/spaces/{space_id}/flashcards", { space_id: spaceId }), {
        limit: params.limit ?? 100,
        offset: params.offset ?? 0,
      }),
    ),

  getDueFlashcards: (
    spaceId: string,
    params: { limit?: number; offset?: number; on?: string } = {},
  ) =>
    request<FlashcardList>(
      withQuery(buildPath("/api/spaces/{space_id}/flashcards/due", { space_id: spaceId }), {
        limit: params.limit ?? 100,
        offset: params.offset ?? 0,
        on: params.on,
      }),
    ),

  reviewFlashcard: (spaceId: string, cardId: string, payload: FlashcardReviewRequest) =>
    request<FlashcardResponse>(
      buildPath("/api/spaces/{space_id}/flashcards/{card_id}/review", {
        space_id: spaceId,
        card_id: cardId,
      }),
      json(payload),
    ),
};

export function documentContentUrl(id: string) {
  return buildPath("/api/documents/{document_id}/content", { document_id: id });
}

export function reviewImageUrl(id: string, pageNumber: number) {
  return buildPath("/api/documents/{document_id}/review/{page_number}", {
    document_id: id,
    page_number: String(pageNumber),
  });
}

export function getErrorMessage(error: unknown) {
  return error instanceof Error ? error.message : "操作未完成，请稍后重试。";
}
