# 歌德 B2 作文智能评估平台（v2 多用户版）

按歌德 B2 官方写作四维标准，用 DeepSeek 给作文打分：总分、四维分项、总评、德语改写示例与逐条纠错。

**v2 能力**：邮箱验证码登录（登录即注册）· 每用户 2 次免费额度（成功才扣）· 评估异步任务化 · 个人历史（查看/删除/导出）· 后台数据集（统计/筛选/CSV）· RAG 检索附录 B 范文校准。

> 需求与规格见 `docs/PRD/`（总纲 `PRD.md`），检索设计见 `docs/RAG/`。评分结果仅作练习参考，非官方成绩。

## 本地启动

```bash
python -m pip install -r requirements.txt
copy .env.example .env   # 填入 DEEPSEEK_API_KEY；本地体验可加 CODE_DEV_MODE=1、MOCK_EVALUATION=1
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

打开 http://127.0.0.1:8000。数据默认存在 `data/app.db`（SQLite，已 gitignore）；生产用 PostgreSQL，填 `DATABASE_URL`。

## 配置要点（.env）

| 变量 | 说明 |
|------|------|
| `DEEPSEEK_API_KEY` / `DEEPSEEK_MODEL` | 评估模型（必填） |
| `DATABASE_URL` | 留空=本地 SQLite；生产=PostgreSQL 连接串 |
| `JWT_SECRET` | 会话签名密钥，生产必须换长随机串 |
| `ADMIN_EMAILS` | 后台管理员邮箱（逗号分隔） |
| `SMTP_HOST/PORT/USER/PASSWORD/FROM` | 验证码邮件；未配置时接口返回 502 |
| `CODE_DEV_MODE=1` | 仅开发：未配置 SMTP 时验证码随接口返回 |
| `MOCK_EVALUATION=1` | 仅开发：不调 LLM，返回模拟评分 |

## 自测

```bash
python scripts/smoke.py     # 全链路冒烟：登录/额度/任务轮询/历史/后台，30 项，不调 LLM
python scripts/selftest.py  # 附录B范文解析 +（有 Key 时）真实评估抽样
```

## 接口一览（契约见 docs/PRD/api工作流.md）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/auth/send-code` | 发送验证码（60s 重发限制、每日 10 次） |
| POST | `/api/auth/login` | 验证码登录/注册，写入 HttpOnly Cookie |
| POST | `/api/auth/logout` | 退出 |
| GET | `/api/me` | 当前用户 + 剩余额度 |
| POST | `/api/evaluations` | 创建评估任务（额度不足 402），后台执行 |
| GET | `/api/evaluations/{id}` | 轮询任务状态与结果 |
| GET | `/api/history` | 个人历史（分页） |
| GET / DELETE | `/api/history/{id}` | 详情 / 软删除 |
| GET | `/api/history/{id}/export.txt` | 导出文本报告 |
| GET | `/api/admin/stats` | 后台概览（管理员） |
| GET | `/api/admin/evaluations` | 全量记录筛选分页（管理员） |
| GET | `/api/admin/evaluations/export.csv` | CSV 导出（管理员） |

## 部署（Render / Docker）

仓库已带 `Dockerfile` / `render.yaml`。在 Render 建 Web Service 时设置环境变量：`DEEPSEEK_API_KEY`、`DATABASE_URL`（PostgreSQL）、`JWT_SECRET`、`ADMIN_EMAILS`、`SMTP_*`，并把 `COOKIE_SECURE=1`。FastAPI 单服务同时托管 API 与前端产物（单域名、无 CORS）。

## 目录

```text
app.py             FastAPI 入口（认证/额度/评估任务/历史/后台）
lib/
  schema.py        评分结果 schema（唯一事实来源，与 PRD 对齐）
  rag.py           附录A全文注入 + 附录B BM25 检索（docs/RAG/）
  prompt.py        提示词组装
  deepseek.py      LLM 调用与结果归一化（四维/禁满分/0.5粒度）
  db.py            SQLAlchemy 数据层（users/quota/auth_codes/evaluations）
  store.py         数据访问：额度原子扣减/任务/历史/后台
  auth.py          验证码/频控/JWT/角色
  tasks.py         进程内异步评估执行器
static/            前端 SPA（原生 JS；React 迁移见后续迭代）
scripts/           smoke 冒烟 / selftest 范文自测
```

## 已知后续迭代

- 前端迁移 React 18 + TS + Vite（PRD tech-stack.md；当前环境无 npm，先以原生 JS 实现全部流程与接口契约）。
- Alembic 迁移脚本（当前启动时 `create_all`）。
- 图形验证码防刷、SSE 推送（v2 可选）。
