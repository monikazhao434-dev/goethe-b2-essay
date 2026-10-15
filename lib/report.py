"""把评分结果格式化为可读纯文本（供导出）。"""

from __future__ import annotations

TYPE_LABELS = {
    "grammar": "语法",
    "vocabulary": "词汇",
    "structure": "结构/句法",
    "content": "内容",
    "register": "语域",
    "pragmatics": "语用/自然度",
    "other": "其他",
}


def format_readable_report(
    result: dict,
    task_text: str = "",
    essay_text: str = "",
) -> str:
    lines: list[str] = []
    meta = result.get("meta") or {}
    lines.append("歌德 B2 作文评估报告")
    lines.append("=" * 40)
    lines.append(f"考试级别：{meta.get('exam_level', 'Goethe B2')}")
    lines.append(f"模型：{meta.get('model', '')}")
    lines.append(f"评分时间：{meta.get('scored_at', '')}")
    if meta.get("task_title"):
        lines.append(f"题目标题：{meta.get('task_title')}")
    lines.append("")
    lines.append(
        f"总分：{result.get('total_score', '')} / {result.get('max_total_score', '')}"
    )
    lines.append("")
    lines.append("【分项得分】")
    for s in result.get("subscores") or []:
        lines.append(
            f"- {s.get('dimension')}：{s.get('score')}/{s.get('max_score')}"
        )
        if s.get("comment"):
            lines.append(f"  说明：{s.get('comment')}")
    lines.append("")
    lines.append("【总评】")
    lines.append(result.get("overall_comment") or "（无）")
    lines.append("")
    lines.append("【改写示例（德语）】")
    lines.append(result.get("rewrite_example") or "（无）")
    lines.append("")
    lines.append("【问题与修改建议】（按行文顺序）")
    errors = result.get("errors") or []
    if not errors:
        lines.append("（无明显逐条问题）")
    else:
        for i, e in enumerate(errors, 1):
            label = TYPE_LABELS.get(e.get("type"), e.get("type") or "其他")
            lines.append(f"{i}. [{label}]")
            lines.append(f"   原文：{e.get('original', '')}")
            lines.append(f"   建议：{e.get('suggestion', '')}")
            lines.append(f"   说明：{e.get('explanation', '')}")
    if task_text.strip():
        lines.append("")
        lines.append("【写作题目】")
        lines.append(task_text.strip())
    if essay_text.strip():
        lines.append("")
        lines.append("【原文作文】")
        lines.append(essay_text.strip())
    lines.append("")
    lines.append("（本报告为练习参考，非官方成绩。）")
    return "\n".join(lines)
