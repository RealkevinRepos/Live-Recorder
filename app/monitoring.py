"""Lightweight live-recording and HLS resource monitoring.

The monitor keeps only current in-memory counters and writes bounded JSONL
history snapshots/events. It never reads or decodes media payloads.
"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

_lock = threading.RLock()
_hls_states: dict[str, dict] = {}
_log_dir: Path | None = None
_timezone = ZoneInfo("Asia/Shanghai")


def configure_monitoring(log_dir: Path, timezone: str = "Asia/Shanghai") -> None:
    global _log_dir, _timezone
    with _lock:
        _log_dir = Path(log_dir)
        _log_dir.mkdir(parents=True, exist_ok=True)
        try:
            _timezone = ZoneInfo(timezone)
        except Exception:
            _timezone = ZoneInfo("UTC")


def _now() -> datetime:
    return datetime.now(_timezone)


def update_hls_state(recording_id: str, **fields) -> None:
    with _lock:
        state = _hls_states.setdefault(recording_id, {})
        state.update(fields)
        state["recording_id"] = recording_id
        state["updated_at"] = _now().isoformat(timespec="seconds")


def get_hls_states() -> list[dict]:
    with _lock:
        return [dict(value) for value in _hls_states.values()]


def clear_hls_state(recording_id: str) -> dict | None:
    with _lock:
        value = _hls_states.pop(recording_id, None)
        return dict(value) if value else None


def append_monitor_log(event_type: str, payload: dict | None = None) -> None:
    with _lock:
        if _log_dir is None:
            return
        now = _now()
        path = _log_dir / f"hls-monitor-{now:%Y-%m-%d}.jsonl"
        entry = {
            "timestamp": now.isoformat(timespec="seconds"),
            "type": str(event_type),
            "data": payload or {},
        }
        try:
            with path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":"), default=str) + "\n")
        except OSError:
            # Monitoring must never interfere with the recording data path.
            return


def monitor_log_path(date_text: str) -> Path:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(date_text)):
        raise ValueError("Invalid log date")
    try:
        datetime.strptime(date_text, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("Invalid log date") from exc
    if _log_dir is None:
        raise FileNotFoundError("Monitor log directory is not configured")
    return _log_dir / f"hls-monitor-{date_text}.jsonl"


def list_monitor_log_dates() -> list[str]:
    if _log_dir is None or not _log_dir.exists():
        return []
    dates = []
    for path in _log_dir.glob("hls-monitor-????-??-??.jsonl"):
        match = re.fullmatch(r"hls-monitor-(\d{4}-\d{2}-\d{2})\.jsonl", path.name)
        if match and path.is_file():
            dates.append(match.group(1))
    return sorted(dates, reverse=True)


def cleanup_monitor_logs(retention_days: int = 7) -> None:
    if _log_dir is None or not _log_dir.exists():
        return
    cutoff = _now().date() - timedelta(days=max(0, retention_days - 1))
    for path in _log_dir.glob("hls-monitor-*.jsonl"):
        match = re.fullmatch(r"hls-monitor-(\d{4}-\d{2}-\d{2})\.jsonl", path.name)
        if not match:
            continue
        try:
            day = datetime.strptime(match.group(1), "%Y-%m-%d").date()
            if day < cutoff:
                path.unlink(missing_ok=True)
        except (OSError, ValueError):
            continue
