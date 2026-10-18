from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import datetime, timezone

import httpx

from .prompt import TEIL1_MAX, TEIL2_MAX, TEIL_TOTAL
from .rag import build_eval_messages
from .schema import EvaluationResult


class LLMError(Exception):
    pass


# 兼容旧名称
DeepSeekError = LLMError

ALLOWED_ERROR_TYPES = {
    "grammar",
    "vocabulary",
    "structure",
    "content",
    "register",
    "pragmatics",
    "other",
}


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise LLMError("模型未返回可解析的 JSON")
        return json.loads(match.group(0))


def _normalize_result(data: dict, task_text: str, model: str, teil: str) -> EvaluationResult:
    now = datetime.now(timezone.utc).isoformat()
    max_map = TEIL2_MAX if teil == "teil2" else TEIL1_MAX
    total_max = TEIL_TOTAL[teil if teil in TEIL_TOTAL else "teil1"]

    meta = data.get("meta") or {}
    meta["exam_level"] = "Goethe B2"
    meta["task_title"] = meta.get("task_title") or task_text[:80]
    meta["model"] = model
    meta["scored_at"] = now
    data["meta"] = meta
    data["max_total_score"] = total_max

    expected = list(max_map.items())
    subs = data.get("subscores") or []
    fixed = []
    for i, (dim_name, dim_max) in enumerate(expected):
        src = subs[i] if i < len(subs) else {}
        score = float(src.get("score", 0) or 0)
        # 禁止满分：最高 dim_max - 0.5
        hard_cap = float(dim_max) - 0.5
        score = max(0.0, min(hard_cap, score))
        score = round(score * 2) / 2
        fixed.append(
            {
                "dimension": dim_name,
                "score": score,
                "max_score": dim_max,
                "comment": src.get("comment") or "",
            }
        )
    data["subscores"] = fixed
    data["total_score"] = sum(s["score"] for s in fixed)

    errors = []
    for e in data.get("errors") or []:
        et = str(e.get("type") or "other").lower().strip()
        if et not in ALLOWED_ERROR_TYPES:
            et = "other"
        errors.append(
            {
                "type": et,
                "original": e.get("original") or "",
                "suggestion": e.get("suggestion") or "",
                "explanation": e.get("explanation") or "",
            }
        )
    data["errors"] = errors

    return EvaluationResult.model_validate(data)


async def _friendly_http_error(provider_label: str, status: int, text: str) -> LLMError:
    low = text.lower()
    if status in (504, 524) or "gateway time-out" in low or "gateway timeout" in low:
        return LLMError(
            f"{provider_label} 网关超时（{status}）。中转站等待过久，请稍后重试；"
            f"或把 .env 中 OPENAI_REASONING_EFFORT 改为 medium（当前可能偏慢）。"
        )
    if status == 502:
        return LLMError(f"{provider_label} 网关错误（502），中转暂时不可用，请稍后重试。")
    if status == 403 and "unsupported_country" in low:
        return LLMError(
            f"{provider_label} 地区受限（403）。请确认 OPENAI_BASE_URL 使用可用中转地址。"
        )
    # 避免把整页 HTML 甩给用户
    snippet = text.strip()
    if "<html" in low or "<!doctype" in low:
        snippet = f"HTML 错误页（状态 {status}）"
    else:
        snippet = snippet[:300]
    return LLMError(f"{provider_label} API 错误 {status}: {snippet}")


async def _chat_completions(
    *,
    base_url: str,
    api_key: str,
    payload: dict,
    provider_label: str,
    timeout: float = 300.0,
    retries: int = 1,
) -> tuple[str, dict]:
    url = base_url.rstrip("/")
    if not url.endswith("/v1"):
        if "openai.com" in url and not url.endswith("/v1"):
            url = url + "/v1"
    endpoint = f"{url}/chat/completions"

    last_err: LLMError | None = None
    for attempt in range(retries + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            last_err = LLMError(
                f"{provider_label} 请求超时。可改用 DeepSeek，或将 OPENAI_REASONING_EFFORT 设为 medium。"
            )
            if attempt < retries:
                await asyncio.sleep(1.0 * (attempt + 1))
                continue
            raise last_err from exc
        except httpx.TransportError as exc:
            last_err = LLMError(
                f"{provider_label} 网络连接中断（{type(exc).__name__}）：{exc}"
            )
            if attempt < retries:
                await asyncio.sleep(1.0 * (attempt + 1))
                continue
            raise last_err from exc

        if resp.status_code in (502, 504, 524) and attempt < retries:
            last_err = await _friendly_http_error(provider_label, resp.status_code, resp.text)
            await asyncio.sleep(1.0 * (attempt + 1))
            continue

        if resp.status_code >= 400:
            raise await _friendly_http_error(provider_label, resp.status_code, resp.text)

        body = resp.json()
        try:
            content = body["choices"][0]["message"]["content"]
            usage = body.get("usage") or {}
            return content, usage
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"{provider_label} 响应格式异常: {body}") from exc

    if last_err:
        raise last_err
    raise LLMError(f"{provider_label} 请求失败")


