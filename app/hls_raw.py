"""Concurrent raw-HLS MPEG-TS recorder.

Playlist polling, segment fetching/retries and ordered file writing are independent.
Media bytes are never decoded or transcoded.
"""
import asyncio
import json
import os
import re
import random
import threading
import time
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from dataclasses import dataclass
from typing import Optional


@dataclass
class Segment:
    seq: int
    url: str
    duration: float
    key_method: str = "NONE"
    key_uri: Optional[str] = None
    iv: Optional[bytes] = None
    byte_range: Optional[str] = None
    discontinuity: bool = False


# Lightweight persistent diagnostics: one aggregate snapshot per minute, plus
# debounced state-transition events. Logs are JSONL and retained for seven days.
_MONITOR_LOG_DIR = Path(os.getenv("DATA_DIR", "/data")) / "logs" / "hls-monitor"
_MONITOR_LOCK = threading.Lock()
_MONITOR_LAST_SNAPSHOT = 0.0
_MONITOR_LAST_CLEANUP = 0.0
_MONITOR_EVENT_LAST = {}


def configure_monitor_log_dir(path):
    """Test hook and optional deployment override for the diagnostics directory."""
    global _MONITOR_LOG_DIR
    _MONITOR_LOG_DIR = Path(path)


def _monitor_write(event, **fields):
    try:
        now = datetime.now().astimezone()
        record = {"time": now.isoformat(timespec="seconds"), "event": event, **fields}
        with _MONITOR_LOCK:
            _MONITOR_LOG_DIR.mkdir(parents=True, exist_ok=True)
            target = _MONITOR_LOG_DIR / f"hls-monitor-{now:%Y-%m-%d}.jsonl"
            with target.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
            global _MONITOR_LAST_CLEANUP
            stamp = time.time()
            if stamp - _MONITOR_LAST_CLEANUP >= 3600:
                cutoff = now.date() - timedelta(days=6)
                for old in _MONITOR_LOG_DIR.glob("hls-monitor-*.jsonl"):
                    try:
                        date_part = old.stem.removeprefix("hls-monitor-")
                        if datetime.strptime(date_part, "%Y-%m-%d").date() < cutoff:
                            old.unlink(missing_ok=True)
                    except (ValueError, OSError):
                        pass
                _MONITOR_LAST_CLEANUP = stamp
    except Exception:
        # Diagnostics must never interrupt or slow down recording.
        pass


def _monitor_event_limited(key, interval=60.0, **fields):
    now = time.monotonic()
    previous = _MONITOR_EVENT_LAST.get(key, 0.0)
    if now - previous >= interval:
        _MONITOR_EVENT_LAST[key] = now
        _monitor_write(key, **fields)


def _monitor_snapshot_if_due():
    global _MONITOR_LAST_SNAPSHOT
    now = time.time()
    if now - _MONITOR_LAST_SNAPSHOT < 60.0:
        return
    _MONITOR_LAST_SNAPSHOT = now
    tasks = []
    for item in list(_RUNTIME_TASKS.values()):
        tasks.append({
            key: item.get(key) for key in (
                "rid", "source_name", "active_downloads", "workers_waiting_payload",
                "queued_downloads", "waiting_write", "pending_reserved",
                "payload_reserved", "queue_limit", "last_write_at", "stalled",
                "last_playlist_success_at", "last_playlist_error_at",
                "playlist_failures", "latest_playlist_min_seq", "latest_playlist_max_seq"
            )
        })
    pending_used = sum(int(item.get("pending_reserved", 0)) for item in _RUNTIME_TASKS.values())
    _monitor_write(
        "snapshot",
        active_hls_tasks=len(tasks),
        global_pending_used=pending_used,
        global_pending_available=getattr(_GLOBAL_PENDING_SLOTS, "_value", None),
        global_pending_limit=pending_used + getattr(_GLOBAL_PENDING_SLOTS, "_value", 0),
        global_payload_used=_GLOBAL_PAYLOAD_BUDGET.used,
        global_payload_limit=_GLOBAL_PAYLOAD_BUDGET.limit,
        totals=dict(_RUNTIME_TOTALS),
        tasks=tasks,
    )


def get_monitor_log_dates():
    """Return available daily log dates (YYYY-MM-DD), newest first."""
    try:
        dates = []
        for path in _MONITOR_LOG_DIR.glob("hls-monitor-*.jsonl"):
            match = re.fullmatch(r"hls-monitor-(\d{4}-\d{2}-\d{2})\.jsonl", path.name)
            if match:
                dates.append(match.group(1))
        return sorted(set(dates), reverse=True)
    except Exception:
        return []


def get_monitor_log_for_date(date_value=None):
    try:
        if date_value:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(date_value)):
                return None
            candidate = _MONITOR_LOG_DIR / f"hls-monitor-{date_value}.jsonl"
            return candidate if candidate.is_file() else None
        return get_latest_monitor_log()
    except Exception:
        return None


def get_latest_monitor_log():
    try:
        files = sorted(_MONITOR_LOG_DIR.glob("hls-monitor-*.jsonl"))
        return files[-1] if files else None
    except Exception:
        return None


def _resolve(parent, child):
    resolved = urllib.parse.urljoin(parent, child)
    p = urllib.parse.urlsplit(parent)
    c = urllib.parse.urlsplit(resolved)
    # Some IPTV providers require the playlist query token on relative segment URLs.
    if p.netloc == c.netloc and p.query and not c.query:
        c = c._replace(query=p.query)
        resolved = urllib.parse.urlunsplit(c)
    return resolved


