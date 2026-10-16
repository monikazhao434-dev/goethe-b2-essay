from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator


ErrorType = Literal[
    "grammar",
    "vocabulary",
    "structure",
    "content",
    "register",
    "pragmatics",
    "other",
]

Provider = Literal["deepseek", "gpt"]


class Subscore(BaseModel):
    dimension: str
    score: float
    max_score: float
    comment: str


class EssayError(BaseModel):
    type: ErrorType
    original: str
    suggestion: str
    explanation: str


class Meta(BaseModel):
    exam_level: str = "Goethe B2"
    task_title: str
    model: str
    scored_at: str


class EvaluationResult(BaseModel):
    total_score: float
    max_total_score: float
    subscores: list[Subscore]
    overall_comment: str
    rewrite_example: str
    errors: list[EssayError]
    meta: Meta


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SendCodeRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not EMAIL_RE.match(value):
            raise ValueError("邮箱格式不正确")
        return value


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    code: str = Field(pattern=r"^\d{6}$")

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not EMAIL_RE.match(value):
            raise ValueError("邮箱格式不正确")
        return value


class CreateEvaluationRequest(BaseModel):
    """创建评估任务。provider 不对外暴露（本版本仅 DeepSeek，GPT 对普通用户隐藏）。"""

    task_text: str = Field(min_length=1)
    essay_text: str = Field(min_length=1)
    teil: Literal["teil1", "teil2"] = Field(default="teil1", description="teil1 或 teil2")