async def _evaluate_with_deepseek(
    task_text: str,
    essay_text: str,
    teil: str = "teil1",
) -> tuple[EvaluationResult, dict]:
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise LLMError("未配置 DEEPSEEK_API_KEY，请在项目根目录 .env 中设置")

    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
    teil = "teil2" if teil == "teil2" else "teil1"

    payload = {
        "model": model,
        "messages": build_eval_messages(task_text, essay_text, teil),
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "thinking": {"type": "disabled"},
    }
    content, usage = await _chat_completions(
        base_url=base_url,
        api_key=api_key,
        payload=payload,
        provider_label="DeepSeek",
        timeout=180.0,
        retries=2,
    )
    return _normalize_result(_extract_json(content), task_text, model, teil), usage


async def evaluate_with_deepseek(
    task_text: str,
    essay_text: str,
    teil: str = "teil1",
) -> EvaluationResult:
    result, _ = await _evaluate_with_deepseek(task_text, essay_text, teil=teil)
    return result


async def _evaluate_with_gpt(
    task_text: str,
    essay_text: str,
    teil: str = "teil1",
) -> tuple[EvaluationResult, dict]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise LLMError("未配置 OPENAI_API_KEY，请在项目根目录 .env 中设置")

    base_url = os.getenv("OPENAI_BASE_URL", "https://www.cun.ai/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-5.6-sol")
    # 中转网关容易对 high 超时，默认 medium 更稳；可在 .env 改回 high
    effort = os.getenv("OPENAI_REASONING_EFFORT", "medium").strip() or "medium"
    teil = "teil2" if teil == "teil2" else "teil1"

    payload = {
        "model": model,
        "messages": build_eval_messages(task_text, essay_text, teil),
        "response_format": {"type": "json_object"},
        "reasoning_effort": effort,
    }

    try:
        content, usage = await _chat_completions(
            base_url=base_url,
            api_key=api_key,
            payload=payload,
            provider_label="GPT",
            timeout=300.0,
            retries=1,
        )
    except LLMError as first_err:
        # high 超时则自动降到 medium 再试一次
        if effort == "high" and ("超时" in str(first_err) or "504" in str(first_err)):
            payload["reasoning_effort"] = "medium"
            effort = "medium"
            content, usage = await _chat_completions(
                base_url=base_url,
                api_key=api_key,
                payload=payload,
                provider_label="GPT",
                timeout=300.0,
                retries=0,
            )
        else:
            raise

    display_model = f"{model} (effort={effort})"
    return _normalize_result(_extract_json(content), task_text, display_model, teil), usage


async def evaluate_with_gpt(
    task_text: str,
    essay_text: str,
    teil: str = "teil1",
) -> EvaluationResult:
    result, _ = await _evaluate_with_gpt(task_text, essay_text, teil=teil)
    return result


async def evaluate_essay(
    task_text: str,
    essay_text: str,
    teil: str = "teil1",
    provider: str = "deepseek",
) -> EvaluationResult:
    if provider == "gpt":
        return await evaluate_with_gpt(task_text, essay_text, teil=teil)
    return await evaluate_with_deepseek(task_text, essay_text, teil=teil)


async def evaluate_essay_with_usage(
    task_text: str,
    essay_text: str,
    teil: str = "teil1",
    provider: str = "deepseek",
) -> tuple[EvaluationResult, dict]:
    """评估并返回 (结果, LLM usage)，供任务层做耗时/成本记录。"""
    if provider == "gpt":
        return await _evaluate_with_gpt(task_text, essay_text, teil=teil)
    return await _evaluate_with_deepseek(task_text, essay_text, teil=teil)
