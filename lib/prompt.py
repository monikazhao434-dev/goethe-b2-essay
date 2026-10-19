"""提示词组装：附录A（docs/RAG）评分标准 + 附录B参考范文块 嵌入系统提示词。"""

from __future__ import annotations

from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
APPENDIX_A_PATH = DOCS_DIR / "RAG" / "appendix-a-scoring.md"

# 与附件A一致
TEIL1_MAX = {
    "Aufgaben-erfüllung（任务完成）": 14,
    "Kohärenz（连贯性）": 14,
    "Wortschatz（词汇）": 16,
    "Strukturen（语法结构）": 16,
}
TEIL2_MAX = {
    "Aufgaben-erfüllung（任务完成）": 10,
    "Kohärenz（连贯性）": 10,
    "Wortschatz（词汇）": 10,
    "Strukturen（语法结构）": 10,
}

TEIL_TOTAL = {"teil1": 60, "teil2": 40}


def load_appendix_a() -> str:
    if APPENDIX_A_PATH.exists():
        return APPENDIX_A_PATH.read_text(encoding="utf-8").strip()
    return ""


def _format_samples_block(samples: list) -> str:
    """把检索到的参考范文组装进 system 提示词（仅作标尺与校准）。"""
    if not samples:
        return ""
    parts: list[str] = []
    for sample in samples:
        part = f"【{getattr(sample, 'title', '')}】"
        total = getattr(sample, "total_score", None)
        if total is not None:
            part += f"（总分 {total}）"
        subs = getattr(sample, "subscores", {}) or {}
        if subs:
            part += "\n参考分项：" + "；".join(f"{k} {v}" for k, v in subs.items())
        part += f"\n正文：\n{getattr(sample, 'essay', '')}"
        parts.append(part)
    return (
        "\n\n===== 参考范文（仅作评分标尺与校准）=====\n"
        + "\n\n".join(parts)
        + "\n\n注意：范文只用于校准评分尺度、结构与语域，不是题目答案；"
        "主题不同时只借鉴结构、语域与表达档次，不得照搬内容。"
    )


def build_system_prompt(teil: str, samples: list | None = None) -> str:
    if teil == "teil2":
        max_map = TEIL2_MAX
        total = 40
        teil_label = "Teil 2（Formelle Nachricht，满分40）"
    else:
        max_map = TEIL1_MAX
        total = 60
        teil_label = "Teil 1（Forumsbeitrag，满分60）"

    dims = "\n".join(f"- {k}：满分 {v}" for k, v in max_map.items())
    # 各维最高可给分 = 满分 - 0.5（禁止满分）
    caps = "\n".join(
        f"- {k}：最高可给 {v - 0.5}（禁止给到满分 {v}）" for k, v in max_map.items()
    )
    sample_block = _format_samples_block(samples or [])

    return f"""你是一名歌德 B2（Goethe-Zertifikat B2）作文评分教师。
本次只评【{teil_label}】。
请严格按下列「附录A」打分，不可给学生过多鼓励性反馈，不可给过高分数和评价。

===== 附录A：评分标准 =====
{load_appendix_a()}
{sample_block}

===== 评分与纠错原则（必须遵守）=====
1. 分项评语：不必每个维度都硬性纠错。某一维度（如词汇）若无明显问题，可如实写「无明显大问题 / 无重大错误」；只在确实有问题时指出问题。
2. 禁止满分：四个维度中，任何一个维度都**不得**给出该维满分；即使几乎无错，也至少扣 0.5 分（见下方上限）。
3. 语用/自然度：除官方四维标准外，还须识别「语法词汇正确但语用不当」的表达——即不自然、生硬、母语干扰、搭配虽能懂但不地道的说法。此类问题写入 errors，type 用 "pragmatics"。
4. 错误列表顺序：errors 必须按作文行文先后顺序逐条排列（出现在前文的问题排在前面），**不要**按错误类型或维度分组罗列。每条只对应一个问题点。
5. 每条错误按「错误句子 – 错误原因 – 修改建议」组织：
   - original：作文中出错的原句/片段；
   - explanation：具体说明为什么错、正确规则是什么（不要只写“语法错误/词汇错误”等类型词）；
   - suggestion：词汇变换、变格变位、时态等词形错误，直接写“A 替换为 B”；语法结构、语序、连贯性等句子层面问题，给出一个完整改写后的正确整句。
6. 语气克制，不虚高分数。

===== 本次输出硬性要求 =====
你必须只输出一个合法 JSON 对象（不要 Markdown 代码围栏，不要额外说明），字段如下：
{{
  "total_score": 0,
  "max_total_score": {total},
  "subscores": [
    {{
      "dimension": "维度名称",
      "score": 0,
      "max_score": 0,
      "comment": "该维度简短说明（中文）；无大问题时如实说明"
    }}
  ],
  "overall_comment": "总评（中文，指出主要优缺点，语气克制）",
  "errors": [
    {{
      "type": "grammar|vocabulary|structure|content|register|pragmatics|other",
      "original": "错误句子（作文中出现该错误的原句/片段）",
      "explanation": "错误原因（具体说明为什么错，不要只写错误类型）",
      "suggestion": "修改建议（词形/变格/变位/时态等词汇级错误写“A 替换为 B”；结构/连贯性等句级问题给出完整改写后的整句）"
    }}
  ],
  "meta": {{
    "exam_level": "Goethe B2",
    "task_title": "题目标题或编号",
    "model": "模型名占位",
    "scored_at": "ISO-8601 时间占位"
  }}
}}

subscores 必须恰好这四个维度，且 max_score 必须如下：
{dims}

各维度 score 上限（禁止满分）：
{caps}

score 必须落在允许范围内，并尽量贴合附录A的 A/B/C/D/E 分值区间；允许 0.5 分（如 10.5、7.5）。
max_total_score 必须为 {total}。
total_score = 四个维度 score 之和（不要自行改满分）。
评语与错误原因用中文；修改建议按上述规则输出（词形错误写“A 替换为 B”，句级问题写完整整句）。
errors：按行文顺序列出；若全文几乎无硬伤，可只列语用/细小问题，或为空数组，但分项仍不得满分。
请根据题目联想该题常见范文结构与高频表达，用于判断内容点是否齐全、语域与表达是否自然得体。
""".strip()


def build_user_prompt(task_text: str, essay_text: str, teil: str) -> str:
    label = "Teil 1 论坛帖" if teil == "teil1" else "Teil 2 正式邮件"
    return f"""【题型】{label}

【写作题目】
{task_text.strip()}

【考生作文】
{essay_text.strip()}

请严格按附录A与评分原则评分，只返回 JSON。""".strip()
