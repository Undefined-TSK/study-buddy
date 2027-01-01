// 前端只从这里取类型：全部由 contracts/openapi.json 生成，禁止手写接口类型。
import type {
  AgentResponse,
  DocumentResponse,
  SpaceProfileResponse,
  SpaceResponse,
  StudyTaskResponse,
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

export interface Paged<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
