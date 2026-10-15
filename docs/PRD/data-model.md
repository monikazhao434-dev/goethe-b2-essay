# 数据模型

> 存储由单机 JSON 文件（`data/history.json`）升级为数据库。本地 SQLite，生产 PostgreSQL（Render 或 Neon）。

## users（用户）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | string/uuid | 主键 |
| email | string | 邮箱，唯一（登录标识）；展示脱敏 |
| phone | string/null | 手机号，付费版本绑定后必填；未绑定时为空（本版本暂不使用） |
| created_at | datetime | 注册时间 |
| last_login_at | datetime | 最近登录时间 |

## quota（额度）

| 字段 | 类型 | 说明 |
|------|------|------|
| user_id | string | 外键，唯一 |
| total_free | int | 免费总额度，默认 2 |
| used_free | int | 已用免费额度 |
| updated_at | datetime | 最近扣减时间 |

## evaluations（评估记录）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | string/uuid | 主键 |
| user_id | string | 外键（索引） |
| teil | string | teil1 / teil2 |
| provider | string | deepseek / gpt |
| model | string | 实际模型名 |
| task_text | text | 题目 |
| essay_text | text | 作文 |
| result_json | json | 评估结果（结构见 `evaluation.md`，与 `lib/schema.py` 对齐） |
| duration_ms | int | 评估耗时 |
| cost_est | decimal | 成本估算（可选） |
| created_at | datetime | 创建时间 |
| deleted_at | datetime/null | 软删除标记（建议） |

> `result_json` 内部结构（total_score / max_total_score / subscores / overall_comment / rewrite_example / errors / meta）保持不变，避免前端与导出逻辑大改。
