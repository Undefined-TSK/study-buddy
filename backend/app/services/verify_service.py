"""07 高数理工防算错：对计算步骤做独立二次验算。

只处理可解析的数值计算表达式（四则、乘方、括号与常用数学函数）；
符号、方程、证明题等超出范围时明确拒绝并说明原因，不猜、不做完整解题。
"""

from __future__ import annotations

import ast
import math
import re
from typing import Any

from sqlalchemy.orm import Session

from app.errors import UnsupportedExpression, ValidationFailed
from app.models import PracticeItem, PracticeSession
from app.schemas import (
    VerifiedStep,
    VerifyRequest,
    VerifyResponse,
)
from app.services.practice_service import (
    PracticeService,
    recompute_mastery,
    record_error,
    utc_now,
)

ALLOWED_FUNCTIONS = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "ln": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "abs": abs,
}
CONSTANTS = {"pi": math.pi, "e": math.e}
SYMBOL_REPLACEMENTS = {
    "×": "*",
    "÷": "/",
    "−": "-",
    "–": "-",
    "（": "(",
    "）": ")",
    "π": "pi",
    "，": ",",
}
MAX_EXPONENT = 100.0
MAX_BASE = 1_000_000.0


def _evaluate(expression: str, *, context: str) -> float:
    cleaned = expression.strip()
    for source, target in SYMBOL_REPLACEMENTS.items():
        cleaned = cleaned.replace(source, target)
    cleaned = re.sub(r"(?<!\*)\^(?!\*)", "**", cleaned)
    if not cleaned:
        raise UnsupportedExpression(f"{context}为空，无法验算。")
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError as error:
        raise UnsupportedExpression(
            f"{context}不是可解析的数值表达式，请改写为四则或函数计算式。"
        ) from error
    try:
        value = _eval_node(tree.body)
    except UnsupportedExpression:
        raise
    except ZeroDivisionError as error:
        raise ValidationFailed(f"{context}出现除以零，无法求值。") from error
    except (ValueError, OverflowError) as error:
        raise ValidationFailed(f"{context}无法求值：{error}") from error
    except TypeError as error:
        raise UnsupportedExpression(f"{context}包含不支持的类型或运算。") from error
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise UnsupportedExpression(f"{context}的结果不是数值。")
    value = float(value)
    if not math.isfinite(value):
        raise ValidationFailed(f"{context}的结果不是有限数值。")
    return value


def _real(value: float | complex) -> float:
    if isinstance(value, complex):
        raise UnsupportedExpression("表达式出现复数或非实数中间结果，超出实数验算范围。")
    return value


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise UnsupportedExpression("仅支持数值常量。")
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id in CONSTANTS:
            return CONSTANTS[node.id]
        raise UnsupportedExpression(
            f"不支持符号「{node.id}」；只能验算纯数值表达式，符号与方程请用最终数值代入。"
        )
    if isinstance(node, ast.UnaryOp):
        operand = _real(_eval_node(node.operand))
        if isinstance(node.op, ast.UAdd):
            return +operand
        if isinstance(node.op, ast.USub):
            return -operand
        raise UnsupportedExpression("仅支持正负号的一元运算。")
    if isinstance(node, ast.BinOp):
        left = _real(_eval_node(node.left))
        right = _real(_eval_node(node.right))
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            if right == 0:
                raise ZeroDivisionError
            return left / right
        if isinstance(node.op, ast.FloorDiv):
            if right == 0:
                raise ZeroDivisionError
            return left // right
        if isinstance(node.op, ast.Mod):
            if right == 0:
                raise ZeroDivisionError
            return left % right
        if isinstance(node.op, ast.Pow):
            if abs(right) > MAX_EXPONENT or abs(left) > MAX_BASE:
                raise UnsupportedExpression("乘方数字过大，超出可验算范围。")
            return _real(left**right)
        raise UnsupportedExpression("不支持该运算符。")
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_FUNCTIONS:
            raise UnsupportedExpression("仅支持 sqrt/sin/cos/tan/log/ln/log10/exp/abs 函数。")
        if node.keywords:
            raise UnsupportedExpression("函数不支持关键字参数。")
        arguments = [_real(_eval_node(argument)) for argument in node.args]
        if len(arguments) != 1:
            raise UnsupportedExpression("每个函数只接受一个参数。")
        return _real(float(ALLOWED_FUNCTIONS[node.func.id](arguments[0])))
    raise UnsupportedExpression(
        "仅支持数值、四则、乘方、括号与常用数学函数；证明、方程与符号运算不在验算范围内。"
    )


