"""重复评分稳定性测试：用 data/重复测评作文.txt 连续调用 DeepSeek 3 次，
对比总分、四维分项、总评与逐条错误的稳定性，结果存 data/stability/。

用法：
  1. 在项目根目录 .env 中配置 DEEPSEEK_API_KEY
  2. python scripts/stability_test.py
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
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

from lib.deepseek import evaluate_essay  # noqa: E402

RUNS = 3
DATA_FILE = ROOT / "data" / "重复测评作文.txt"
OUT_DIR = ROOT / "data" / "stability"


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


def _print_result(idx: int, result) -> None:
    print(f"\n=== 第 {idx} 次 ===")
    print(f"总分: {result.total_score}/{result.max_total_score}")
    for sub in result.subscores:
        print(f"  - {sub.dimension}: {sub.score}/{sub.max_score}")
    print(f"总评: {result.overall_comment}")
    print(f"错误条数: {len(result.errors)}")


def _err_key(e) -> tuple:
    return (e.type, (e.original or "").strip(), (e.suggestion or "").strip(), (e.explanation or "").strip())


def summarize(results: list) -> dict:
    scores = [float(r.total_score) for r in results]
    dims = [s.dimension for s in results[0].subscores]
    dim_matrix = {
        d: [
            next((float(s.score) for s in r.subscores if s.dimension == d), float("nan"))
            for r in results
        ]
        for d in dims
    }
    comments = [r.overall_comment for r in results]
    err_seqs = [[_err_key(e) for e in r.errors] for r in results]
    return {
        "scores": scores,
        "dim_matrix": dim_matrix,
        "comments": comments,
        "err_seqs": err_seqs,
        "err_counts": [len(seq) for seq in err_seqs],
    }


async def main() -> int:
    if not DATA_FILE.exists():
        print(f"未找到输入文件: {DATA_FILE}")
        return 1
    task, essay = parse_input_file(DATA_FILE)
    if not essay.strip():
        print("输入文件中未解析到作文")
        return 1
    print(f"输入文件: {DATA_FILE.name}")
    print(f"题目(前60字): {task[:60]}")
    print(f"作文字符数: {len(essay)}")

    if not os.getenv("DEEPSEEK_API_KEY", "").strip():
        print("\n未配置 DEEPSEEK_API_KEY，请在 .env 中设置后重跑。")
        return 0

    results = []
    for i in range(1, RUNS + 1):
        print(f"\n>>> 正在第 {i} 次调用 DeepSeek ...")
        result = await evaluate_essay(task, essay, teil="teil1")
        results.append(result)
        _print_result(i, result)

    print("\n========== 稳定性对比 ==========")
    summary = summarize(results)
    scores = summary["scores"]
    print(f"总分三次: {scores}  波动 = {max(scores) - min(scores)}")
    for dim, vals in summary["dim_matrix"].items():
        spread = max(vals) - min(vals)
        print(f"{dim}: {vals}  波动 = {spread}")
    comments = summary["comments"]
    print(f"总评是否逐字一致: {'是' if len(set(comments)) == 1 else '否'}")
    err_counts = summary["err_counts"]
    print(f"错误条数三次: {err_counts}")
    err_seqs = summary["err_seqs"]
    identical_errs = err_seqs[0] == err_seqs[1] == err_seqs[2]
    print(f"错误列表(类型+原文+建议+原因)是否完全一致: {'是' if identical_errs else '否'}")
    if not identical_errs:
        common = set(err_seqs[0]) & set(err_seqs[1]) & set(err_seqs[2])
        print(f"三次都出现的错误条目数: {len(common)}")

    score_spread = max(scores) - min(scores)
    if score_spread == 0 and all(max(v) - min(v) == 0 for v in summary["dim_matrix"].values()):
        verdict = "总分与四维分项完全一致"
    else:
        verdict = f"总分存在 {score_spread} 分波动（模型温度为 0.2，属正常抽样差异）"
    print(f"\n结论: {verdict}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_file": DATA_FILE.name,
        "task": task,
        "essay_chars": len(essay),
        "runs": RUNS,
    }
    for i, r in enumerate(results, 1):
        (OUT_DIR / f"run_{i}.json").write_text(
            json.dumps(r.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    summary_out = {
        "meta": meta,
        "total_scores": scores,
        "total_spread": score_spread,
        "dimension_scores": summary["dim_matrix"],
        "comments_identical": len(set(comments)) == 1,
        "error_counts": err_counts,
        "errors_identical": identical_errs,
        "verdict": verdict,
    }
    (OUT_DIR / "summary.json").write_text(
        json.dumps(summary_out, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n结果已保存到: {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
