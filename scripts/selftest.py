"""用附件B（Word）样文自测。优先读 docs/RAG/appendix-b-samples.md，否则读 docs/RAG/附件B*.docx。

用法：
  1. 在项目根目录创建 .env，写入 DEEPSEEK_API_KEY=sk-xxx
  2. python scripts/selftest.py
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# 控制台若为 GBK，打印德语变音（ä/ö/ü/ß）会抛 UnicodeEncodeError；
# 改为替换字符，避免自测在打印环节中断。
for _stream in (sys.stdout, sys.stderr):
    if _stream and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(errors="replace")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from lib.schema import EvaluationResult  # noqa: E402

DOCS = ROOT / "docs"


def load_samples_from_docx() -> list[dict]:
    try:
        from docx import Document
    except ImportError:
        return []

    paths = list((DOCS / "RAG").glob("附件B*.docx"))
    if not paths:
        return []
    # 跳过 Word 临时锁文件
    paths = [p for p in paths if not p.name.startswith("~$")]
    if not paths:
        return []

    doc = Document(paths[0])
    paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    text = "\n\n".join(paras)

    # 粗解析标题块
    blocks = re.split(r"【(Teil\s*[12]\s*范文\d[^\]]*)】", text)
    samples: list[dict] = []
    # blocks: [preamble, title1, body1, title2, body2, ...]
    for i in range(1, len(blocks), 2):
        title = blocks[i].strip()
        body = blocks[i + 1] if i + 1 < len(blocks) else ""
        # 取「原文」后到「评分表」前；若无标记则取整段里较长德文
        m = re.search(r"原文[^\n]*\n+(.+?)(?:\n评分表|\n【|$)", body, re.DOTALL)
        essay = (m.group(1) if m else body).strip()
        essay = re.sub(r"\n?\(\d+\s*Wörter\)\s*$", "", essay).strip()
        # 去掉明显的中文说明行
        lines = []
        for line in essay.splitlines():
            if re.match(r"^(原文|评分|参考|预期)", line.strip()):
                continue
            if re.match(r"^[A-Z]{1,3}(,|$)", line.strip()) and len(line.strip()) < 12:
                continue  # 跳过 GR,A,Z 之类标记行
            lines.append(line)
        essay = "\n".join(lines).strip()
        if len(essay) < 40:
            continue
        teil = "teil2" if "Teil 2" in title or "Teil2" in title else "teil1"
        samples.append({"title": title, "essay": essay, "teil": teil})
    return samples


def load_samples_from_md() -> list[dict]:
    md = (DOCS / "RAG" / "appendix-b-samples.md").read_text(encoding="utf-8")
    samples = []
    for m in re.finditer(
        r"## (Teil\s*[12]\s*范文\d[^\n]*)\n+.*?```\n(.+?)\n```",
        md,
        re.DOTALL,
    ):
        title = m.group(1).strip()
        essay = m.group(2).strip()
        teil = "teil2" if "Teil 2" in title else "teil1"
        samples.append({"title": title, "essay": essay, "teil": teil})
    return samples


TASKS = {
    "teil1": (
        "Sie schreiben einen Forumsbeitrag zum Thema Alkoholkonsum bei Jugendlichen. "
        "Äußern Sie Ihre Meinung zum freien Zugang zu Alkohol. Nennen Sie Gründe für den "
        "Alkoholkonsum. Machen Sie Vorschläge/Maßnahmen. Nennen Sie Nachteile/Gefahren. "
        "Schreiben Sie mindestens 150 Wörter."
    ),
    "teil2": (
        "Sie arbeiten in einer Firma. Eine Kollegin nimmt Erziehungsurlaub und Ihr Chef "
        "möchte, dass Sie zusätzliche Arbeit übernehmen. Schreiben Sie eine Nachricht an "
        "Herrn Ackermann: Erklären Sie die Situation, beschreiben Sie Ihre derzeitigen "
        "Aufgaben, machen Sie einen Vorschlag, bitten Sie höflich um Verständnis. "
        "Schreiben Sie mindestens 100 Wörter."
    ),
}


def offline_schema_check(samples: list[dict]) -> None:
    print("--- 离线：样文解析 + JSON Schema ---")
    assert len(samples) >= 3, f"样文过少: {len(samples)}"
    now = datetime.now(timezone.utc).isoformat()
    raw = {
        "total_score": 45.5,
        "max_total_score": 60,
        "subscores": [
            {"dimension": "Aufgaben-erfüllung（任务完成）", "score": 10.5, "max_score": 14, "comment": "t"},
            {"dimension": "Kohärenz（连贯性）", "score": 7, "max_score": 14, "comment": "t"},
            {"dimension": "Wortschatz（词汇）", "score": 16, "max_score": 16, "comment": "t"},
            {"dimension": "Strukturen（语法结构）", "score": 12, "max_score": 16, "comment": "t"},
        ],
        "overall_comment": "中等",
        "rewrite_example": "Beispiel.",
        "errors": [
            {
                "type": "grammar",
                "original": "x",
                "suggestion": "y",
                "explanation": "z",
            }
        ],
        "meta": {
            "exam_level": "Goethe B2",
            "task_title": "t",
            "model": "fixture",
            "scored_at": now,
        },
    }
    EvaluationResult.model_validate(raw)
    for s in samples:
        print(f"  OK parse: {s['title'][:40]} ({s['teil']}, {len(s['essay'])} chars)")
    print("离线通过。")


async def live_check(samples: list[dict]) -> None:
    from lib.deepseek import evaluate_essay

    print("\n--- 在线：DeepSeek 按附件A实评 ---")
    out_dir = ROOT / "data" / "selftest"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 各等级抽一篇，避免一次打满 6 次太慢；仍覆盖 Teil1/Teil2
    pick = []
    for key in ("不及格", "中等", "优秀"):
        for s in samples:
            if key in s["title"] and s not in pick:
                pick.append(s)
                break
    if len(pick) < 3:
        pick = samples[:3]

    for s in pick:
        task = TASKS[s["teil"]]
        print(f"\n=== {s['title']} ===")
        try:
            result = await evaluate_essay(task, s["essay"], teil=s["teil"])
            safe = re.sub(r"[^\w\u4e00-\u9fff]+", "_", s["title"])[:40]
            path = out_dir / f"live_{safe}.json"
            path.write_text(
                json.dumps(result.model_dump(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print(f"总分: {result.total_score}/{result.max_total_score}")
            for sub in result.subscores:
                print(f"  - {sub.dimension}: {sub.score}/{sub.max_score}")
            print(f"已保存: {path}")
        except Exception as exc:
            print(f"  失败：{type(exc).__name__}: {exc}")
            continue


async def main() -> int:
    # 优先用已从 Word 同步的 md（结构稳定）；docx 作补充
    samples = load_samples_from_md() or load_samples_from_docx()
    if not samples:
        print("未找到附件B样文")
        return 1
    print(f"载入样文 {len(samples)} 篇")
    offline_schema_check(samples)

    if not os.getenv("DEEPSEEK_API_KEY", "").strip():
        print("\n未配置 DEEPSEEK_API_KEY，跳过在线实评。")
        print("请在项目根目录创建 .env（见 README），然后重跑。")
        return 0

    await live_check(samples)
    print("\n自测完成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
