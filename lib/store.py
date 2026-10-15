from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from .schema import EvaluationResult, HistoryItem

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
HISTORY_PATH = DATA_DIR / "history.json"
_lock = Lock()


def _ensure() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not HISTORY_PATH.exists():
        HISTORY_PATH.write_text("[]", encoding="utf-8")


def _read() -> list[dict]:
    _ensure()
    try:
        return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def _write(items: list[dict]) -> None:
    _ensure()
    HISTORY_PATH.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def add_history(task_text: str, essay_text: str, result: EvaluationResult) -> HistoryItem:
    item = HistoryItem(
        id=str(uuid.uuid4()),
        task_text=task_text,
        essay_text=essay_text,
        result_json=result,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    with _lock:
        items = _read()
        items.insert(0, item.model_dump())
        # 只保留最近 100 条
        _write(items[:100])
    return item


def list_history(limit: int = 50) -> list[HistoryItem]:
    with _lock:
        items = _read()[:limit]
    return [HistoryItem.model_validate(x) for x in items]


def get_history(item_id: str) -> HistoryItem | None:
    with _lock:
        items = _read()
    for x in items:
        if x.get("id") == item_id:
            return HistoryItem.model_validate(x)
    return None


def delete_history(item_id: str) -> bool:
    with _lock:
        items = _read()
        new_items = [x for x in items if x.get("id") != item_id]
        if len(new_items) == len(items):
            return False
        _write(new_items)
    return True
