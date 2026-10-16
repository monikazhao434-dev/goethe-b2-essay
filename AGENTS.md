# AGENTS.md — 开发代理协作指引

## 项目一句话

歌德 B2 作文智能评估平台（多用户 Web）：邮箱注册 → 10 次免费额度 → DeepSeek 按官方标准评作文 → 个人历史 + 后台数据集。

## 文档入口（按任务读取）

- 任何任务先读：`docs/PRD/PRD.md`（总纲 + 文档地图 + 全局规则 + 待确认）。
- 功能需求：`docs/PRD/auth.md`、`quota.md`、`evaluation.md`、`history.md`、`admin.md`。
- 接口与数据：`docs/PRD/api.md`、`data-model.md`、`tech-stack.md`。
- 检索知识：`docs/RAG/architecture.md`、`rag-design.md`、`appendix-a-scoring.md`、`appendix-b-samples.md`。

## 开发规范

- 单一事实来源：评分标准只在 `docs/RAG/appendix-a-scoring.md`；数据模型只在 `docs/PRD/data-model.md`；不在代码里复制规则。
- 评分结果 schema 以 `lib/schema.py` 为准，文档与其保持一致。
- 文件统一 UTF-8；界面中文；导出报告由后端统一生成。
- 不提交 `.env`、`data/history.json`、`__pycache__/`（见 `.gitignore`）。

## 关键实现约束

- 评估异步任务化；额度「成功才扣 + 原子扣减」。
- 历史/任务接口按用户隔离；后台需管理员角色。
- 附录 A/B 已迁移到 `docs/RAG/`，开发时需更新 `lib/prompt.py` 与 `scripts/selftest.py` 的读取路径。

## 提交规范

- 每完成一个功能模块或需求点，commit 并 push 到 `main`。
