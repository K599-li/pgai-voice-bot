import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def new_call_dir(base_dir: Path, scenario_id: str, call_sid: str | None = None) -> Path:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    suffix = call_sid or "pending"
    path = base_dir / f"{timestamp}-{scenario_id}-{suffix}"
    path.mkdir(parents=True, exist_ok=False)
    return path


def find_call_dir(base_dir: Path, call_sid: str) -> Path | None:
    if not call_sid:
        return None
    matches = sorted(base_dir.glob(f"*-{call_sid}"))
    return matches[-1] if matches else None


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def append_transcript(path: Path, speaker: str, text: str, timestamp: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = timestamp or datetime.now(UTC).strftime("%H:%M:%S")
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{speaker} {stamp}] {text.strip()}\n")