def _request(url, timeout=20, byte_range=None, max_bytes=64 * 1024 * 1024):
    headers = {
        "User-Agent": "LiveRecorder/2.6.2",
        "Accept": "*/*",
        "Connection": "keep-alive",
    }
    if byte_range:
        m = re.match(r"(\d+)(?:@(\d+))?", byte_range)
        if m:
            start = int(m.group(2) or 0)
            headers["Range"] = f"bytes={start}-{start + int(m.group(1)) - 1}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        if byte_range and response.status != 206:
            raise RuntimeError(f"服务器未正确支持 HLS BYTERANGE（HTTP {response.status}）")
        data = bytearray()
        limit = max_bytes
        while True:
            chunk = response.read(256 * 1024)
            if not chunk:
                break
            if len(data) + len(chunk) > limit:
                raise RuntimeError("单个 HLS 分片超过 64 MiB，已拒绝以保护群晖内存")
            data.extend(chunk)
        return data


def _open_segment_response(url, timeout, byte_range=None):
    headers = {"User-Agent": "LiveRecorder/2.6.2", "Accept": "*/*", "Connection": "keep-alive"}
    if byte_range:
        m = re.match(r"(\d+)(?:@(\d+))?", byte_range)
        if m:
            start = int(m.group(2) or 0)
            headers["Range"] = f"bytes={start}-{start + int(m.group(1)) - 1}"
    response = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)
    if byte_range and response.status != 206:
        response.close()
        raise RuntimeError(f"服务器未正确支持 HLS BYTERANGE（HTTP {response.status}）")
    return response


class AsyncByteBudget:
    """A process-wide weighted memory budget measured in bytes, not fixed slots."""
    def __init__(self, limit_bytes):
        self.limit = max(1, int(limit_bytes))
        self.used = 0
        self.condition = asyncio.Condition()

    async def acquire(self, amount):
        amount = max(1, int(amount))
        if amount > self.limit:
            raise RuntimeError(f"单个 HLS 分片需要 {amount / 1048576:.1f} MiB 缓存，超过全局缓存上限 {self.limit / 1048576:.1f} MiB")
        started = time.monotonic()
        async with self.condition:
            await self.condition.wait_for(lambda: self.used + amount <= self.limit)
            self.used += amount
        return (time.monotonic() - started) * 1000

    async def resize(self, old_amount, new_amount):
        old_amount, new_amount = max(0, int(old_amount)), max(0, int(new_amount))
        delta = new_amount - old_amount
        if delta > 0:
            await self.acquire(delta)
        elif delta < 0:
            await self.release(-delta)
        return new_amount

    async def release(self, amount):
        amount = max(0, int(amount))
        if not amount:
            return
        async with self.condition:
            self.used = max(0, self.used - amount)
            self.condition.notify_all()


async def _download_segment_budgeted(segment, timeout, key_cache, stats=None, publish_stats=None):
    """Download a segment while reserving its estimated bytes, then reconcile to actual bytes."""
    global _GLOBAL_PAYLOAD_BUDGET
    response = await _thread_to_completion(_open_segment_response, segment.url, timeout, segment.byte_range)
    reservation = 0
    try:
        length_header = response.headers.get("Content-Length")
        try:
            expected = int(length_header) if length_header is not None else 64 * 1024 * 1024
        except (TypeError, ValueError):
            expected = 64 * 1024 * 1024
        if expected <= 0:
            expected = 64 * 1024 * 1024
        if expected > 64 * 1024 * 1024:
            raise RuntimeError("单个 HLS 分片超过 64 MiB，已拒绝以保护群晖内存")
        multiplier = 2 if segment.key_method == "AES-128" else 1
        # Reserve declared segment bytes up front. If the server omits Content-Length,
        # reserve the per-segment hard maximum to prevent concurrent unknown-size growth.
        requested_reservation = expected * multiplier
        is_waiting = _GLOBAL_PAYLOAD_BUDGET.used + requested_reservation > _GLOBAL_PAYLOAD_BUDGET.limit
        if is_waiting and stats is not None:
            stats["workers_waiting_payload"] += 1
            if publish_stats:
                publish_stats()
        try:
            wait_ms = await _GLOBAL_PAYLOAD_BUDGET.acquire(requested_reservation)
        finally:
            if is_waiting and stats is not None:
                stats["workers_waiting_payload"] = max(0, stats["workers_waiting_payload"] - 1)
                if publish_stats:
                    publish_stats()
        reservation = requested_reservation
        if wait_ms > 10:
            _RUNTIME_TOTALS["payload_slot_waits"] += 1
            _RUNTIME_TOTALS["payload_wait_ms"] += wait_ms
        data = bytearray()
        while True:
            chunk = await _thread_to_completion(response.read, 256 * 1024)
            if not chunk:
                break
            if len(data) + len(chunk) > 64 * 1024 * 1024:
                raise RuntimeError("单个 HLS 分片超过 64 MiB，已拒绝以保护群晖内存")
            if length_header is not None and len(data) + len(chunk) > expected:
                raise RuntimeError("HLS 分片实际数据超过服务器声明长度，已中止以保护缓存预算")
            data.extend(chunk)
        actual = len(data)
        if length_header is not None and actual != expected:
            # HTTP responses can legally omit or misstate length; actual bytes are authoritative.
            pass
        if segment.key_method == "AES-128":
            reserved_after_download = actual * 2
        else:
            reserved_after_download = actual
        reservation = await _GLOBAL_PAYLOAD_BUDGET.resize(reservation, reserved_after_download)
        plain = await _thread_to_completion(_decrypt, data, segment, key_cache, timeout)
        del data  # release the encrypted input before reducing the reservation
        reservation = await _GLOBAL_PAYLOAD_BUDGET.resize(reservation, len(plain))
        await _thread_to_completion(_validate_ts, plain)
        return plain, reservation, wait_ms
    except BaseException:
        if reservation:
            await _GLOBAL_PAYLOAD_BUDGET.release(reservation)
            reservation = 0
        raise
    finally:
        await _thread_to_completion(response.close)


