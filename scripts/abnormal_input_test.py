"""异常输入测评：空白输入 + 中英文夹杂（非德语）作文。

1. 空白输入：通过 FastAPI TestClient（MOCK 模式，不调真实 LLM）验证接口在
   题目/作文为空或纯空格时返回 400，并且不消耗额度、不进入评估流程。
2. 中英文夹杂：用 data/异常输入测试.txt 真实调用 DeepSeek，观察它如何评分与纠错。

用法：python scripts/abnormal_input_test.py
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 控制台若为 GBK，打印德语变音会抛 UnicodeEncodeError；改为替换字符，避免中断。
for _stream in (sys.stdout, sys.stderr):
    if _stream and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(errors="replace")
        except Exception:
            pass

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

MIXED_FILE = ROOT / "data" / "异常输入测试.txt"
OUT_DIR = ROOT / "data" / "abnormal"


def parse_input_file(path: Path) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    task = ""
    essay = ""
    m = re.search(r"题目要求[:：]\s*(.+)", text)
    if m:
        task = m.group(1).strip()
    m = re.search(r"作文[:：]\s*(.+)", text, re.DOTALL)
    if m:
        essay = m.group(1).strip()
    return task, essay


def run_blank_input_checks() -> None:
    """在隔离的临时 SQLite + MOCK 模式下验证空白输入的接口行为。"""
    _tmp_db = Path(tempfile.gettempdir()) / f"gb2_abnormal_{os.getpid()}.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.as_posix()}"
    os.environ["MOCK_EVALUATION"] = "1"
    os.environ["MOCK_DELAY_SECONDS"] = "0"
    os.environ["ADMIN_EMAILS"] = "admin@example.com"
    os.environ["ADMIN_PASSWORD"] = "AdminPass1"
    os.environ["FREE_QUOTA_TOTAL"] = "10"
    os.environ["JWT_SECRET"] = "abnormal-secret-0123456789abcdef0123456789abcdef"

    from fastapi.testclient import TestClient  # noqa: E402
    from app import app  # noqa: E402

    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"email": "abnormal@example.com"})
        assert login.status_code == 200, login.text

        print("\n--- 空白输入（接口层，不调真实 LLM） ---")
        cases = [
            ("题目为空", "", "Dies ist ein normaler Satz."),
            ("作文为空", "Schreiben Sie einen Forumsbeitrag.", ""),
            ("题目为纯空格", "   ", "Dies ist ein normaler Satz."),
            ("作文为纯空格", "Schreiben Sie einen Forumsbeitrag.", "   "),
        ]
        for name, task, essay in cases:
            resp = client.post(
                "/api/evaluations",
                json={"teil": "teil1", "task_text": task, "essay_text": essay},
            )
            # 空字符串在 pydantic 层被拦（422），纯空格在应用层被拦（400），都属于未进入评估。
            ok = resp.status_code in (400, 422)
            print(f"  {'ok  ' if ok else 'FAIL'} {name} -> HTTP {resp.status_code} {resp.text[:80]}")

        me = client.get("/api/me").json()
        remaining = me["quota"]["remaining"]
        used = me["quota"]["used_free"]
        print(f"  空白输入后额度: 已用 {used} / 剩余 {remaining}")
        print(f"  {'ok  ' if used == 0 else 'FAIL'} 空白输入未消耗额度")

        control = client.post(
            "/api/evaluations",
            json={"teil": "teil1", "task_text": "Schreiben Sie einen Beitrag.", "essay_text": "Dies ist ein normaler Satz."},
        )
        print(f"  {'ok  ' if control.status_code == 200 else 'FAIL'} 对照（正常输入） -> HTTP {control.status_code}")


async def run_mixed_input_check() -> int:
    from lib.deepseek import evaluate_essay  # noqa: E402

    if not MIXED_FILE.exists():
        print(f"未找到输入文件: {MIXED_FILE}")
        return 1
    task, essay = parse_input_file(MIXED_FILE)
    print(f"\n--- 中英文夹杂输入（真实调用 DeepSeek） ---")
    print(f"输入文件: {MIXED_FILE.name}  作文字符数: {len(essay)}")
    if not os.getenv("DEEPSEEK_API_KEY", "").strip():
        print("未配置 DEEPSEEK_API_KEY，跳过真实评分。")
        return 0

    result = await evaluate_essay(task, essay, teil="teil1")
    print(f"总分: {result.total_score}/{result.max_total_score}")
    for sub in result.subscores:
        print(f"  - {sub.dimension}: {sub.score}/{sub.max_score}  {sub.comment}")
    print(f"总评: {result.overall_comment}")
    print(f"逐条错误({len(result.errors)} 条):")
    for i, e in enumerate(result.errors, 1):
        print(f"  {i}. [{e.type}] 错误句子: {e.original}")
        print(f"     错误原因: {e.explanation}")
        print(f"     修改建议: {e.suggestion}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_file": MIXED_FILE.name,
        "result": result.model_dump(),
    }
    (OUT_DIR / "mixed_result.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n结果已保存到: {OUT_DIR / 'mixed_result.json'}")
    return 0


async def main() -> int:
    run_blank_input_checks()
    return await run_mixed_input_check()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
