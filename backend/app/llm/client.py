"""OpenAI 兼容的薄客户端：只做三件事——发消息、收 JSON、按 schema 校验。

不引入 LangChain/LangGraph：当前只需要「一次请求 → 一个结构化对象」，
自己写 150 行比拉一整套编排框架更轻，也不会把模型厂商锁死（换 base_url 即可）。
"""

import json
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings
from app.errors import LlmNotConfigured, LlmRequestFailed


def _message(role: str, content: Any) -> dict[str, Any]:
    return {"role": role, "content": content}


@dataclass(slots=True)
class LlmClient:
    base_url: str
    api_key: str
    model: str
    timeout_seconds: int = 60
    reasoning_effort: str | None = None
    transport: httpx.BaseTransport | None = None

    @classmethod
    def from_settings(cls, settings: Settings, model: str | None = None) -> "LlmClient":
        if not settings.llm_base_url or not settings.llm_api_key:
            raise LlmNotConfigured()
        return cls(
            base_url=settings.llm_base_url.rstrip("/"),
            api_key=settings.llm_api_key,
            model=model or settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            reasoning_effort=settings.llm_reasoning_effort,
        )

    @classmethod
    def maybe_from_settings(
        cls, settings: Settings, model: str | None = None
    ) -> "LlmClient | None":
        if not settings.llm_base_url or not settings.llm_api_key:
            return None
        return cls.from_settings(settings, model)

    def complete_json(
        self,
        *,
        system: str,
        user: Any,
        schema: dict[str, Any],
        schema_name: str = "result",
        model: str | None = None,
        reasoning_effort: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "model": model or self.model,
            "messages": [_message("system", system), _message("user", user)],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "strict": True,
                    "schema": schema,
                },
            },
        }
        effort = (
            reasoning_effort
            if reasoning_effort is not None
            else self.reasoning_effort
        )
        if effort:
            payload["reasoning_effort"] = effort
        if effort == "none":
            # 关闭思考时用确定性采样；开启思考时沿用模型默认采样（Qwen3.5 默认温度 1，
            # 强设 0 会反复思考不收敛）。
            payload["temperature"] = 0
        try:
            content = self._post(payload)
        except _UnsupportedResponseFormat:
            payload.pop("response_format")
            payload["messages"][0]["content"] = (
                f"{system}\n\n只输出 JSON，且必须符合以下 JSON Schema：\n"
                f"{json.dumps(schema, ensure_ascii=False)}"
            )
            content = self._post(payload)
        try:
            return json.loads(content)
        except json.JSONDecodeError as error:
            raise LlmRequestFailed(
                "模型返回的不是合法 JSON。", details={"raw": content[:200]}
            ) from error

    def _post(self, payload: dict[str, Any]) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(
                timeout=self.timeout_seconds, transport=self.transport
            ) as client:
                response = client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as error:
            raise LlmRequestFailed(
                f"无法连接模型服务：{error.__class__.__name__}"
            ) from error

        if response.status_code in {400, 422} and "response_format" in payload:
            raise _UnsupportedResponseFormat(response.text)
        if response.status_code >= 400:
            raise LlmRequestFailed(
                f"模型服务返回 {response.status_code}。",
                details={"body": response.text[:300]},
            )
        try:
            body = response.json()
            return body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, ValueError) as error:
            raise LlmRequestFailed(
                "模型返回结构不符合 OpenAI 兼容格式。"
            ) from error


class _UnsupportedResponseFormat(Exception):
    """服务端不支持 json_schema 时内部降级用，不对外暴露。"""