async def _thread_to_completion(func, *args):
    """Cancellation-safe to_thread: retain global memory reservations until I/O ends."""
    task = asyncio.create_task(asyncio.to_thread(func, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        try:
            await task
        except Exception:
            pass
        raise


def _attrs(s):
    return {m.group(1): m.group(2).strip('"') for m in re.finditer(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)', s)}


def _load_playlist(url, timeout):
    raw = _request(url, timeout, max_bytes=8 * 1024 * 1024).decode("utf-8-sig", "replace")
    lines = [x.strip() for x in raw.splitlines() if x.strip()]
    if not lines or lines[0] != "#EXTM3U":
        raise RuntimeError("服务器返回的内容不是有效的 HLS 播放列表")

    variants = []
    for i, line in enumerate(lines):
        if line.startswith("#EXT-X-STREAM-INF:"):
            attrs = _attrs(line.split(":", 1)[1])
            if i + 1 < len(lines) and not lines[i + 1].startswith("#"):
                variants.append((int(attrs.get("BANDWIDTH", "0")), _resolve(url, lines[i + 1])))
    if variants:
        # Choose the highest-bandwidth variant, matching the previous implementation.
        return _load_playlist(max(variants)[1], timeout)

    seq = 0
    target = 6.0
    duration = None
    method = "NONE"
    key_uri = None
    iv = None
    byte_range = None
    discontinuity = False
    segments = []
    range_ends = {}

    if any(x.startswith("#EXT-X-MAP:") for x in lines):
        raise RuntimeError("检测到 fMP4/CMAF 初始化段；当前原始 TS 引擎仅支持 MPEG-TS 分片")

    for line in lines:
        if line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            try:
                seq = int(line.split(":", 1)[1])
            except ValueError:
                pass
        elif line.startswith("#EXT-X-TARGETDURATION:"):
            try:
                target = float(line.split(":", 1)[1])
            except ValueError:
                pass
        elif line.startswith("#EXT-X-KEY:"):
            attrs = _attrs(line.split(":", 1)[1])
            method = attrs.get("METHOD", "NONE").upper()
            key_uri = _resolve(url, attrs["URI"]) if attrs.get("URI") else None
            iv_text = attrs.get("IV")
            iv = bytes.fromhex(iv_text[2:].zfill(32)) if iv_text and iv_text.lower().startswith("0x") else None
        elif line.startswith("#EXT-X-BYTERANGE:"):
            byte_range = line.split(":", 1)[1]
        elif line == "#EXT-X-DISCONTINUITY":
            discontinuity = True
        elif line.startswith("#EXTINF:"):
            try:
                duration = float(line.split(":", 1)[1].split(",", 1)[0])
            except ValueError:
                duration = target
        elif not line.startswith("#") and duration is not None:
            segment_url = _resolve(url, line)
            resolved_range = byte_range
            if byte_range:
                match = re.match(r"(\d+)(?:@(\d+))?", byte_range)
                if match:
                    length = int(match.group(1))
                    offset = int(match.group(2)) if match.group(2) else range_ends.get(segment_url, 0)
                    resolved_range = f"{length}@{offset}"
                    range_ends[segment_url] = offset + length
            segments.append(Segment(
                seq + len(segments), segment_url, duration, method, key_uri, iv,
                resolved_range, discontinuity
            ))
            duration = None
            byte_range = None
            discontinuity = False

    return {
        "segments": segments,
        "target": max(1.0, target),
        "endlist": "#EXT-X-ENDLIST" in lines,
        "media_sequence": seq,
    }


def _decrypt(data, segment, key_cache, timeout):
    if segment.key_method in ("NONE", ""):
        return data
    if segment.key_method != "AES-128" or not segment.key_uri:
        raise RuntimeError(f"暂不支持 HLS 加密方式：{segment.key_method}")
    if segment.key_uri not in key_cache:
        key_cache[segment.key_uri] = bytes(_request(segment.key_uri, timeout, max_bytes=1024 * 1024))
    key = key_cache[segment.key_uri]
    if len(key) != 16:
        raise RuntimeError("HLS AES-128 密钥长度不是 16 字节")
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    decryptor = Cipher(
        algorithms.AES(key), modes.CBC(segment.iv or segment.seq.to_bytes(16, "big"))
    ).decryptor()
    # update_into writes directly into one preallocated output buffer. This avoids
    # holding raw bytes + update() output + concatenated output simultaneously.
    output = bytearray(len(data) + 15)
    written = decryptor.update_into(data, output)
    tail = decryptor.finalize()
    if tail:
        output[written:written + len(tail)] = tail
        written += len(tail)
    plain = memoryview(output)[:written]
    if len(plain):
        padding = plain[-1]
        if 1 <= padding <= 16 and bytes(plain[-padding:]) == bytes([padding]) * padding:
            plain = plain[:-padding]
    return plain


def _validate_ts(data):
    if not data:
        raise RuntimeError("分片为空")
    if len(data) < 188:
        raise RuntimeError("TS 分片不足一个 188 字节数据包")
    if len(data) % 188:
        raise RuntimeError(f"TS 分片长度不是 188 字节整数倍（{len(data)} bytes），疑似下载不完整")
    # Validate packet sync bytes, not codec/media integrity.
    if any(data[offset] != 0x47 for offset in range(0, len(data), 188)):
        raise RuntimeError("TS 分片内部存在无效同步字节")


# HLS payload memory is controlled by a weighted byte budget. The default is
# 512 MiB; actual segment sizes are charged while downloading and until ordered write.
_RETRY_BACKOFF_BASE = 0.8
_GLOBAL_PAYLOAD_BUDGET = AsyncByteBudget(512 * 1024 * 1024)
_GLOBAL_PENDING_SLOTS = asyncio.Semaphore(18)
_PER_CHANNEL_QUEUE_LIMIT = 18
_RUNTIME_TASKS = {}
_RUNTIME_TOTALS = {
    "queue_full_events": 0,
    "pending_slot_waits": 0,
    "payload_slot_waits": 0,
    "pending_wait_ms": 0.0,
    "payload_wait_ms": 0.0,
    "write_count": 0,
    "write_total_ms": 0.0,
    "write_max_ms": 0.0,
}


def _reset_runtime_totals():
    for key in _RUNTIME_TOTALS:
        _RUNTIME_TOTALS[key] = 0.0 if key.endswith("_ms") else 0


def get_runtime_stats():
    """Return a live-only aggregate snapshot; idle sessions expose no stale counters."""
    tasks = list(_RUNTIME_TASKS.values())
    def total(key):
        return sum(int(item.get(key, 0)) for item in tasks)
    totals = _RUNTIME_TOTALS if tasks else {key: 0 for key in _RUNTIME_TOTALS}
    write_count = totals["write_count"]
    return {
        "active_hls_tasks": len(tasks),
        "active_downloads": total("active_downloads"),
        "workers_waiting_payload": total("workers_waiting_payload"),
        "queued_downloads": total("queued_downloads"),
        "waiting_write": total("waiting_write"),
        "global_pending_used": total("pending_reserved"),
        "global_pending_limit": max(0, _GLOBAL_PENDING_SLOTS._value + total("pending_reserved")),
        "global_payload_used": _GLOBAL_PAYLOAD_BUDGET.used,
        "global_payload_limit": _GLOBAL_PAYLOAD_BUDGET.limit,
        "global_payload_used_mb": round(_GLOBAL_PAYLOAD_BUDGET.used / 1048576, 2),
        "global_payload_limit_mb": round(_GLOBAL_PAYLOAD_BUDGET.limit / 1048576, 2),
        "per_channel_queue_used": total("queued_downloads"),
        "per_channel_queue_limit": sum(int(item.get("queue_limit", 18)) for item in tasks),
        "queue_full_events": totals["queue_full_events"],
        "pending_slot_waits": totals["pending_slot_waits"],
        "payload_slot_waits": totals["payload_slot_waits"],
        "payload_budget_waits": totals["payload_slot_waits"],
        "pending_wait_ms": round(totals["pending_wait_ms"], 1),
        "payload_wait_ms": round(totals["payload_wait_ms"], 1),
        "payload_budget_wait_ms": round(totals["payload_wait_ms"], 1),
        "write_count": write_count,
        "write_avg_ms": round(totals["write_total_ms"] / write_count, 2) if write_count else 0,
        "write_max_ms": round(totals["write_max_ms"], 2),
        "tasks": [dict(item) for item in tasks],
        "sampled_at": time.time(),
    }

def configure_global_limits(buffer_mb=512, queue_limit=18, per_channel_queue_limit=18):
    global _GLOBAL_PAYLOAD_BUDGET, _GLOBAL_PENDING_SLOTS, _PER_CHANNEL_QUEUE_LIMIT
    # Queue capacity is read from persisted system settings. The UI/API validate
    # the supported range; do not silently clamp a configured global value to 18.
    # Minimum 128 MiB accommodates one maximum-size AES-128 segment plus transform overhead.
    _GLOBAL_PAYLOAD_BUDGET = AsyncByteBudget(max(128, min(2048, int(buffer_mb))) * 1024 * 1024)
    _PER_CHANNEL_QUEUE_LIMIT = max(1, min(18, int(per_channel_queue_limit)))
    _GLOBAL_PENDING_SLOTS = asyncio.Semaphore(max(1, int(queue_limit)))

async def record_hls_raw(source, rid, output_path, end_at, stop_event, append_log, max_restarts=20, pause_event=None, workers_per_channel=3):
    """Poll playlists continuously, download segments concurrently, write in sequence order."""
    import os

    output_path.parent.mkdir(parents=True, exist_ok=True)
    request_timeout = 12
    playlist_failures = 0
    total_bytes = 0
    media_seconds = 0.0
    key_cache = {}
    playlist_url = source["url"]

    # Conservative defaults for DS224+: bounded memory and three simultaneous requests.
    worker_count = max(1, min(12, int(workers_per_channel)))
    max_queued = _PER_CHANNEL_QUEUE_LIMIT
    max_buffered_results = _PER_CHANNEL_QUEUE_LIMIT
    # Number of total download batches (initial batch + one playlist-confirmed retry).
    max_batches_per_segment = 2
    queue = asyncio.Queue(maxsize=max_queued)
    scheduled = set()
    downloaded = set()
    results = {}                 # seq -> (bytes | None, error | None, Segment)
    segment_meta = {}            # seq -> Segment
    batch_failures = {}
    retry_exhausted_reported = set()
    terminal_failed = set()
    active_tasks = set()
    payload_reserved = {}
    pending_reserved = set()
    latest_min_seq = None
    latest_max_seq = None
    next_to_write = None
    source_endlist = False
    reason = "retry_exhausted"
    last_playlist = None
    last_gap_report = None
    stats = {
        "rid": rid,
        "active_downloads": 0, "workers_waiting_payload": 0,
        "queued_downloads": 0, "waiting_write": 0,
        "pending_reserved": 0, "payload_reserved": 0,
        "queue_limit": max_queued,
        "source_name": source.get("name") or source.get("source_name") or str(rid),
        "last_write_at": time.time(),
        "stalled": False,
        "last_playlist_success_at": None,
        "last_playlist_error_at": None,
        "playlist_failures": 0,
        "latest_playlist_min_seq": None,
        "latest_playlist_max_seq": None,
    }
    queue_blocked = set()
    pending_wait_started = {}
    _RUNTIME_TASKS[rid] = stats
    _monitor_write("task_start", rid=rid, channel=stats["source_name"],
                   host=urllib.parse.urlsplit(playlist_url).hostname)

    def publish_stats():
        now = time.time()
        stats["queued_downloads"] = queue.qsize()
        stats["waiting_write"] = sum(1 for data, error, _segment in results.values() if data is not None)
        stats["pending_reserved"] = len(pending_reserved)
        stats["payload_reserved"] = sum(payload_reserved.values())
        if now - float(stats.get("last_write_at", now)) >= 30 and not stats.get("stalled"):
            stats["stalled"] = True
            _monitor_write("write_stalled", rid=rid, channel=stats["source_name"],
                           queued=stats["queued_downloads"], waiting_write=stats["waiting_write"],
                           pending_reserved=stats["pending_reserved"], payload_reserved=stats["payload_reserved"])
        _monitor_snapshot_if_due()

    async def release_sequence_resources(seq, remove_result=True):
        # All resource reservations are tied to a sequence and must be released
        # exactly once whenever the ordered writer abandons that sequence.
        item = results.pop(seq, None) if remove_result else None
        if seq in payload_reserved:
            await _GLOBAL_PAYLOAD_BUDGET.release(payload_reserved.pop(seq))
        if seq in pending_reserved:
            pending_reserved.discard(seq)
            _GLOBAL_PENDING_SLOTS.release()
        segment_meta.pop(seq, None)
        batch_failures.pop(seq, None)
        retry_exhausted_reported.discard(seq)
        terminal_failed.discard(seq)
        queue_blocked.discard(seq)
        wait_started = pending_wait_started.pop(seq, None)
        if wait_started is not None:
            _RUNTIME_TOTALS["pending_wait_ms"] += (time.monotonic() - wait_started) * 1000
        if item is not None:
            del item
        publish_stats()

    async def fetch_worker(worker_id):
        while True:
            segment = await queue.get()
            publish_stats()
            if segment is None:
                queue.task_done()
                return
            if pause_event is not None:
                await pause_event.wait()
            error = None
            data = None
            reserved_bytes = 0
            # Each segment gets three short attempts. This never blocks playlist
            # polling or other workers; failed heads are skipped only after expiry.
            for attempt in range(1, 4):
                if stop_event.is_set():
                    error = RuntimeError("用户停止录制")
                    break
                try:
                    stats["active_downloads"] += 1
                    publish_stats()
                    try:
                        raw, reserved_bytes, payload_wait_ms = await _download_segment_budgeted(
                            segment, request_timeout, key_cache, stats, publish_stats
                        )
                    finally:
                        stats["active_downloads"] = max(0, stats["active_downloads"] - 1)
                        publish_stats()
                    data = raw
                    error = None
                    break
                except Exception as exc:
                    error = exc
                    status = getattr(exc, "code", None)
                    # A 404/410 is an explicit origin response, not a transient
                    # transport timeout. Do not hammer the same stale URL three times;
                    # the playlist scheduler may allow one recheck if it is still listed.
                    permanent_http_error = (
                        status in (404, 410)
                        or (isinstance(status, int) and 400 <= status < 500 and status not in (408, 429))
                    )
                    if permanent_http_error:
                        append_log(rid, f"分片 {segment.seq} 返回 HTTP {status}：暂不重复请求，等待播放列表确认该分片是否仍有效")
                        _monitor_event_limited(
                            f"segment_http_{rid}_{segment.seq}", interval=5.0,
                            rid=rid, channel=stats["source_name"], sequence=segment.seq,
                            status=status, url_host=urllib.parse.urlsplit(segment.url).hostname,
                        )
                        break
                    append_log(rid, f"分片 {segment.seq} 下载/校验失败，第 {attempt}/3 次：{str(exc)[:180]}")
                    if attempt < 3:
                        # Exponential retry spacing avoids hammering an unstable CDN.
                        # Keep the total delay bounded so live segments can still be recovered.
                        retry_delay = min(3.0, _RETRY_BACKOFF_BASE * (2 ** (attempt - 1))) + random.uniform(0.0, 0.35)
                        try:
                            await asyncio.wait_for(stop_event.wait(), timeout=retry_delay)
                        except asyncio.TimeoutError:
                            pass
            results[segment.seq] = (data, error, segment)
            scheduled.discard(segment.seq)
            if data is not None and reserved_bytes:
                payload_reserved[segment.seq] = reserved_bytes
            elif reserved_bytes:
                await _GLOBAL_PAYLOAD_BUDGET.release(reserved_bytes)
            publish_stats()
            queue.task_done()
            publish_stats()

    workers = [asyncio.create_task(fetch_worker(i + 1)) for i in range(worker_count)]

    async def enqueue_segment(segment):
        # Remember every segment as soon as it is advertised. A temporarily full
        # global queue is backpressure, not evidence that the playlist has a gap.
        segment_meta[segment.seq] = segment
        if segment.seq in downloaded or segment.seq in scheduled:
            return False
        if segment.seq in results:
            # Failed results are reconsidered by the retry scheduler below.
            return False
        if batch_failures.get(segment.seq, 0) >= max_batches_per_segment:
            return False
        if queue.full() or len(results) >= max_buffered_results:
            if segment.seq not in queue_blocked:
                queue_blocked.add(segment.seq)
                _RUNTIME_TOTALS["queue_full_events"] += 1
                _monitor_event_limited(
                    f"queue_backpressure:{rid}", interval=30.0,
                    rid=rid, channel=stats["source_name"], sequence=segment.seq,
                    reason="queue_or_result_buffer_full",
                    queue_size=queue.qsize(), result_buffer=len(results),
                    pending_reserved=len(pending_reserved), pending_limit=max_queued,
                    queue_limit=max_queued, result_limit=max_buffered_results,
                )
            return False
        if segment.seq not in pending_reserved:
            # The per-channel limit covers the complete segment lifecycle:
            # queued + downloading + completed/waiting for ordered write.
            # queue.maxsize and len(results) alone are not sufficient because
            # workers can complete concurrently while the playlist loop is waiting.
            if len(pending_reserved) >= max_queued:
                if segment.seq not in queue_blocked:
                    queue_blocked.add(segment.seq)
                    _RUNTIME_TOTALS["queue_full_events"] += 1
                    _monitor_event_limited(
                        f"queue_backpressure:{rid}", interval=30.0,
                        rid=rid, channel=stats["source_name"], sequence=segment.seq,
                        reason="per_channel_pending_limit",
                        pending_reserved=len(pending_reserved), pending_limit=max_queued,
                        queue_size=queue.qsize(), result_buffer=len(results),
                    )
                return False
            wait_started = pending_wait_started.get(segment.seq)
            if wait_started is None:
                wait_started = time.monotonic()
            try:
                await asyncio.wait_for(_GLOBAL_PENDING_SLOTS.acquire(), timeout=0.02)
            except asyncio.TimeoutError:
                if segment.seq not in pending_wait_started:
                    pending_wait_started[segment.seq] = wait_started
                    _RUNTIME_TOTALS["pending_slot_waits"] += 1
                    _monitor_event_limited(
                        f"pending_wait:{rid}", interval=30.0,
                        rid=rid, channel=stats["source_name"], sequence=segment.seq,
                        pending_used=get_runtime_stats()["global_pending_used"],
                    )
                return False
            pending_wait_ms = (time.monotonic() - wait_started) * 1000
            if segment.seq in pending_wait_started:
                pending_wait_started.pop(segment.seq, None)
                _RUNTIME_TOTALS["pending_wait_ms"] += pending_wait_ms
            elif pending_wait_ms > 10:
                _RUNTIME_TOTALS["pending_slot_waits"] += 1
                _RUNTIME_TOTALS["pending_wait_ms"] += pending_wait_ms
            pending_reserved.add(segment.seq)
        segment_meta[segment.seq] = segment
        scheduled.add(segment.seq)
        was_queue_blocked = segment.seq in queue_blocked
        queue_blocked.discard(segment.seq)
        if was_queue_blocked:
            _monitor_write("queue_backpressure_recovered", rid=rid, channel=stats["source_name"],
                           sequence=segment.seq, queue_size=queue.qsize(), result_buffer=len(results))
        queue.put_nowait(segment)
        publish_stats()
        return True

    async def write_ready(out):
        nonlocal total_bytes, media_seconds, next_to_write, last_gap_report
        wrote = 0
        while next_to_write is not None:
            item = results.get(next_to_write)
            if item is None:
                break
            data, error, segment = item
            if data is None:
                # Failed segments are held while still advertised. If the origin
                # slides past them, the caller below records and skips the gap.
                break
            data_len = len(data)
            write_started = time.perf_counter()
            await asyncio.to_thread(out.write, data)
            write_ms = (time.perf_counter() - write_started) * 1000
            stats["last_write_at"] = time.time()
            if stats.get("stalled"):
                stats["stalled"] = False
                _monitor_write("write_recovered", rid=rid, channel=stats["source_name"],
                               sequence=segment.seq, write_ms=round(write_ms, 2))
            _RUNTIME_TOTALS["write_count"] += 1
            _RUNTIME_TOTALS["write_total_ms"] += write_ms
            _RUNTIME_TOTALS["write_max_ms"] = max(_RUNTIME_TOTALS["write_max_ms"], write_ms)
            downloaded.add(next_to_write)
            results.pop(next_to_write, None)
            if next_to_write in pending_reserved:
                pending_reserved.discard(next_to_write); _GLOBAL_PENDING_SLOTS.release()
            segment_meta.pop(next_to_write, None)
            batch_failures.pop(next_to_write, None)
            total_bytes += data_len
            media_seconds += segment.duration
            if segment.discontinuity:
                append_log(rid, f"发现 EXT-X-DISCONTINUITY，序号 {segment.seq}；保留原始 TS 字节，不重编码")
            append_log(rid, f"原始 TS 分片顺序写入：seq={segment.seq}，{data_len} bytes，累计={total_bytes} bytes")
            del data, item  # drop all Python references before returning these bytes to the budget
            if next_to_write in payload_reserved:
                await _GLOBAL_PAYLOAD_BUDGET.release(payload_reserved.pop(next_to_write))
            next_to_write += 1
            wrote += 1
            last_gap_report = None
            publish_stats()
        return wrote

    try:
        with output_path.open("ab", buffering=0) as out:
            while not stop_event.is_set():
                while pause_event is not None and not pause_event.is_set():
                    deadline = end_at() if callable(end_at) else end_at
                    if stop_event.is_set() or (deadline is not None and time.time() >= deadline):
                        break
                    try: await asyncio.wait_for(pause_event.wait(), timeout=1)
                    except asyncio.TimeoutError: pass
                deadline = end_at() if callable(end_at) else end_at
                if deadline is not None and time.time() >= deadline:
                    reason = "planned_end"
                    break

                try:
                    playlist = await asyncio.to_thread(_load_playlist, playlist_url, request_timeout)
                    playlist_failures = 0
                    last_playlist = playlist
                    stats["last_playlist_success_at"] = time.time()
                    stats["playlist_failures"] = 0
                    if playlist["segments"]:
                        stats["latest_playlist_min_seq"] = playlist["segments"][0].seq
                        stats["latest_playlist_max_seq"] = playlist["segments"][-1].seq
                except Exception as exc:
                    playlist_failures += 1
                    stats["playlist_failures"] = playlist_failures
                    stats["last_playlist_error_at"] = time.time()
                    append_log(rid, f"HLS 播放列表获取失败（{playlist_failures}/{max_restarts}）：{str(exc)[:240]}；已发现分片继续由下载队列处理")
                    _monitor_event_limited(
                        f"playlist_error:{rid}", interval=60.0,
                        rid=rid, channel=stats["source_name"], failures=playlist_failures,
                        error=str(exc)[:160],
                    )
                    if playlist_failures >= max_restarts:
                        reason = "retry_exhausted"
                        break
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=min(5.0, 0.5 * (2 ** min(playlist_failures, 3))))
                    except asyncio.TimeoutError:
                        pass
                    continue

                segments = playlist["segments"]
                source_endlist = playlist["endlist"]
                if segments:
                    current_min = segments[0].seq
                    current_max = segments[-1].seq
                    latest_min_seq = current_min if latest_min_seq is None else max(latest_min_seq, current_min)
                    latest_max_seq = current_max if latest_max_seq is None else max(latest_max_seq, current_max)
                    if next_to_write is None:
                        next_to_write = current_min
                        append_log(rid, f"HLS 初始化：起始序号={next_to_write}，当前播放列表分片数={len(segments)}，并发下载={worker_count}")

                    # Failed segments are retried only while still advertised by the
                    # latest successful playlist. Expired live-window URLs are not retried.

                    # Advance an expired head one sequence at a time. Do not drop
                    # later segments that were already downloaded successfully while
                    # an earlier request was retrying: write_ready() will flush them
                    # in order immediately after the missing head is skipped.
                    while next_to_write < current_min:
                        if next_to_write in scheduled:
                            break
                        head = results.get(next_to_write)
                        if head is not None and head[0] is not None:
                            await write_ready(out)
                            continue

                        old_segment = segment_meta.get(next_to_write)
                        if head is not None and head[0] is None:
                            # The latest successful playlist no longer advertises this
                            # sequence. A retry of its old URL cannot recover a segment
                            # that has left the live window; release it and move on.
                            results.pop(next_to_write, None)
                            if next_to_write in payload_reserved:
                                await _GLOBAL_PAYLOAD_BUDGET.release(payload_reserved.pop(next_to_write))

                        elif old_segment is not None:
                            # This sequence was discovered but never entered the worker
                            # queue. It is already outside the current live window, so
                            # do not enqueue its stale URL; release its reservation below.
                            pass

                        missing_seq = next_to_write
                        if old_segment is not None and missing_seq not in scheduled:
                            append_log(rid, f"分片 {missing_seq} 已离开直播窗口且无法及时重新排队；释放其缓存/待处理名额后跳过")
                        else:
                            append_log(rid, f"丢失分片：seq={missing_seq}；该分片已无法取得，释放资源后继续处理后续序号")
                        await release_sequence_resources(missing_seq)
                        next_to_write += 1
                        await write_ready(out)

                    # Keep discovering/enqueueing new segments even while earlier
                    # segment requests are retrying in the worker pool.
                    for segment in segments:
                        if next_to_write is not None and segment.seq < next_to_write:
                            continue
                        # Do not jump the ordered writer when enqueue_segment returns
                        # False: that can simply mean the shared queue/cache is full.
                        # The segment metadata is retained and retried on later polls.
                        segment_meta[segment.seq] = segment
                        await enqueue_segment(segment)

                    # Retry a failed segment while it remains in the current live
                    # window. Retries are scheduled independently of new segments.
                    current_by_seq = {s.seq: s for s in segments}
                    for seq, (data, error, old_segment) in list(results.items()):
                        if data is None and seq in current_by_seq and seq not in scheduled:
                            # Requeue only while the latest successful playlist still
                            # advertises this exact sequence. This gives transient
                            # failures and a stale-edge 404 one bounded recovery chance.
                            batches = batch_failures.get(seq, 0)
                            if batches + 1 < max_batches_per_segment:
                                batch_failures[seq] = batches + 1
                                results.pop(seq, None)
                                await enqueue_segment(current_by_seq[seq])
                            else:
                                if seq not in retry_exhausted_reported:
                                    retry_exhausted_reported.add(seq)
                                    append_log(rid, f"分片 {seq} 已完成 {batches} 轮补救仍失败；等待直播窗口滑过后释放并记录缺口")
                                # ENDLIST/VOD playlists do not slide. Once the bounded
                                # retry is exhausted, mark the failed sequence terminal
                                # so it cannot block the ordered writer forever.
                                if source_endlist:
                                    terminal_failed.add(seq)

                    await write_ready(out)
                    if source_endlist:
                        while next_to_write in terminal_failed and next_to_write not in scheduled:
                            failed_seq = next_to_write
                            append_log(rid, f"点播播放列表已结束，分片 {failed_seq} 补救失败；释放资源并跳过该缺口")
                            await release_sequence_resources(failed_seq)
                            next_to_write += 1
                            await write_ready(out)

                publish_stats()
                if source_endlist:
                    # VOD/endlist: continue until every discovered segment is either
                    # written or irrecoverably failed; then finish.
                    unfinished = bool(scheduled or results)
                    if not unfinished:
                        reason = "source_end"
                        break

                deadline = end_at() if callable(end_at) else end_at
                if deadline is not None and time.time() >= deadline:
                    reason = "planned_end"
                    break

                # Refresh faster than the former target/2 (up to 5s) cadence.
                # The playlist loop is independent from segment HTTP requests.
                refresh_delay = max(0.5, min(2.0, playlist["target"] / 3.0))
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=refresh_delay)
                except asyncio.TimeoutError:
                    pass

            if stop_event.is_set():
                reason = "stopped"
            # On planned completion, briefly drain already-discovered work so the
            # recording does not discard the tail merely because the timer expired.
            if reason == "planned_end" and not stop_event.is_set():
                try:
                    await asyncio.wait_for(queue.join(), timeout=10.0)
                except asyncio.TimeoutError:
                    append_log(rid, "计划录制时间已到：等待分片队列超时，保留已完成分片并结束")
            # Flush all completed data in sequence order. On manual stop / drain
            # timeout, skip only unresolved sequence gaps; never reorder bytes.
            await write_ready(out)
            while next_to_write is not None:
                available = [seq for seq, item in results.items() if item[0] is not None and seq >= next_to_write]
                if not available:
                    break
                next_available = min(available)
                if next_available > next_to_write:
                    append_log(rid, f"结束收尾：跳过尚未完成的分片 {next_to_write}–{next_available - 1}，按序写入已完成分片")
                    next_to_write = next_available
                if await write_ready(out) == 0:
                    break
            out.flush()
            # The closed file is synchronized during the idle postcheck.
    finally:
        _monitor_write("task_stop", rid=rid, channel=stats["source_name"],
                       reason=reason, bytes_written=total_bytes,
                       task_stats=dict(stats), session_totals=dict(_RUNTIME_TOTALS),
                       global_pending_used=sum(int(item.get("pending_reserved", 0)) for item in _RUNTIME_TASKS.values()),
                       global_payload_used=_GLOBAL_PAYLOAD_BUDGET.used,
                       pending_remaining=len(pending_reserved),
                       payload_remaining=sum(payload_reserved.values()))
        for seq in list(pending_reserved):
            pending_reserved.discard(seq); _GLOBAL_PENDING_SLOTS.release()
        for seq, amount in list(payload_reserved.items()):
            payload_reserved.pop(seq, None)
            await _GLOBAL_PAYLOAD_BUDGET.release(amount)
        for task in workers:
            task.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
        _RUNTIME_TASKS.pop(rid, None)
        _monitor_write("task_cleanup", rid=rid, channel=stats["source_name"],
                       pending_remaining=len(pending_reserved),
                       payload_remaining=sum(payload_reserved.values()),
                       active_hls_tasks=len(_RUNTIME_TASKS), session_totals=dict(_RUNTIME_TOTALS))
        # A new idle period starts with a clean dashboard; the final values have
        # already been persisted in task_stop/task_cleanup JSONL records.
        if not _RUNTIME_TASKS:
            _reset_runtime_totals()

    append_log(rid, f"HLS 并行原始分片录制结束：成功分片={len(downloaded)}，累计={total_bytes} bytes，分片时长合计={media_seconds:.1f}s，原因={reason}，并发={worker_count}")
    return total_bytes, reason, len(downloaded), media_seconds
