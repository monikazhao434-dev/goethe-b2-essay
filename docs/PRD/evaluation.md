# 作文评估（FR-EVAL，核心）

> 优先级：P0 必须 / P1 重要 / P2 可选。

## 功能需求

- FR-EVAL-1（P0）：用户选择题型（Teil 1 论坛帖 / Teil 2 正式邮件），填写或上传题目与作文。
- FR-EVAL-2（P0）：提交后调用 DeepSeek 按附录 A 评分，返回：总分、满分、四维分项分、总评、逐条错误（类型/错误句子/错误原因/修改建议）。
- FR-EVAL-3（P0）：评分标准与范文保持不变，引用 `RAG/appendix-a-scoring.md` 与 `RAG/appendix-b-samples.md`。
- FR-EVAL-4（P0）：评估为长耗时操作（数十秒到数分钟），前端需有「评估中」状态并防止重复提交；超时或失败给出可读中文提示。
- FR-EVAL-5（P1）：评估结果页与历史详情页展示一致（同一套字段）。
- FR-EVAL-6（P2）：记录每次评估的模型、耗时与成本估算，供后台分析。

## 评分硬规则（不变）

1. 四维：Aufgaben-erfüllung、Kohärenz、Wortschatz、Strukturen。
2. 任一维度不得给满分，最高 = 该维满分 − 0.5；允许 0.5 分粒度。
3. 总分 = 四维之和。
4. 错误列表按作文行文顺序排列，不按类型分组。
5. 语气克制，不虚高分数；评语中文。
6. 逐条批改按「错误句子 – 错误原因 – 修改建议」输出：词汇变换、变格变位、时态等词形错误写“A 替换为 B”；语法结构、连贯性等句级问题给出一个完整改写整句。

## 提示词基线

- 你是一名歌德 B2 的作文评分教师。
- 严格按歌德 B2 官方评分标准评分（标准见附录 A）。
- 附录 A 的评分标准即评分依据；附录 B 的范文用于参考与自我校准。
- 不给予学生过多的鼓励性反馈。
- 不给予过高的分数和评价。

## 结果 JSON 结构（与后端 `lib/schema.py` 对齐）

```json
{
  "total_score": 0,
  "max_total_score": 60,
  "subscores": [
    {
      "dimension": "维度名称",
      "score": 0,
      "max_score": 0,
      "comment": "该维度简短说明（中文）"
    }
  ],
  "overall_comment": "总评（中文）",
  "errors": [
    {
      "type": "grammar|vocabulary|structure|content|register|pragmatics|other",
      "original": "错误句子",
      "explanation": "错误原因（具体为什么错，非错误类型）",
      "suggestion": "修改建议（词形错误写“A 替换为 B”；句级问题写完整整句）"
    }
  ],
  "meta": {
    "exam_level": "Goethe B2",
    "task_title": "题目标题或编号",
    "model": "实际使用的模型名",
    "scored_at": "ISO-8601 时间"
  }
}
```

> 错误类型 `type` 共 7 种，含 `pragmatics`（语用/自然度），以代码为准。

## 实现要点

- 异步任务化：创建任务 → 后台执行 → 前端轮询，见 `api.md` 流程 B。
- 提示词组装与范文检索：见 `RAG/rag-design.md`。
- 附录 A 当前代码硬编码为 `docs/appendix-a-scoring.md`，开发时需改为 `docs/RAG/appendix-a-scoring.md`。

## 验收标准

- [ ] 评估结果与评分标准、JSON 结构一致；四维、禁满分、0.5 粒度、错误按行文顺序且按“错误句子/原因/建议”输出均正确。
- [ ] 「评估中」状态明确，防重复提交，失败不扣额度。
