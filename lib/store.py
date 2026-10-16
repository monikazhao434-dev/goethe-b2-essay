"""数据访问层：用户额度 / 评估任务 / 历史 / 后台查询（docs/PRD/data-model.md）。"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import Float, func, select, update
from sqlalchemy.orm import Session

from . import config
from .auth import mask_email
from .db import Evaluation, Feedback, Quota, User, as_aware, engine, utcnow
from .schema import EvaluationResult


class QuotaExceeded(Exception):
    pass


_user_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(user_id: str) -> threading.Lock:
    with _locks_guard:
        return _user_locks.setdefault(user_id, threading.Lock())


def get_quota_row(db: Session, user_id: str) -> Quota:
    row = db.get(Quota, user_id)
    if row is None:
        row = Quota(user_id=user_id, total_free=config.FREE_QUOTA_TOTAL, used_free=0)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def quota_payload(db: Session, user_id: str) -> dict:
    row = get_quota_row(db, user_id)
    return {
        "total_free": row.total_free,
        "used_free": row.used_free,
        "remaining": max(0, row.total_free - row.used_free),
    }


def find_active_task(db: Session, user_id: str) -> Evaluation | None:
    """防重复提交：同一用户并发提交仅一次进入评估与扣费流程。"""
    return db.scalar(
        select(Evaluation)
        .where(
            Evaluation.user_id == user_id,
            Evaluation.status.in_(["queued", "running"]),
            Evaluation.deleted_at.is_(None),
        )
        .order_by(Evaluation.created_at.desc())
        .limit(1)
    )


def create_evaluation(
    db: Session,
    user_id: str,
    teil: str,
    task_text: str,
    essay_text: str,
    provider: str = "deepseek",
) -> Evaluation:
    quota = get_quota_row(db, user_id)
    if quota.used_free >= quota.total_free:
        raise QuotaExceeded("免费次数已用完，付费功能即将上线")
    row = Evaluation(
        user_id=user_id,
        teil=teil,
        provider=provider,
        status="queued",
        task_text=task_text,
        essay_text=essay_text,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def submit_evaluation(
    db: Session,
    user_id: str,
    teil: str,
    task_text: str,
    essay_text: str,
) -> tuple[Evaluation, bool]:
    """防并发穿透：进程内按用户加锁，重复提交只进入一次评估与扣费流程。"""
    with _lock_for(user_id):
        existing = find_active_task(db, user_id)
        if existing is not None:
            return existing, True
        row = create_evaluation(db, user_id, teil, task_text, essay_text)
        return row, False


def mark_running(db: Session, task_id: str) -> None:
    db.execute(
        update(Evaluation)
        .where(Evaluation.id == task_id, Evaluation.status == "queued")
        .values(status="running", updated_at=utcnow())
    )
    db.commit()


def finish_success(
    db: Session,
    task_id: str,
    user_id: str,
    result: EvaluationResult,
    model: str,
    duration_ms: int,
    cost_est: float | None,
    usage: dict | None = None,
) -> None:
    """同一事务内完成：额度原子扣减 + 写评估记录（成功才扣）。"""
    quota = db.get(Quota, user_id, with_for_update=True)
    if quota is None:
        db.rollback()
        raise RuntimeError("额度记录不存在")
    if quota.used_free >= quota.total_free:
        db.rollback()
        raise QuotaExceeded("免费次数已用完，付费功能即将上线")
    quota.used_free += 1
    quota.updated_at = utcnow()

    row = db.get(Evaluation, task_id)
    if row is None:
        db.rollback()
        raise RuntimeError("评估任务不存在")
    row.status = "succeeded"
    row.model = model
    row.result_json = result.model_dump()
    row.duration_ms = duration_ms
    row.cost_est = cost_est
    usage = usage or {}
    row.prompt_tokens = int(usage["prompt_tokens"]) if usage.get("prompt_tokens") is not None else None
    row.completion_tokens = (
        int(usage["completion_tokens"]) if usage.get("completion_tokens") is not None else None
    )
    row.total_tokens = int(usage["total_tokens"]) if usage.get("total_tokens") is not None else None
    row.error = None
    row.updated_at = utcnow()
    db.commit()


def finish_failed(db: Session, task_id: str, error: str) -> None:
    db.execute(
        update(Evaluation)
        .where(Evaluation.id == task_id, Evaluation.status.in_(["queued", "running"]))
        .values(status="failed", error=error, updated_at=utcnow())
    )
    db.commit()


def recover_interrupted() -> int:
    """服务启动时：遗留的 queued/running 任务置 failed（本次中断不扣额度）。"""
    from .db import SessionLocal

    with SessionLocal() as db:
        result = db.execute(
            update(Evaluation)
            .where(Evaluation.status.in_(["queued", "running"]))
            .values(
                status="failed",
                error="服务重启，任务已中断，本次评估不扣额度，请重新提交",
                updated_at=utcnow(),
            )
        )
        db.commit()
        return result.rowcount or 0


def get_evaluation(db: Session, task_id: str) -> Evaluation | None:
    return db.get(Evaluation, task_id)


def evaluation_payload(row: Evaluation) -> dict:
    return {
        "id": row.id,
        "teil": row.teil,
        "provider": row.provider,
        "status": row.status,
        "error": row.error,
        "created_at": as_aware(row.created_at).isoformat(),
        "result": row.result_json if row.status == "succeeded" else None,
    }


def list_history(db: Session, user_id: str, page: int, page_size: int) -> tuple[list[dict], int]:
    base = (
        select(Evaluation)
        .where(
            Evaluation.user_id == user_id,
            Evaluation.status == "succeeded",
            Evaluation.deleted_at.is_(None),
        )
        .order_by(Evaluation.created_at.desc())
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(base.offset((page - 1) * page_size).limit(page_size)).all()
    items = []
    for row in rows:
        result = row.result_json or {}
        items.append(
            {
                "id": row.id,
                "task_text": (row.task_text or "")[:120],
                "teil": row.teil,
                "total_score": result.get("total_score"),
                "max_total_score": result.get("max_total_score"),
                "model": row.model,
                "created_at": as_aware(row.created_at).isoformat(),
            }
        )
    return items, total


def get_history(db: Session, user_id: str, item_id: str) -> Evaluation | None:
    return db.scalar(
        select(Evaluation).where(
            Evaluation.id == item_id,
            Evaluation.user_id == user_id,
            Evaluation.status == "succeeded",
            Evaluation.deleted_at.is_(None),
        )
    )


def history_detail_payload(row: Evaluation) -> dict:
    return {
        "id": row.id,
        "teil": row.teil,
        "provider": row.provider,
        "model": row.model,
        "task_text": row.task_text,
        "essay_text": row.essay_text,
        "result": row.result_json,
        "duration_ms": row.duration_ms,
        "cost_est": row.cost_est,
        "created_at": as_aware(row.created_at).isoformat(),
    }


def delete_history(db: Session, user_id: str, item_id: str) -> bool:
    """软删除：用户侧不可见，后台数据仍保留。"""
    result = db.execute(
        update(Evaluation)
        .where(
            Evaluation.id == item_id,
            Evaluation.user_id == user_id,
            Evaluation.status == "succeeded",
            Evaluation.deleted_at.is_(None),
        )
        .values(deleted_at=utcnow(), updated_at=utcnow())
    )
    db.commit()
    return (result.rowcount or 0) > 0


def _total_score_expr():
    if engine.dialect.name == "sqlite":
        expr = func.json_extract(Evaluation.result_json, "$.total_score")
    else:
        expr = Evaluation.result_json["total_score"].astext
    return func.coalesce(func.cast(expr, Float), 0.0)


def admin_stats(db: Session) -> dict:
    user_count = db.scalar(select(func.count()).select_from(User)) or 0
    eval_total = (
        db.scalar(
            select(func.count())
            .select_from(Evaluation)
            .where(Evaluation.status == "succeeded")
        )
        or 0
    )
    exhausted = (
        db.scalar(
            select(func.count())
            .select_from(Quota)
            .where(Quota.used_free >= Quota.total_free)
        )
        or 0
    )
    avg_score = db.scalar(
        select(func.avg(_total_score_expr())).where(Evaluation.status == "succeeded")
    )
    score_values = db.execute(
        select(_total_score_expr()).where(Evaluation.status == "succeeded")
    ).scalars().all()
    buckets = {"0-19": 0, "20-29": 0, "30-39": 0, "40-49": 0, "50-60": 0}
    for value in score_values:
        v = float(value or 0)
        if v < 20:
            key = "0-19"
        elif v < 30:
            key = "20-29"
        elif v < 40:
            key = "30-39"
        elif v < 50:
            key = "40-49"
        else:
            key = "50-60"
        buckets[key] += 1
    return {
        "user_count": user_count,
        "evaluation_count": eval_total,
        "avg_evaluations_per_user": round(eval_total / user_count, 2) if user_count else 0.0,
        "quota_exhausted_users": exhausted,
        "avg_total_score": round(float(avg_score or 0), 2),
        "score_distribution": [
            {"range": key, "count": buckets[key]}
            for key in ("0-19", "20-29", "30-39", "40-49", "50-60")
        ],
    }


def _date_bounds(
    date_from: str | None, date_to: str | None
) -> tuple[datetime | None, datetime | None]:
    start = end = None
    if date_from:
        start = datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc)
    if date_to:
        end = datetime.fromisoformat(date_to).replace(tzinfo=timezone.utc) + timedelta(days=1)
    return start, end


def _admin_base_query(filters: dict):
    # 后台可见全量记录（含用户软删除），FR-ADMIN-2 / history.md 业务规则
    query = select(Evaluation, User.email).join(User, User.id == Evaluation.user_id)
    email = (filters.get("email") or "").strip()
    if email:
        query = query.where(User.email.ilike(f"%{email}%"))
    if filters.get("teil"):
        query = query.where(Evaluation.teil == filters["teil"])
    if filters.get("model"):
        query = query.where(Evaluation.model == filters["model"])
    score_expr = _total_score_expr()
    if filters.get("min_score") is not None:
        query = query.where(score_expr >= filters["min_score"])
    if filters.get("max_score") is not None:
        query = query.where(score_expr <= filters["max_score"])
    start, end = _date_bounds(filters.get("date_from"), filters.get("date_to"))
    if start:
        query = query.where(Evaluation.created_at >= start)
    if end:
        query = query.where(Evaluation.created_at < end)
    return query.order_by(Evaluation.created_at.desc())


def admin_evaluation_payload(row: Evaluation, email: str) -> dict:
    result = row.result_json or {}
    subscores = "; ".join(
        f"{s.get('dimension')}: {s.get('score')}/{s.get('max_score')}"
        for s in (result.get("subscores") or [])
    )
    return {
        "id": row.id,
        "user_email": mask_email(email),
        "teil": row.teil,
        "status": row.status,
        "model": row.model,
        "task_text": row.task_text,
        "essay_text": row.essay_text,
        "total_score": result.get("total_score"),
        "max_total_score": result.get("max_total_score"),
        "subscores": subscores,
        "duration_ms": row.duration_ms,
        "cost_est": row.cost_est,
        "prompt_tokens": row.prompt_tokens,
        "completion_tokens": row.completion_tokens,
        "total_tokens": row.total_tokens,
        "error": row.error,
        "created_at": as_aware(row.created_at).isoformat(),
    }


def admin_evaluations(
    db: Session, filters: dict, page: int, page_size: int
) -> tuple[list[dict], int]:
    base = _admin_base_query(filters)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(base.offset((page - 1) * page_size).limit(page_size)).all()
    return [admin_evaluation_payload(row, email) for row, email in rows], total


def admin_evaluations_all(db: Session, filters: dict) -> list[dict]:
    rows = db.execute(_admin_base_query(filters)).all()
    return [admin_evaluation_payload(row, email) for row, email in rows]


def create_feedback(
    db: Session, content: str, email: str | None = None, user_id: str | None = None
) -> Feedback:
    row = Feedback(user_id=user_id, email=email, content=content)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def feedback_payload(row: Feedback) -> dict:
    return {
        "id": row.id,
        "email": mask_email(row.email) if row.email else None,
        "content": row.content,
        "created_at": as_aware(row.created_at).isoformat(),
    }


def list_feedbacks(db: Session, page: int, page_size: int) -> tuple[list[dict], int]:
    base = select(Feedback).order_by(Feedback.created_at.desc())
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(base.offset((page - 1) * page_size).limit(page_size)).all()
    return [feedback_payload(row) for row in rows], total


def delete_feedback(db: Session, feedback_id: str) -> bool:
    row = db.get(Feedback, feedback_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True
