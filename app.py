from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from lib.deepseek import LLMError, evaluate_essay
from lib.report import format_readable_report
from lib.schema import EvaluateRequest
from lib.store import add_history, delete_history, get_history, list_history

load_dotenv()

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"

app = FastAPI(title="歌德 B2 作文评估", version="1.1.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"ok": True, "service": "goethe-b2-essay"}


@app.post("/api/evaluate")
async def api_evaluate(body: EvaluateRequest):
    task = body.task_text.strip()
    essay = body.essay_text.strip()
    teil = "teil2" if body.teil == "teil2" else "teil1"
    provider = "gpt" if body.provider == "gpt" else "deepseek"
    if not task or not essay:
        raise HTTPException(400, "题目与作文不能为空")
    try:
        result = await evaluate_essay(task, essay, teil=teil, provider=provider)
    except LLMError as exc:
        raise HTTPException(502, str(exc)) from exc
    item = add_history(task, essay, result)
    return {"id": item.id, "result": result.model_dump()}


@app.get("/api/history")
def api_history(limit: int = 50):
    items = list_history(limit=min(limit, 100))
    return [
        {
            "id": i.id,
            "task_text": i.task_text[:120],
            "created_at": i.created_at,
            "total_score": i.result_json.total_score,
            "max_total_score": i.result_json.max_total_score,
            "model": i.result_json.meta.model,
        }
        for i in items
    ]


@app.get("/api/history/{item_id}")
def api_history_item(item_id: str):
    item = get_history(item_id)
    if not item:
        raise HTTPException(404, "记录不存在")
    return item.model_dump()


@app.delete("/api/history/{item_id}")
def api_history_delete(item_id: str):
    if not delete_history(item_id):
        raise HTTPException(404, "记录不存在")
    return {"ok": True}


@app.get("/api/history/{item_id}/export.txt")
def api_history_export(item_id: str):
    item = get_history(item_id)
    if not item:
        raise HTTPException(404, "记录不存在")
    text = format_readable_report(
        item.result_json.model_dump(),
        task_text=item.task_text,
        essay_text=item.essay_text,
    )
    return PlainTextResponse(text, media_type="text/plain; charset=utf-8")
