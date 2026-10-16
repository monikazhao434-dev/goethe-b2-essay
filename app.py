"""歌德 B2 作文智能评估平台（v2 多用户版）FastAPI 入口。

接口契约见 docs/PRD/api.md（api工作流.md）：
登录/额度/评估任务轮询/历史/导出/后台，均需登录；后台需管理员角色。
"""
from __future__ import annotations

import csv
import io
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from lib import config, store, tasks
from lib.auth import (
    authenticate_user,
    clear_session_cookie,
    create_token,
    get_admin_user,
    get_current_user,
    get_optional_user,
    mask_email,
    register_user,
    set_session_cookie,
)
from lib.db import User, get_db, init_db
from lib.report import format_readable_report
from lib.schema import (
    CreateEvaluationRequest,
    FeedbackCreateRequest,
    LoginRequest,
    RegisterRequest,
)

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
FRONTEND_DIST = ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    recovered = tasks.recover_interrupted()
    if recovered:
        print(f"[startup] 恢复 {recovered} 个中断的评估任务为 failed")
    yield


app = FastAPI(title="歌德 B2 作文智能评估", version="2.0.0", lifespan=lifespan)


@app.get("/api/health")
def health():
    return {"ok": True, "service": "goethe-b2-essay", "version": "2.0.0"}


def me_payload(user: User, db: Session) -> dict:
    return {
        "email": user.email,
        "masked_email": mask_email(user.email),
        "is_admin": user.email.lower() in config.ADMIN_EMAILS,
        "quota": store.quota_payload(db, user.id),
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


# ---------- 认证（邮箱 + 密码） ----------


@app.post("/api/auth/register")
def api_register(
    body: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user = register_user(db, body.email, body.password)
    set_session_cookie(response, create_token(user.id))
    return me_payload(user, db)


@app.post("/api/auth/login")
def api_login(
    body: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user = authenticate_user(db, body.email, body.password)
    set_session_cookie(response, create_token(user.id))
    return me_payload(user, db)


@app.post("/api/auth/logout")
def api_logout(response: Response, _: User = Depends(get_current_user)):
    clear_session_cookie(response)
    return {"ok": True}


@app.get("/api/me")
def api_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return me_payload(user, db)


# ---------- 意见反馈（评论区） ----------


@app.post("/api/feedback")
def api_create_feedback(
    body: FeedbackCreateRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    store.create_feedback(
        db,
        content=body.content,
        email=body.email,
        user_id=user.id if user else None,
    )
    return {"ok": True}


# ---------- 评估（流程 B） ----------


@app.post("/api/evaluations")
async def api_create_evaluation(
    body: CreateEvaluationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task_text = body.task_text.strip()
    essay_text = body.essay_text.strip()
    if not task_text or not essay_text:
        raise HTTPException(400, "题目与作文不能为空")
    if body.teil not in ("teil1", "teil2"):
        raise HTTPException(400, "题型无效")

    try:
        row, existed = store.submit_evaluation(
            db, user.id, body.teil, task_text, essay_text
        )
    except store.QuotaExceeded as exc:
        raise HTTPException(402, str(exc)) from exc
    if existed:
        return {"task_id": row.id, "status": row.status, "existing": True}
    tasks.enqueue(row.id)
    return {"task_id": row.id, "status": row.status, "existing": False}


@app.get("/api/evaluations/{task_id}")
def api_get_evaluation(
    task_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = store.get_evaluation(db, task_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "任务不存在")
    return store.evaluation_payload(row)


# ---------- 历史（流程 C） ----------


@app.get("/api/history")
def api_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(config.DEFAULT_PAGE_SIZE, ge=1, le=config.MAX_PAGE_SIZE),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total = store.list_history(db, user.id, page, page_size)
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@app.get("/api/history/{item_id}/export.txt")
def api_history_export(
    item_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = store.get_history(db, user.id, item_id)
    if item is None:
        raise HTTPException(404, "记录不存在")
    text = format_readable_report(
        item.result_json or {},
        task_text=item.task_text,
        essay_text=item.essay_text,
    )
    return PlainTextResponse(
        text,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="report-{item_id[:8]}.txt"'},
    )


@app.get("/api/history/{item_id}")
def api_history_item(
    item_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = store.get_history(db, user.id, item_id)
    if item is None:
        raise HTTPException(404, "记录不存在")
    return store.history_detail_payload(item)


@app.delete("/api/history/{item_id}")
def api_history_delete(
    item_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not store.delete_history(db, user.id, item_id):
        raise HTTPException(404, "记录不存在")
    return {"ok": True}


# ---------- 后台（流程 D） ----------


@app.get("/api/admin/stats")
def api_admin_stats(
    _: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    return store.admin_stats(db)


@app.get("/api/admin/feedbacks")
def api_admin_feedbacks(
    page: int = Query(1, ge=1),
    page_size: int = Query(config.DEFAULT_PAGE_SIZE, ge=1, le=config.MAX_PAGE_SIZE),
    _: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    items, total = store.list_feedbacks(db, page, page_size)
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@app.delete("/api/admin/feedbacks/{feedback_id}")
def api_admin_feedback_delete(
    feedback_id: str,
    _: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    if not store.delete_feedback(db, feedback_id):
        raise HTTPException(404, "反馈不存在")
    return {"ok": True}


@app.get("/api/admin/evaluations")
def api_admin_evaluations(
    email: str = "",
    teil: str = "",
    model: str = "",
    min_score: float | None = Query(None),
    max_score: float | None = Query(None),
    date_from: str = "",
    date_to: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(config.DEFAULT_PAGE_SIZE, ge=1, le=config.MAX_PAGE_SIZE),
    _: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    filters = {
        "email": email,
        "teil": teil,
        "model": model,
        "min_score": min_score,
        "max_score": max_score,
        "date_from": date_from or None,
        "date_to": date_to or None,
    }
    items, total = store.admin_evaluations(db, filters, page, page_size)
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@app.get("/api/admin/evaluations/export.csv")
def api_admin_export_csv(
    email: str = "",
    teil: str = "",
    model: str = "",
    min_score: float | None = Query(None),
    max_score: float | None = Query(None),
    date_from: str = "",
    date_to: str = "",
    _: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    filters = {
        "email": email,
        "teil": teil,
        "model": model,
        "min_score": min_score,
        "max_score": max_score,
        "date_from": date_from or None,
        "date_to": date_to or None,
    }
    rows = store.admin_evaluations_all(db, filters)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "记录ID",
            "用户邮箱(脱敏)",
            "题型",
            "状态",
            "模型",
            "题目",
            "作文",
            "总分",
            "满分",
            "四维分项",
            "创建时间",
            "耗时(ms)",
            "输入Token",
            "输出Token",
            "总Token",
            "成本估算",
            "错误信息",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row["id"],
                row["user_email"],
                row["teil"],
                row["status"],
                row["model"] or "",
                row["task_text"],
                row["essay_text"],
                row["total_score"],
                row["max_total_score"],
                row["subscores"],
                row["created_at"],
                row["duration_ms"],
                row["prompt_tokens"],
                row["completion_tokens"],
                row["total_tokens"],
                row["cost_est"],
                row["error"] or "",
            ]
        )
    content = "\ufeff" + buf.getvalue()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="evaluations_export.csv"'},
    )


# 前端托管：优先 React 构建产物（单域名、无 CORS），未构建则回退旧 static 页面。
# 必须放在所有 API 路由之后注册，避免抢占 /api 路径。
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
else:
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")