def _format_number(value: float) -> str:
    if abs(value) < 1e-12:
        value = 0.0
    if abs(value - round(value)) < 1e-9 and abs(value) < 1e15:
        return str(round(value))
    return f"{value:.10g}"


class VerifyService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def verify(self, space_id: str, payload: VerifyRequest) -> VerifyResponse:
        practice = PracticeService(self.session)
        practice.require_space(space_id)
        if payload.topic_id is not None:
            practice.require_topic(space_id, payload.topic_id)
        practice.require_task(space_id, payload.source_task_id)

        verified: list[VerifiedStep] = []
        first_error_step: int | None = None
        expected_result: str | None = None
        for index, step in enumerate(payload.steps, start=1):
            computed = _evaluate(step.expression, context=f"第 {index} 步表达式")
            claimed = _evaluate(step.claimed_result, context=f"第 {index} 步结果")
            is_correct = math.isclose(
                computed, claimed, rel_tol=1e-9, abs_tol=1e-9
            )
            computed_text = _format_number(computed)
            if not is_correct and first_error_step is None:
                first_error_step = index
                expected_result = computed_text
            verified.append(
                VerifiedStep(
                    index=index,
                    expression=step.expression,
                    claimed_result=step.claimed_result,
                    computed_result=computed_text,
                    is_correct=is_correct,
                )
            )
        is_correct = first_error_step is None
        if is_correct:
            message = "所有步骤的表达式与结果一致，未发现计算错误。"
        else:
            wrong = verified[first_error_step - 1]
            message = (
                f"第 {first_error_step} 步计算有误：{wrong.expression} 应为 "
                f"{wrong.computed_result}，你写的是 {wrong.claimed_result}。"
            )

        now = utc_now()
        practice_payload: dict[str, Any] = {
            "steps": [step.model_dump() for step in verified],
            "first_error_step": first_error_step,
        }
        try:
            session = PracticeSession(
                space_id=space_id,
                kind="verify",
                topic_id=payload.topic_id,
                source_task_id=payload.source_task_id,
                status="finished",
                state={},
                finished_at=now,
            )
            self.session.add(session)
            self.session.flush()
            first_step = payload.steps[0]
            item = PracticeItem(
                space_id=space_id,
                session_id=session.id,
                topic_id=payload.topic_id,
                prompt=(
                    f"验算 {len(payload.steps)} 步计算（首步：{first_step.expression} "
                    f"= {first_step.claimed_result}）"
                )[:500],
                expected_answer="; ".join(step.computed_result for step in verified),
                user_answer="; ".join(step.claimed_result for step in payload.steps),
                is_correct=is_correct,
                grading="auto",
                error_type=None if is_correct else "calculation",
                verify_payload=practice_payload,
            )
            self.session.add(item)
            self.session.flush()
            if not is_correct:
                record_error(
                    self.session,
                    space_id=space_id,
                    topic_id=payload.topic_id,
                    item=item,
                    error_type="calculation",
                    now=now,
                )
            if payload.topic_id is not None:
                recompute_mastery(self.session, space_id, payload.topic_id, now)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        return VerifyResponse(
            session_id=session.id,
            is_correct=is_correct,
            first_error_step=first_error_step,
            expected_result=expected_result,
            steps=verified,
            message=message,
        )
