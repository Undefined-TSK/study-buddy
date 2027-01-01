"""统一错误类型与错误响应。

业务代码禁止直接抛 HTTPException，一律抛 AppError 子类，由处理器转成统一信封：
{"error": {"code": "...", "message": "...", "details": {...}}}
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    code = "INTERNAL_ERROR"
    status_code = 500
    message = "服务器内部错误，请稍后重试。"

    def __init__(
        self,
        message: str | None = None,
        details: dict[str, Any] | None = None,
        *,
        status_code: int | None = None,
    ) -> None:
        self.message = message or self.message
        self.details = details
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.message)

    def to_response(self) -> JSONResponse:
        return JSONResponse(
            status_code=self.status_code,
            content={
                "error": {
                    "code": self.code,
                    "message": self.message,
                    "details": self.details,
                }
            },
        )


class ValidationFailed(AppError):
    code = "VALIDATION_ERROR"
    status_code = 422
    message = "请求参数不合法。"


class SpaceNotFound(AppError):
    code = "SPACE_NOT_FOUND"
    status_code = 404
    message = "空间不存在。"


class SpaceNameTaken(AppError):
    code = "SPACE_NAME_TAKEN"
    status_code = 409
    message = "已存在同名空间。"


class SpaceNameMismatch(AppError):
    code = "SPACE_NAME_MISMATCH"
    status_code = 400
    message = "确认名称与当前空间名不一致，已拒绝删除。"


class DocumentNotFound(AppError):
    code = "DOCUMENT_NOT_FOUND"
    status_code = 404
    message = "资料不存在。"


class DocumentNameTaken(AppError):
    code = "DOCUMENT_NAME_TAKEN"
    status_code = 409
    message = "该空间下已存在同名资料。"


class DocumentFileMissing(AppError):
    code = "DOCUMENT_FILE_MISSING"
    status_code = 404
    message = "资料文件已丢失，请重新上传。"


class UnsupportedMedia(AppError):
    code = "UNSUPPORTED_MEDIA_TYPE"
    status_code = 415
    message = "仅支持 PDF 文件。"


class FileTooLarge(AppError):
    code = "FILE_TOO_LARGE"
    status_code = 413
    message = "文件超过大小上限。"


class InvalidPdf(AppError):
    code = "INVALID_PDF"
    status_code = 400
    message = "文件不是有效的 PDF。"


class ReviewPageNotFound(AppError):
    code = "REVIEW_PAGE_NOT_FOUND"
    status_code = 404
    message = "该页没有可查看的待复核页图像。"


class StudyTaskNotFound(AppError):
    code = "STUDY_TASK_NOT_FOUND"
    status_code = 404
    message = "复习任务不存在或不属于该空间。"


class IngestionConflict(AppError):
    code = "INGESTION_CONFLICT"
    status_code = 409
    message = "该资料正在解析中，请稍后再试。"


class CrossSpaceAccess(AppError):
    code = "CROSS_SPACE_ACCESS"
    status_code = 403
    message = "禁止跨空间访问，当前请求只允许访问所属空间。"


class LlmNotConfigured(AppError):
    code = "LLM_NOT_CONFIGURED"
    status_code = 503
    message = "未配置大模型服务，请设置 LLM_BASE_URL 与 LLM_API_KEY。"


class RetrievalNotConfigured(AppError):
    code = "RETRIEVAL_NOT_CONFIGURED"
    status_code = 503
    message = "检索服务未就绪：缺少嵌入服务或向量库。"


class LlmRequestFailed(AppError):
    code = "LLM_REQUEST_FAILED"
    status_code = 502
    message = "大模型调用失败，请稍后重试。"


class TopicNotFound(AppError):
    code = "TOPIC_NOT_FOUND"
    status_code = 404
    message = "考点不存在或不属于该空间。"


class PracticeSessionNotFound(AppError):
    code = "PRACTICE_SESSION_NOT_FOUND"
    status_code = 404
    message = "练习会话不存在或不属于该空间。"


class PracticeSessionClosed(AppError):
    code = "PRACTICE_SESSION_CLOSED"
    status_code = 409
    message = "该练习会话已结束，请重新开始。"


class ErrorRecordNotFound(AppError):
    code = "ERROR_RECORD_NOT_FOUND"
    status_code = 404
    message = "错题记录不存在或不属于该空间。"


class ReviewCardNotFound(AppError):
    code = "REVIEW_CARD_NOT_FOUND"
    status_code = 404
    message = "抽背卡不存在或不属于该空间。"


class UnsupportedExpression(AppError):
    code = "UNSUPPORTED_EXPRESSION"
    status_code = 422
    message = "仅支持可解析的数值计算表达式，不支持符号、方程或证明题。"


def error_payload(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return exc.to_response()

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=error_payload(
                ValidationFailed.code,
                ValidationFailed.message,
                {"fields": [_field_error(error) for error in exc.errors()]},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = (
            "ROUTE_NOT_FOUND"
            if exc.status_code == 404
            else f"HTTP_{exc.status_code}"
        )
        message = exc.detail if isinstance(exc.detail, str) else "请求失败。"
        return JSONResponse(
            status_code=exc.status_code, content=error_payload(code, message)
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "未处理异常 %s %s", request.method, request.url.path, exc_info=exc
        )
        return JSONResponse(
            status_code=500,
            content=error_payload("INTERNAL_ERROR", "服务器内部错误，请稍后重试。"),
        )


def _field_error(error: dict[str, Any]) -> dict[str, Any]:
    location = [str(part) for part in error.get("loc", ())]
    return {
        "field": ".".join(location),
        "message": error.get("msg", ""),
    }
