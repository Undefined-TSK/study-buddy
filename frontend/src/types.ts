// 前端只从这里取类型：全部由 contracts/openapi.json 生成，禁止手写接口类型。
import type {
  AgentResponse,
  DocumentResponse,
  ErrorRecordResponse,
  FlashcardResponse,
  SpaceProfileResponse,
  SpaceResponse,
  StudyTaskResponse,
  TopicMasteryResponse,
  TopicResponse,
} from "./contract.generated";

export * from "./contract.generated";

export type Agent = AgentResponse;
export type Space = SpaceResponse;
export type Document = DocumentResponse;
export type DocumentStatus = Document["status"];
export type Topic = TopicResponse;
export type StudyTask = StudyTaskResponse;
export type SpaceProfile = SpaceProfileResponse;
export type SelfLevel = SpaceProfile["self_level"];
export type TaskStatus = StudyTask["status"];
export type ErrorRecord = ErrorRecordResponse;
export type ErrorStatus = ErrorRecord["status"];
export type ErrorType = ErrorRecord["error_type"];
export type TopicMastery = TopicMasteryResponse;
export type Flashcard = FlashcardResponse;
