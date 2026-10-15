## 7. 评价结果 JSON Schema（必须严格遵守）

```json

{

  "total_score": 0,

  "max_total_score": 0,

  "subscores": [

    {

      "dimension": "维度名称",

      "score": 0,

      "max_score": 0,

      "comment": "该维度简短说明"

    }

  ],

  "overall_comment": "总评（中文，指出主要优缺点）",

  "rewrite_example": "对原文关键段落或全文的示范改写（德语）",

  "errors": [

    {

      "type": "grammar|vocabulary|structure|content|register|other",

      "original": "原文片段",

      "suggestion": "修改建议或正确写法",

      "explanation": "简短中文解释"

    }

  ],

  "meta": {

    "exam_level": "Goethe B2",

    "task_title": "题目标题或编号",

    "model": "实际使用的模型名",

    "scored_at": "ISO-8601 时间"

  }

}

8. 数据模型（建议最小表）

task_id 或 task_text

essay_text

result_json

created_at

不要上复杂云数据库，除非部署需要。

