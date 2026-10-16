"""RAG 知识库：附录A评分标准全文注入 + 附录B范文 BM25 检索。

与 docs/RAG/rag-design.md 对齐：
- 附录A（docs/RAG/appendix-a-scoring.md）：整块 rubric，缓存全文、不检索，缺失则阻断。
- 附录B（docs/RAG/appendix-b-samples.md）：每篇一个主 chunk，按 teil 硬过滤，
  以 task_text 做 BM25 排序取 top-3（优先覆盖 不及格/中等/优秀 三档）。
- 兜底：检索为空时返回该 teil 全部范文；某档缺失时以其他档补齐。
- 检索失败不算评估失败：降级为仅注入附录A。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from .prompt import build_system_prompt, build_user_prompt

ROOT = Path(__file__).resolve().parent.parent
RAG_DIR = ROOT / "docs" / "RAG"
APPENDIX_A_MD = RAG_DIR / "appendix-a-scoring.md"
APPENDIX_B_MD = RAG_DIR / "appendix-b-samples.md"
APPENDIX_A_XLSX = RAG_DIR / "附件A   B2写作评分标准.xlsx"
APPENDIX_B_DOCX = RAG_DIR / "附件B 作文范文.docx"


class RubricError(Exception):
    """附录A（评分标准）缺失——评分硬底，阻断评估。"""


_TOKEN_RE = re.compile(r"[a-zA-ZäöüßÄÖÜ]+", re.UNICODE)
_LEVELS = ("不及格", "中等", "优秀")

DIMENSION_ORDER = (
    "Aufgaben-erfüllung（任务完成）",
    "Kohärenz（连贯性）",
    "Wortschatz（词汇）",
    "Strukturen（语法结构）",
)


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


@dataclass
class SampleChunk:
    doc_id: str
    teil: str
    level: str
    title: str
    essay: str
    total_score: float | None = None
    subscores: dict[str, float] = field(default_factory=dict)
    source_file: str = ""
    tokens: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.tokens:
            self.tokens = tokenize(self.essay)


def _detect_level(text: str) -> str:
    for level in _LEVELS:
        if level in text:
            return level
    return "中等"


def _dimension_for_name(name: str) -> str | None:
    low = name.lower()
    if low.startswith("aufgaben"):
        return DIMENSION_ORDER[0]
    if low.startswith("koh") or low.startswith("kohärenz"):
        return DIMENSION_ORDER[1]
    if low.startswith("wort"):
        return DIMENSION_ORDER[2]
    if low.startswith("struk"):
        return DIMENSION_ORDER[3]
    return None


def _parse_scores_line(line: str) -> dict[str, float]:
    """解析「参考分项」行：命名形式或 4 个纯数字形式。"""
    subs: dict[str, float] = {}
    if any(key in line.lower() for key in ("aufgaben", "kohärenz", "wortschatz", "strukturen")):
        for part in re.split(r"[·;,,，]|\s+\+\s+", line):
            m = re.search(
                r"(aufgaben[\w-]*|kohärenz[\w-]*|wortschatz[\w-]*|strukturen[\w-]*)\s*[:：]?\s*(\d+(?:\.\d+)?)",
                part,
                re.IGNORECASE,
            )
            if not m:
                continue
            dim = _dimension_for_name(m.group(1))
            if dim:
                subs[dim] = float(m.group(2))
        return subs
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", line)]
    if len(nums) == 4:
        return dict(zip(DIMENSION_ORDER, nums))
    return {}


def parse_samples_md() -> list[SampleChunk]:
    if not APPENDIX_B_MD.exists():
        return []
    text = APPENDIX_B_MD.read_text(encoding="utf-8")
    chunks: list[SampleChunk] = []
    for block in re.split(r"\n(?=## )", text):
        header, _, body = block.partition("\n")
        header = header.lstrip("#").strip()
        m = re.match(r"^Teil\s*([12])\s*范文\s*(\d+)\s*[–—-]?\s*(.*)$", header)
        if not m:
            continue
        teil_no, seq, rest = m.group(1), m.group(2), m.group(3)
        teil = "teil2" if teil_no == "2" else "teil1"
        level = _detect_level(rest + "\n" + body[:120])
        essay = ""
        fence = re.search(r"```\s*\n(.*?)```", body, re.DOTALL)
        if fence:
            essay = fence.group(1).strip()
        if len(essay) < 40:
            continue
        score_m = re.search(r"[（(](\d+(?:\.\d+)?)\s*/\s*(\d+)[)）]", rest)
        title_score = float(score_m.group(1)) if score_m else None
        subs: dict[str, float] = {}
        score_line = re.search(r"参考分项\s*[:：]\s*(.*)", body)
        if score_line:
            subs = _parse_scores_line(score_line.group(1))
        total = title_score
        if total is None and len(subs) == 4:
            total = round(sum(subs.values()), 1)
        chunks.append(
            SampleChunk(
                doc_id=f"md-teil{teil_no}-{seq}",
                teil=teil,
                level=level,
                title=f"Teil {teil_no} 范文{seq} – {level}",
                essay=essay,
                total_score=total,
                subscores=subs,
                source_file=APPENDIX_B_MD.name,
            )
        )
    return chunks


def parse_samples_docx() -> list[SampleChunk]:
    """源 docx 兜底解析（粗粒度，无分项）。"""
    try:
        from docx import Document
    except ImportError:
        return []
    if not APPENDIX_B_DOCX.exists():
        return []
    doc = Document(str(APPENDIX_B_DOCX))
    paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    text = "\n".join(paras)
    blocks = re.split(r"【(Teil\s*[12]\s*范文\s*\d[^\]]*)】", text)
    chunks: list[SampleChunk] = []
    for i in range(1, len(blocks), 2):
        title = blocks[i].strip()
        body = blocks[i + 1] if i + 1 < len(blocks) else ""
        m = re.search(r"原文\s*[:：]?\s*\n+(.+?)(?:\n+\s*评分表|\n+\s*【|$)", body, re.DOTALL)
        essay = (m.group(1) if m else body).strip()
        essay = re.sub(r"\n?\(\d+\s*Wörter\)\s*$", "", essay).strip()
        lines = []
        for line in essay.splitlines():
            if re.match(r"^(原文|评分|参考|预期)", line.strip()):
                continue
            if re.match(r"^[A-Z]{1,3}(,|$)", line.strip()) and len(line.strip()) < 12:
                continue
            lines.append(line)
        essay = "\n".join(lines).strip()
        if len(essay) < 40:
            continue
        teil = "teil2" if "Teil 2" in title or "Teil2" in title else "teil1"
        score_m = re.search(r"[（(](\d+(?:\.\d+)?)\s*/\s*(\d+)[)）]", title)
        chunks.append(
            SampleChunk(
                doc_id=f"docx-{i}",
                teil=teil,
                level=_detect_level(title),
                title=title,
                essay=essay,
                total_score=float(score_m.group(1)) if score_m else None,
                source_file=APPENDIX_B_DOCX.name,
            )
        )
    return chunks


class BM25Index:
    def __init__(self, chunks: list[SampleChunk]) -> None:
        self.chunks = chunks
        self.docs = [c.tokens for c in chunks]
        self.n = len(chunks)
        self.avgdl = sum(len(d) for d in self.docs) / max(1, self.n)
        self.df: dict[str, int] = {}
        for doc in self.docs:
            for token in set(doc):
                self.df[token] = self.df.get(token, 0) + 1

    def score(self, query: str) -> list[float]:
        q = tokenize(query)
        if not q:
            return [0.0] * self.n
        k1, b = 1.5, 0.75
        scores: list[float] = []
        for doc in self.docs:
            dl = max(1, len(doc))
            tf: dict[str, int] = {}
            for token in doc:
                tf[token] = tf.get(token, 0) + 1
            score = 0.0
            for token in q:
                n = self.df.get(token, 0)
                if not n:
                    continue
                f = tf.get(token, 0)
                if not f:
                    continue
                idf = math.log(1 + (self.n - n + 0.5) / (n + 0.5))
                score += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / max(1.0, self.avgdl)))
            scores.append(score)
        return scores


class RagStore:
    """附录A rubric 缓存 + 附录B 内存索引（首期 BM25，常驻内存）。"""

    def __init__(self) -> None:
        self._rubric: str | None = None
        self._chunks: list[SampleChunk] = []
        self._index: BM25Index | None = None
        self._loaded = False

    def load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        # 附录A：Markdown 优先（结构稳定），xlsx 源文件仅作归档参考
        if APPENDIX_A_MD.exists():
            self._rubric = APPENDIX_A_MD.read_text(encoding="utf-8").strip()
        self._chunks = parse_samples_md() or parse_samples_docx()
        self._index = BM25Index(self._chunks)

    def rubric(self) -> str:
        self.load()
        if not self._rubric:
            raise RubricError("附录A评分标准缺失（docs/RAG/appendix-a-scoring.md），无法评估")
        return self._rubric

    def search(self, teil: str, query: str, k: int = 3) -> list[SampleChunk]:
        self.load()
        if not self._chunks or self._index is None:
            return []
        candidates = [c for c in self._chunks if c.teil == teil]
        if not candidates:
            return []
        scores = self._index.score(query)
        by_doc = {c.doc_id: s for c, s in zip(self._chunks, scores)}
        ranked = sorted(candidates, key=lambda c: by_doc.get(c.doc_id, 0.0), reverse=True)
        chosen: list[SampleChunk] = []
        used: set[str] = set()
        # 优先每个档位各取 1 篇（同题型三档），不足时按得分补齐
        for level in _LEVELS:
            for chunk in ranked:
                if chunk.level == level and chunk.doc_id not in used:
                    chosen.append(chunk)
                    used.add(chunk.doc_id)
                    break
            if len(chosen) >= k:
                break
        for chunk in ranked:
            if len(chosen) >= k:
                break
            if chunk.doc_id not in used:
                chosen.append(chunk)
                used.add(chunk.doc_id)
        return chosen


rag = RagStore()


def get_rubric() -> str:
    return rag.rubric()


def search_samples(teil: str, query: str, k: int = 3) -> list[SampleChunk]:
    return rag.search(teil=teil, query=query, k=k)


def build_eval_messages(task_text: str, essay_text: str, teil: str) -> list[dict]:
    """每次评估的检索流程（rag-design.md 第 4 节）：
    附录A全文注入 + 附录B检索 top-3，组装 system/user 消息。"""
    rubric = rag.rubric()  # 缺失则阻断（评分标准是硬底）
    samples = rag.search(teil=teil, query=task_text, k=3)
    system = build_system_prompt(teil, samples=samples)
    user = build_user_prompt(task_text, essay_text, teil)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
