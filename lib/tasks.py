"""进程内异步评估执行器（v2：任务表 + 后台执行 + 前端轮询，扩容再上 Redis+RQ/Celery）。"""
from __future__ import annotations

import asyncio
import logging
import threading
import time
from datetime import datetime, timezone

from . import config, store
from .db import Evaluation, SessionLocal
from .deepseek import LLMError, evaluate_essay_with_usage
from .prompt import TEIL1_MAX, TEIL2_MAX
from .rag import RubricError
from .schema import EvaluationResult

logger = logging.getLogger("tasks")


def _estimate_cost(usage: dict, provider: str) -> float | None:
    if provider != "deepseek":
        return None
    price_in = config.DEEPSEEK_PRICE_INPUT_PER_1M
    price_out = config.DEEPSEEK_PRICE_OUTPUT_PER_1M
    if not price_in and not price_out:
        return None
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    return round(
        prompt_tokens * price_in / 1_000_000 + completion_tokens * price_out / 1_000_000,
        6,
    )


def _mock_result(task_text: str, teil: str) -> EvaluationResult:
    """仅 MOCK_EVALUATION=1（本地自测）：构造符合硬规则的模拟结果。"""
    max_map = TEIL2_MAX if teil == "teil2" else TEIL1_MAX
    ratios = (0.7, 0.8, 0.75, 0.7)
    subs = []
    total = 0.0
    for (dim, max_score), ratio in zip(max_map.items(), ratios):
        score = min(float(max_score) - 0.5, round(max_score * ratio * 2) / 2)
        score = max(0.0, score)
        total += score
        subs.append(
            {
                "dimension": dim,
                "score": score,
                "max_score": max_score,
                "comment": "模拟评分（MOCK_EVALUATION 模式，仅用于本地自测）",
            }
        )
    now = datetime.now(timezone.utc).isoformat()
    data = {
        "total_score": round(total, 1),
        "max_total_score": sum(max_map.values()),
        "subscores": subs,
        "overall_comment": "这是本地自测用的模拟评分结果，不代表真实评分。",
        "rewrite_example": "Dies ist ein Beispiel für die Umschreibung (MOCK).",
        "errors": [
            {
                "type": "pragmatics",
                "original": "示例片段",
                "suggestion": "Beispiel",
                "explanation": "模拟错误（MOCK 模式）",
            }
        ],
        "meta": {
            "exam_level": "Goethe B2",
            "task_title": task_text[:80],
            "model": "mock",
            "scored_at": now,
        },
    }
    return EvaluationResult.model_validate(data)


async def run_task(task_id: str) -> None:
    with SessionLocal() as db:
        row = db.get(Evaluation, task_id)
        if row is None or row.status not in ("queued", "running"):
            return
        if row.status == "queued":
            store.mark_running(db, task_id)

    start = time.monotonic()
    try:
        if config.MOCK_EVALUATION:
            await asyncio.sleep(max(0.0, config.MOCK_DELAY_SECONDS))
            result = _mock_result(row.task_text, row.teil)
            usage: dict = {"prompt_tokens": 1234, "completion_tokens": 567, "total_tokens": 1801}
        else:
            result, usage = await evaluate_essay_with_usage(
                row.task_text, row.essay_text, teil=row.teil, provider=row.provider
            )
        duration_ms = int((time.monotonic() - start) * 1000)
        cost = _estimate_cost(usage, row.provider)
        with SessionLocal() as db:
            store.finish_success(
                db, task_id, row.user_id, result, result.meta.model, duration_ms, cost, usage
            )
    except store.QuotaExceeded as exc:
        with SessionLocal() as db:
            store.finish_failed(db, task_id, str(exc))
    except (LLMError, RubricError) as exc:
        with SessionLocal() as db:
            store.finish_failed(db, task_id, str(exc))
    except Exception:  # noqa: BLE001
        logger.exception("评估任务 %s 异常", task_id)
        with SessionLocal() as db:
            store.finish_failed(db, task_id, "评估服务异常，请稍后重试")


def enqueue(task_id: str) -> None:
    try:
        asyncio.create_task(run_task(task_id))
    except RuntimeError:
        # 不在事件循环内（理论不会发生在 uvicorn 请求上下文）：退回线程兜底
        thread = threading.Thread(target=lambda: asyncio.run(run_task(task_id)), daemon=True)
        thread.start()


def recover_interrupted() -> int:
    """服务启动时：遗留的 queued/running 任务置 failed（不扣额度）。"""
    return store.recover_interrupted()
