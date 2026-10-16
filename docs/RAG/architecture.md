# 系统整体架构（全局参考）

本文档是供开发代理与检索系统建立全局认知的「大文件」，描述系统全貌、模块划分、核心数据流与部署拓扑。具体需求与契约见 `docs/PRD/`，检索实现见 `rag-design.md`。

## 1. 系统总览

歌德 B2 作文智能评估平台：用户邮箱注册 → 获得 10 次免费评估额度 → 提交作文 → 后端按「附录 A 评分标准 + RAG 检索附录 B 范文」组装提示词 → 调 DeepSeek 评分 → 异步返回结构化结果 → 用户查看/导出历史；后台可查看全量记录并导出 CSV。

```text
[浏览器 SPA（React）]
        │ HTTPS
[FastAPI 后端服务] ──► 邮件服务（验证码邮件）
        │           └► DeepSeek / GPT API（评分）
[PostgreSQL]
```

## 2. 目录结构

```text
backend/    # FastAPI：app、auth、quota、evaluations、history、admin、RAG 检索、评分链路
frontend/   # React SPA：评估、登录、历史、后台
docs/
  PRD/      # 产品需求与开发规格（总纲 + 各功能/契约）
  RAG/      # 检索知识库（整体架构 + RAG 规格 + 评分标准 + 范文）
```

## 3. 核心数据流（评估全链路）

1. 前端 `POST /api/evaluations`（携带登录态）。
2. 后端鉴权 → 校验输入 → 校验剩余额度（不足返回 402）→ 创建任务（queued）并返回任务 ID。
3. 后台异步执行：
   - 注入附录 A 全文（缓存，不检索）。
   - 按 `teil` 过滤，以 `task_text` 检索附录 B 范文 top-3。
   - 组装 system（评分教师人设 + 附录 A + 硬规则 + 参考范文）与 user（题目 + 作文）。
4. 调 DeepSeek `/chat/completions`（JSON 输出）。
5. 解析 JSON → 归一化（四维、禁满分、0.5 粒度、错误按行文顺序）。
6. 成功：同一事务内扣额度 + 写评估记录（succeeded）；失败：任务置 failed，不扣额度。
7. 前端轮询 `GET /api/evaluations/{id}` 获取状态与结果。

## 4. 技术栈总览

| 层 | 技术 |
|----|------|
| 前端 | React 18 + TypeScript + Vite + Tailwind + shadcn/ui + TanStack Query + react-hook-form + zod + recharts |
| 后端 | FastAPI + SQLAlchemy 2.0 + Alembic + httpx + Pydantic v2 |
| 数据库 | PostgreSQL（生产）/ SQLite（本地） |
| 认证 | 邮箱验证码 + HttpOnly Cookie/JWT + 邮件 SMTP |
| 异步 | 任务表 + 进程内执行 + 前端轮询（预留 Redis + RQ/Celery） |
| 部署 | Docker + Render 单服务 |

## 5. 部署拓扑

- Render Web Service：FastAPI 同时托管 API 与前端构建产物（单域名、无 CORS）。
- 外部依赖：PostgreSQL（Render/Neon）、邮件服务（SMTP）、DeepSeek API。
- 密钥与配置全部走环境变量：LLM API Key、数据库连接串、邮件服务密钥、管理员密钥。

## 6. 关键设计决策

- 评估异步任务化：避免长请求阻塞与超时，支持「评估中」状态与防重复提交。
- 额度原子扣减：成功才扣、失败不扣，事务 + 行锁防并发穿透。
- 数据隔离：历史/任务接口以当前用户过滤；后台独立管理员角色。
- 评分知识走 RAG：附录 A 全文注入，附录 B 按题检索 top-3 范文校准。
