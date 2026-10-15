# API 配置说明

把密钥写在**项目根目录**的 `.env` 文件里（与 `app.py` 同级）。

```
DEEPSEEK_API_KEY=sk-你的DeepSeek密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash

OPENAI_API_KEY=sk-你的OpenAI密钥
OPENAI_BASE_URL=https://www.cun.ai/v1
OPENAI_MODEL=gpt-5.6-sol
OPENAI_REASONING_EFFORT=medium
```

页面可切换：

- DeepSeek V4 Flash
- GPT-5.6 Sol（默认 reasoning effort = high；可在 `.env` 改为 `medium`）

改完后重启：

```bash
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```
