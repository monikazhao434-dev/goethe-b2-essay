from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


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


class EvaluateRequest(BaseModel):
    task_text: str = Field(min_length=1)
    essay_text: str = Field(min_length=1)
    teil: str = Field(default="teil1", description="teil1 或 teil2")
    provider: Provider = Field(default="deepseek", description="deepseek 或 gpt")


class HistoryItem(BaseModel):
    id: str
    task_text: str
    essay_text: str
    result_json: EvaluationResult
    created_at: str
