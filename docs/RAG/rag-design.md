# RAG 实现规格：歌德 B2 作文评估知识库

关联：`docs/PRD/evaluation.md`、`docs/PRD/api.md`

## 1. 数据源

解析源文件，Markdown 作为 fallback。

附录 A 评分标准：`附件A   B2写作评分标准.xlsx`（Sheet1）；fallback `appendix-a-scoring.md`

- 模块概览：Teil 1 / Teil 2、任务描述、字数要求、推荐时间、需涵盖内容点（Teil 1：①观点 ②理由 ③建议 ④优缺点；Teil 2：①解释情况 ②描述自身任务 ③提出建议 ④礼貌请求）
- 四维与满分：Aufgaben-erfüllung、Kohärenz、Wortschatz、Strukturen（Teil 1 满分 60，Teil 2 满分 40）
- 每维 A/B/C/D/E 五个等级的分值区间与描述

附录 B 范文：`附件B 作文范文.docx`；fallback `appendix-b-samples.md`

- 6 篇：Teil 1 / Teil 2 × 不及格 / 中等 / 优秀
- 每篇含：正文、错误标记（GR/A/Z/R）、评分表（Kriterien / Punkte / Begründung）

## 2. 切分与元数据

附录 A：1 个整块 `rubric`，不切分。

附录 B：

- 主 chunk：每篇 1 块 = 正文 + 总分/满分 + 四维分项 + 档位
- 维度锚点 chunk：每篇 4 条 = `dimension / score / max_score / Begründung`
- 错误标记：整理为该篇 `errors` 列表，挂在主 chunk

统一 metadata：

```text
doc_type: "rubric" | "sample"
teil: "teil1" | "teil2"
level: "不及格" | "中等" | "优秀"    # 仅 sample
total_score: float                   # 仅 sample
subscores: [{dimension, score, max_score}]
topic_tags: [str]
source_file: str
version: str
updated_at: datetime
```

## 3. 索引与检索

- 构建：离线或服务启动时执行一次；源文件变更时增量刷新；索引常驻内存。
- 检索：按 `teil` 硬过滤 → 以 `task_text` 做 BM25 排序 → 取 top-3（同题型三档各 1 篇）。
- 首期内存索引 + BM25，不引入外部组件；语料增长后切换向量检索，检索接口不变。
- 兜底：某档缺失时以其他档补齐；检索为空时返回该 `teil` 全部范文。

## 4. 每次评估的检索流程

```text
def build_eval_messages(task_text, essay_text, teil):
    rubric = rubric_cache.get()                                      # 附录A全文，缓存，不检索
    samples = sample_index.search(query=task_text, teil=teil, k=3)   # 附录B检索
    system = build_system_prompt(teil, rubric, samples)
    user = build_user_prompt(task_text, essay_text, teil)
    return [{"role": "system", "content": system},
            {"role": "user", "content": user}]
```

接入点：`lib/deepseek.py` 的 `evaluate_with_deepseek` / `evaluate_with_gpt` 在组装 `payload["messages"]` 前调用；`lib/prompt.py` 的 `build_system_prompt` 增加 `samples` 参数。

失败规则：

- 附录 B 检索失败或无结果：降级为仅注入附录 A（或该 `teil` 全量范文），不算评估失败，不扣额度。
- 附录 A 缺失：阻断并报错（评分标准是硬底）。
- 只有 LLM 调用失败才置 failed、不扣额度。

## 5. 提示词组装

- system：评分教师人设 + 附录 A 全文 + 硬规则（任一维禁止满分、0.5 分粒度、错误按行文顺序、语气克制）。
- 参考范文块：top-3 范文 + 各篇总分/分项 + 各维 Begründung。
- 约束：范文仅作标尺与校准，不得当作题目答案、不得照搬；主题不同时只借鉴结构、语域与表达档次。

## 6. PRD 流程 B 接入

第 4 步「拼提示词（读附录A评分标准）」改为：

```text
4. 后台执行：拼提示词 = 附录A缓存全文 + RAG检索附录B范文
  4a. 附录A：注入缓存全文（不检索）
  4b. 附录B：按 teil 过滤 → 以 task_text 检索 top-3 参考范文
  4c. 组装 system/user：附录A + 参考范文块 + 题目/作文
5. 调 /chat/completions（JSON输出）
6. 解析 JSON + 归一化（四维/禁满分/0.5分/错误按行文顺序）
7. 成功：扣额度+写记录(succeeded)；失败：任务置 failed，不扣额度
```
