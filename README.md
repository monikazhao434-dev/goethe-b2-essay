# 歌德 B2 作文自动评估

基于 DeepSeek，按你上传的 **附件A（Excel）** 评分、对照 **附件B（Word）** 范文校准。

## API Key 写在哪里？

在项目根目录（和 `app.py` 同级）创建文件 **`.env`**（可从 `.env.example` 复制）：

```bash
copy .env.example .env
```

用记事本打开 `.env`，写成：

```
DEEPSEEK_API_KEY=sk-你的密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash

OPENAI_API_KEY=sk-你的OpenAI密钥
OPENAI_BASE_URL=https://www.cun.ai/v1
OPENAI_MODEL=gpt-5.6-sol
OPENAI_REASONING_EFFORT=medium
```

注意：

- 只改 `=` 后面的值，不要加引号、不要有空格
- `.env` 不要发给别人、不要提交到公开仓库
- 改完 `.env` 后需要**重新启动**网站进程才生效
- 页面可选 **DeepSeek V4 Flash** 或 **GPT-5.6 Sol（默认 reasoning=medium，更稳；可在 `.env` 改为 high）**

## 启动网站

```bash
cd "D:\cursor 歌德B2"
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload --host 127.0.0.1 --port 8000
```

浏览器打开：http://127.0.0.1:8000

使用步骤：选 Teil1/Teil2 → 粘贴题目与作文 → 开始评估 → 可导出 JSON / 看历史。

## 公网访问（给别人用）

本机已用 Cloudflare 隧道对外暴露时，他人可用类似：

`https://xxxx.trycloudflare.com`

前提：你的电脑开着，且同时运行：

1. `python -m uvicorn app:app --host 0.0.0.0 --port 8000`
2. `cloudflared tunnel --url http://127.0.0.1:8000`

注意：quick tunnel 每次重启 URL 可能变化；任何人打开链接都会消耗你的 DeepSeek 额度。

### 真正 7×24 云托管（不依赖本机）

已准备 `Dockerfile` / `render.yaml`。在 [Render](https://render.com) 免费创建 Web Service，用本仓库 Docker 部署，并设置环境变量：

- `DEEPSEEK_API_KEY`
- `DEEPSEEK_MODEL=deepseek-v4-flash`

部署后会得到固定 `*.onrender.com` 域名。

## 附件B自测

```bash
python scripts/selftest.py
```

有 Key 时会对范文做实评，结果在 `data/selftest/`。

## 评分依据

- 附件A：`docs/附件A   B2写作评分标准.xlsx`（Teil1 满分60 / Teil2 满分40）
- 附件B：`docs/附件B 作文范文.docx`
