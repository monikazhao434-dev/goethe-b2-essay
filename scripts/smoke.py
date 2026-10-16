"""v2 冒烟自测：不调真实 LLM、不发邮件，用临时 SQLite 验证全链路。

用法：python scripts/smoke.py
覆盖：登录/额度/评估轮询/防重复/历史/导出/软删除/用户隔离/后台。
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_tmp_db = Path(tempfile.gettempdir()) / f"gb2_smoke_{os.getpid()}.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.as_posix()}"
os.environ["MOCK_EVALUATION"] = "1"
os.environ["MOCK_DELAY_SECONDS"] = "1"
os.environ["ADMIN_EMAILS"] = "admin@example.com"
os.environ["ADMIN_PASSWORD"] = "AdminPass1"
os.environ["FREE_QUOTA_TOTAL"] = "2"
os.environ["JWT_SECRET"] = "smoke-secret-0123456789abcdef0123456789abcdef"

from fastapi.testclient import TestClient  # noqa: E402

from app import app  # noqa: E402

passed: list[str] = []
failed: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        passed.append(name)
        print(f"  ok   {name}")
    else:
        failed.append(name)
        print(f" FAIL  {name}  {detail[:200]}")


def login_email(client: TestClient, email: str) -> None:
    resp = client.post("/api/auth/login", json={"email": email})
    assert resp.status_code == 200, resp.text


def login_admin(client: TestClient, email: str = "admin@example.com") -> None:
    resp = client.post(
        "/api/auth/login", json={"email": email, "password": "AdminPass1"}
    )
    assert resp.status_code == 200, resp.text


def wait_task(client: TestClient, task_id: str, timeout: float = 8.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        resp = client.get(f"/api/evaluations/{task_id}")
        body = resp.json()
        if body["status"] in ("succeeded", "failed"):
            return body
        time.sleep(0.1)
    raise TimeoutError(f"task {task_id} 超时")


def main() -> int:
    with TestClient(app) as client:
        check("health", client.get("/api/health").status_code == 200)
        check("未登录访问 /api/me -> 401", client.get("/api/me").status_code == 401)

        # ---- 用户1：登录 + 额度 ----
        login_email(client, "user1@example.com")
        me = client.get("/api/me")
        check("登录即注册", me.status_code == 200 and me.json()["email"] == "user1@example.com")
        check("初始额度 2", me.json()["quota"]["remaining"] == 2, str(me.json()))
        check("非管理员", me.json()["is_admin"] is False)
        # ---- 评估任务（MOCK）----
        payload = {
            "task_text": "Sie schreiben einen Forumsbeitrag zum Thema Alkoholkonsum.",
            "essay_text": "Meiner Meinung nach ist Alkohol gefaehrlich. " * 12,
            "teil": "teil1",
        }
        resp = client.post("/api/evaluations", json=payload)
        check("创建评估任务", resp.status_code == 200, resp.text)
        task_id = resp.json()["task_id"]
        resp2 = client.post("/api/evaluations", json=payload)
        check(
            "并发防重复：复用进行中任务",
            resp2.json().get("existing") is True and resp2.json()["task_id"] == task_id,
            resp2.text,
        )
        body = wait_task(client, task_id)
        check("任务最终成功", body["status"] == "succeeded", str(body)[:200])
        check("结果含四维分项", len(body["result"]["subscores"]) == 4)
        me = client.get("/api/me").json()
        check("成功扣1次额度 -> 剩余1", me["quota"]["remaining"] == 1, str(me["quota"]))

        # ---- 历史（1 条）----
        hist = client.get("/api/history").json()
        check("历史1条", hist["total"] == 1, str(hist))
        hid = hist["items"][0]["id"]
        detail = client.get(f"/api/history/{hid}")
        check("历史详情完整", detail.status_code == 200 and detail.json()["essay_text"])
        exported = client.get(f"/api/history/{hid}/export.txt")
        check("导出txt", exported.status_code == 200 and "评估报告" in exported.text)

        # ---- 第二次评估用尽额度 ----
        payload["teil"] = "teil2"
        resp = client.post("/api/evaluations", json=payload)
        task2 = resp.json()["task_id"]
        check("第二次评估成功", wait_task(client, task2)["status"] == "succeeded")
        me = client.get("/api/me").json()
        check("额度用尽 -> 0", me["quota"]["remaining"] == 0, str(me["quota"]))
        check("历史2条", client.get("/api/history").json()["total"] == 2)
        resp = client.post("/api/evaluations", json=payload)
        check("额度用尽 -> 402", resp.status_code == 402, resp.text)

        # ---- 软删除 ----
        resp = client.delete(f"/api/history/{hid}")
        check("删除记录", resp.status_code == 200)
        hist = client.get("/api/history").json()
        check("删除后历史剩1条", hist["total"] == 1, str(hist))

        # ---- 用户2：数据隔离 ----
        client.post("/api/auth/logout")
        login_email(client, "user2@example.com")
        check("用户2历史为空", client.get("/api/history").json()["total"] == 0)
        check("越权访问他人记录 -> 404", client.get(f"/api/history/{hid}").status_code == 404)
        check("普通用户访问后台 -> 403", client.get("/api/admin/stats").status_code == 403)

        # ---- 管理员 ----
        client.post("/api/auth/logout")
        check(
            "管理员无密码 -> 401",
            client.post("/api/auth/login", json={"email": "admin@example.com"}).status_code == 401,
        )
        login_admin(client)
        me = client.get("/api/me").json()
        check("管理员角色", me["is_admin"] is True)
        stats = client.get("/api/admin/stats")
        check("后台概览", stats.status_code == 200 and stats.json()["user_count"] >= 3, stats.text)
        check("后台含额度耗尽用户", stats.json()["quota_exhausted_users"] >= 1, stats.text)
        admin_list = client.get("/api/admin/evaluations")
        check(
            "后台全量记录含软删除",
            admin_list.status_code == 200 and admin_list.json()["total"] == 2,
            admin_list.text[:300],
        )
        check(
            "后台邮箱脱敏",
            admin_list.json()["items"][0]["user_email"].count("*") == 3,
            str(admin_list.json()["items"][0]),
        )
        check(
            "后台含token消耗",
            admin_list.json()["items"][0].get("prompt_tokens") is not None
            and admin_list.json()["items"][0].get("total_tokens") is not None,
            str(admin_list.json()["items"][0]),
        )
        csv_resp = client.get("/api/admin/evaluations/export.csv")
        check(
            "后台CSV导出",
            csv_resp.status_code == 200
            and "记录ID" in csv_resp.text
            and "text/csv" in csv_resp.headers.get("content-type", ""),
            csv_resp.text[:200],
        )
        filtered = client.get("/api/admin/evaluations", params={"teil": "teil2"})
        check("后台按题型筛选", filtered.status_code == 200 and filtered.json()["total"] == 1)

        # ---- 意见反馈 ----
        anon = TestClient(app)
        resp = anon.post(
            "/api/feedback",
            json={"content": "匿名反馈：希望能支持 PDF 上传", "email": "anon@example.com"},
        )
        check("匿名提交反馈", resp.status_code == 200, resp.text)
        fb = client.get("/api/admin/feedbacks")
        check("后台查看反馈", fb.status_code == 200 and fb.json()["total"] >= 1, fb.text)
        fid = fb.json()["items"][0]["id"]
        check("删除反馈", client.delete(f"/api/admin/feedbacks/{fid}").status_code == 200)

    if _tmp_db.exists():
        from lib.db import engine

        engine.dispose()
        _tmp_db.unlink()
    print(f"\n通过 {len(passed)} 项，失败 {len(failed)} 项")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
