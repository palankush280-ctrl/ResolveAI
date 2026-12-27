"""Structured trace log (one JSON line per ticket). Everything is PII-masked
before it touches disk. Week 4 can forward the same records to Langfuse/LangSmith."""
import json
from pathlib import Path

from src.pii import mask_obj


def write_trace(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(mask_obj(record), ensure_ascii=False) + "\n")
