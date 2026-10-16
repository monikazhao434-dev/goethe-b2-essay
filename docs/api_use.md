# 接口使用说明（v2）

契约全貌见 `docs/PRD/api工作流.md`，本文是给调用方/前端联调的速查。

## 通用约定

- 除 `POST /api/auth/send-code` 与 `POST /api/auth/login` 外，全部接口需要登录态（HttpOnly Cookie，前端 `credentials: "same-origin"` 即可自动携带）。
- 错误返回 `{"detail": "中文提示"}`；状态码语义：400 参数/验证码错误、401 未登录、402 额度不足、403 越权（含非管理员访问后台）、404 记录不存在、429 频控、502 上游（邮件/模型）异常。

## 登录（流程 A）

1. `POST /api/auth/send-code`，body `{"email":"you@example.com"}`。60 秒内同邮箱限 1 次，每日 10 次，验证码 5 分钟有效。
2. `POST /api/auth/login`，body `{"email":"...","code":"123456"}`。首次自动注册，返回 `{email, masked_email, is_admin, quota:{total_free,used_free,remaining}}` 并写入会话 Cookie。

## 评估（流程 B）

1. `POST /api/evaluations`，body `{"task_text":"...","essay_text":"...","teil":"teil1|teil2"}`。
   - 剩余额度为 0 → 402「免费次数已用完，付费功能即将上线」。
   - 同一用户已有进行中任务 → 返回该任务（`existing:true`），不会重复进入扣费流程。
2. 轮询 `GET /api/evaluations/{task_id}`，`status`：`queued → running → succeeded | failed`。
   - `succeeded` 附带 `result`（结构见 `lib/schema.py` / PRD evaluation.md）。
   - `failed` 附带 `error`，不扣额度。

## 历史与导出（流程 C）

- `GET /api/history?page=1&page_size=20`：仅返回本人成功记录，倒序分页。
- `GET /api/history/{id}` 详情；`DELETE /api/history/{id}` 软删除（后台仍保留）；`GET /api/history/{id}/export.txt` 下载文本报告。

## 后台（流程 D）

- `GET /api/admin/stats`：注册用户数、评估总数、人均评估次数、额度耗尽用户数、平均总分。
- `GET /api/admin/evaluations`：筛选参数 `email`（模糊）、`teil`、`model`、`min_score`、`max_score`、`date_from`、`date_to`、`page`、`page_size`。
- `GET /api/admin/evaluations/export.csv`：按相同筛选条件导出 CSV（UTF-8 BOM）。

## 本地联调技巧

- 未配置 SMTP 时，`.env` 设 `CODE_DEV_MODE=1`，验证码会随 send-code 响应返回（仅开发）。
- 不调真实 LLM：`.env` 设 `MOCK_EVALUATION=1`，评估返回符合硬规则的模拟结果（仅开发）。
