"""Concurrent raw-HLS MPEG-TS recorder.

Playlist polling, segment fetching/retries and ordered file writing are independent.
Media bytes are never decoded or transcoded.
"""
import asyncio
import re
import time
import urllib.request
import urllib.parse
from dataclasses import dataclass
from typing import Optional
from .monitoring import update_hls_state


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
        "User-Agent": "LiveRecorder/1.0.0-beta.2",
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
                raise RuntimeError("单个 HLS 分片超过 64 MiB，已拒绝以避免内存占用过高")
            data.extend(chunk)
        return data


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


# Reserve 128 MiB per in-flight/result segment: 64 MiB compressed payload plus
# transient AES/decryption and Python object overhead. Four slots bound payload work.
_GLOBAL_PAYLOAD_LIMIT = 4
_GLOBAL_PENDING_LIMIT = 18
_GLOBAL_PAYLOAD_SLOTS = asyncio.Semaphore(_GLOBAL_PAYLOAD_LIMIT)
_GLOBAL_PENDING_SLOTS = asyncio.Semaphore(_GLOBAL_PENDING_LIMIT)

def configure_global_limits(buffer_mb=512, queue_limit=18):
    global _GLOBAL_PAYLOAD_SLOTS, _GLOBAL_PENDING_SLOTS, _GLOBAL_PAYLOAD_LIMIT, _GLOBAL_PENDING_LIMIT
    # A segment is limited to 64 MiB. Reserve 128 MiB for payload plus transform
    # overhead, and hold the reservation until ordered disk write completes.
    slots=max(1,min(16,int(buffer_mb)//128))
    _GLOBAL_PAYLOAD_LIMIT=slots
    _GLOBAL_PENDING_LIMIT=max(1,min(256,int(queue_limit)))
    _GLOBAL_PAYLOAD_SLOTS=asyncio.Semaphore(_GLOBAL_PAYLOAD_LIMIT)
    _GLOBAL_PENDING_SLOTS=asyncio.Semaphore(_GLOBAL_PENDING_LIMIT)

async def record_hls_raw(source, rid, output_path, end_at, stop_event, append_log, max_restarts=20, pause_event=None, workers_per_channel=3):
    """Poll playlists continuously, download segments concurrently, write in sequence order."""
    import os

    output_path.parent.mkdir(parents=True, exist_ok=True)
    request_timeout = 20
    playlist_failures = 0
    playlist_recoveries = 0
    total_bytes = 0
    media_seconds = 0.0
    key_cache = {}
    playlist_url = source["url"]

    # Conservative defaults for DS224+: bounded memory and three simultaneous requests.
    worker_count = max(1, min(12, int(workers_per_channel)))
    max_queued = 18
    max_buffered_results = 18
    max_batches_per_segment = 1
    queue = asyncio.Queue(maxsize=max_queued)
    scheduled = set()
    downloaded = set()
    results = {}                 # seq -> (bytes | None, error | None, Segment)
    segment_meta = {}            # seq -> Segment
    batch_failures = {}
    active_tasks = set()
    payload_reserved = set()
    pending_reserved = set()
    latest_min_seq = None
    latest_max_seq = None
    next_to_write = None
    source_endlist = False
    reason = "retry_exhausted"
    last_playlist = None
    last_gap_report = None
    downloading = set()
    waiting_for_buffer = set()
    pending_slot_waits = 0
    queue_backpressure_events = 0
    failed_segments = 0
    lost_segments = 0
    last_error = None
    last_playlist_at = None
    playlist_segment_count = 0

    def refresh_monitor(status="recording"):
        pending_write = sum(1 for data, error, segment in results.values() if data is not None)
        failed_waiting = sum(1 for data, error, segment in results.values() if data is None and error is not None)
        payload_used = max(0, _GLOBAL_PAYLOAD_LIMIT - getattr(_GLOBAL_PAYLOAD_SLOTS, "_value", _GLOBAL_PAYLOAD_LIMIT))
        pending_used = max(0, _GLOBAL_PENDING_LIMIT - getattr(_GLOBAL_PENDING_SLOTS, "_value", _GLOBAL_PENDING_LIMIT))
        update_hls_state(
            rid,
            channel=source.get("name") or rid,
            protocol=source.get("protocol", "M3U8"),
            status=status,
            workers=worker_count,
            active_downloads=len(downloading),
            buffer_waiting_workers=len(waiting_for_buffer),
            pending_slot_waits=pending_slot_waits,
            queue_backpressure_events=queue_backpressure_events,
            queue_size=queue.qsize(),
            queued_segments=queue.qsize(),
            pending_segments=len(pending_reserved),
            waiting_write_segments=pending_write,
            failed_waiting_segments=failed_waiting,
            downloaded_segments=len(downloaded),
            failed_segments=failed_segments,
            lost_segments=lost_segments,
            bytes_written=total_bytes,
            media_seconds=media_seconds,
            playlist_segments=playlist_segment_count,
            playlist_min_seq=latest_min_seq,
            playlist_max_seq=latest_max_seq,
            next_to_write=next_to_write,
            playlist_failures=playlist_failures,
            playlist_recoveries=playlist_recoveries,
            last_playlist_at=last_playlist_at,
            last_error=last_error,
            global_payload_slots_used=payload_used,
            global_payload_slots_limit=_GLOBAL_PAYLOAD_LIMIT,
            global_payload_reserved_mb=payload_used * 128,
            global_pending_slots_used=pending_used,
            global_pending_slots_limit=_GLOBAL_PENDING_LIMIT,
            global_buffer_full=payload_used >= _GLOBAL_PAYLOAD_LIMIT,
            global_pending_full=pending_used >= _GLOBAL_PENDING_LIMIT,
            queue_backpressure_active=queue.full() or len(results) >= max_buffered_results,
            queue_limit=max_queued,
            updated_epoch=time.time(),
        )

    refresh_monitor()

    async def fetch_worker(worker_id):
        nonlocal failed_segments, last_error
        while True:
            segment = await queue.get()
            if segment is None:
                queue.task_done()
                return
            if pause_event is not None:
                await pause_event.wait()
            if getattr(_GLOBAL_PAYLOAD_SLOTS, "_value", 0) <= 0:
                waiting_for_buffer.add(segment.seq)
                refresh_monitor()
            await _GLOBAL_PAYLOAD_SLOTS.acquire()
            waiting_for_buffer.discard(segment.seq)
            payload_reserved.add(segment.seq)
            downloading.add(segment.seq)
            refresh_monitor()
            error = None
            data = None
            # Each segment gets three short attempts. This never blocks playlist
            # polling or other workers; failed heads are skipped only after expiry.
            for attempt in range(1, 4):
                if stop_event.is_set():
                    error = RuntimeError("用户停止录制")
                    break
                try:
                    raw = await _thread_to_completion(
                        _request, segment.url, request_timeout, segment.byte_range
                    )
                    raw = await _thread_to_completion(_decrypt, raw, segment, key_cache, request_timeout)
                    await _thread_to_completion(_validate_ts, raw)
                    data = raw
                    error = None
                    break
                except Exception as exc:
                    error = exc
                    append_log(rid, f"分片 {segment.seq} 下载/校验失败，第 {attempt}/3 次：{str(exc)[:180]}")
                    if attempt < 3:
                        try:
                            await asyncio.wait_for(stop_event.wait(), timeout=0.5 * attempt)
                        except asyncio.TimeoutError:
                            pass
            results[segment.seq] = (data, error, segment)
            scheduled.discard(segment.seq)
            downloading.discard(segment.seq)
            if data is None:
                failed_segments += 1
                last_error = str(error)[:240] if error else last_error
            if data is None and segment.seq in payload_reserved:
                payload_reserved.discard(segment.seq)
                _GLOBAL_PAYLOAD_SLOTS.release()
            queue.task_done()
            refresh_monitor()

    workers = [asyncio.create_task(fetch_worker(i + 1)) for i in range(worker_count)]

    async def enqueue_segment(segment):
        nonlocal pending_slot_waits, queue_backpressure_events
        if segment.seq in downloaded or segment.seq in scheduled:
            return False
        if segment.seq in results:
            # Failed results are reconsidered by the retry scheduler below.
            return False
        if batch_failures.get(segment.seq, 0) >= max_batches_per_segment:
            return False
        if queue.full() or len(results) >= max_buffered_results:
            queue_backpressure_events += 1
            refresh_monitor()
            return False
        if segment.seq not in pending_reserved:
            try:
                await asyncio.wait_for(_GLOBAL_PENDING_SLOTS.acquire(), timeout=0.01)
            except asyncio.TimeoutError:
                pending_slot_waits += 1
                refresh_monitor()
                return False
            pending_reserved.add(segment.seq)
        segment_meta[segment.seq] = segment
        scheduled.add(segment.seq)
        queue.put_nowait(segment)
        refresh_monitor()
        return True

    def write_ready(out):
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
            out.write(data)
            out.flush()
            downloaded.add(next_to_write)
            results.pop(next_to_write, None)
            if next_to_write in payload_reserved:
                payload_reserved.discard(next_to_write)
                _GLOBAL_PAYLOAD_SLOTS.release()
            if next_to_write in pending_reserved:
                pending_reserved.discard(next_to_write); _GLOBAL_PENDING_SLOTS.release()
            segment_meta.pop(next_to_write, None)
            batch_failures.pop(next_to_write, None)
            total_bytes += len(data)
            media_seconds += segment.duration
            if segment.discontinuity:
                append_log(rid, f"发现 EXT-X-DISCONTINUITY，序号 {segment.seq}；保留原始 TS 字节，不重编码")
            append_log(rid, f"原始 TS 分片顺序写入：seq={segment.seq}，{len(data)} bytes，累计={total_bytes} bytes")
            next_to_write += 1
            wrote += 1
            last_gap_report = None
        if wrote:
            refresh_monitor()
        return wrote

    try:
        with output_path.open("ab", buffering=0) as out:
            while not stop_event.is_set():
                if pause_event is not None:
                    await pause_event.wait()
                if end_at is not None and time.time() >= end_at:
                    reason = "planned_end"
                    break

                try:
                    playlist = await asyncio.to_thread(_load_playlist, playlist_url, request_timeout)
                    if playlist_failures > 0:
                        playlist_recoveries += 1
                    playlist_failures = 0
                    last_playlist = playlist
                    last_playlist_at = time.time()
                except Exception as exc:
                    playlist_failures += 1
                    last_error = str(exc)[:240]
                    refresh_monitor()
                    append_log(rid, f"HLS 播放列表获取失败（{playlist_failures}/{max_restarts}）：{str(exc)[:240]}")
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
                    playlist_segment_count = len(segments)
                    current_min = segments[0].seq
                    current_max = segments[-1].seq
                    latest_min_seq = current_min if latest_min_seq is None else max(latest_min_seq, current_min)
                    latest_max_seq = current_max if latest_max_seq is None else max(latest_max_seq, current_max)
                    if next_to_write is None:
                        next_to_write = current_min
                        append_log(rid, f"HLS 初始化：起始序号={next_to_write}，当前播放列表分片数={len(segments)}，并发下载={worker_count}")
                    refresh_monitor()

                    # HTTP 404/410 is terminal for this segment in practice. Once its
                    # three attempts are exhausted, release the head immediately so
                    # the bounded result buffer cannot stall ongoing live capture.
                    head_result = results.get(next_to_write) if next_to_write is not None else None
                    if head_result is not None and head_result[0] is None and head_result[1] is not None:
                        error_text = str(head_result[1])
                        if "404" in error_text or "410" in error_text:
                            append_log(rid, f"分片 {next_to_write} 返回 404/410 且重试耗尽；标记为缺失，继续写入后续已下载分片")
                            lost_segments += 1
                            results.pop(next_to_write, None)
                            if next_to_write in payload_reserved:
                                payload_reserved.discard(next_to_write); _GLOBAL_PAYLOAD_SLOTS.release()
                            if next_to_write in pending_reserved:
                                pending_reserved.discard(next_to_write); _GLOBAL_PENDING_SLOTS.release()
                            segment_meta.pop(next_to_write, None)
                            batch_failures.pop(next_to_write, None)
                            next_to_write += 1
                            write_ready(out)

                    # Advance an expired head one sequence at a time. Do not drop
                    # later segments that were already downloaded successfully while
                    # an earlier request was retrying: write_ready() will flush them
                    # in order immediately after the missing head is skipped.
                    while next_to_write < current_min:
                        if next_to_write in scheduled:
                            break
                        head = results.get(next_to_write)
                        if head is not None and head[0] is not None:
                            write_ready(out)
                            continue
                        old_segment = segment_meta.get(next_to_write)
                        if head is not None and head[0] is None:
                            results.pop(next_to_write, None)
                            if next_to_write in payload_reserved:
                                payload_reserved.discard(next_to_write); _GLOBAL_PAYLOAD_SLOTS.release()
                            if next_to_write in pending_reserved:
                                pending_reserved.discard(next_to_write); _GLOBAL_PENDING_SLOTS.release()
                        if old_segment is not None and batch_failures.get(next_to_write, 0) < max_batches_per_segment:
                            # Even after it leaves the playlist, try the remembered URL
                            # again; some origins keep old segment URLs alive. Count
                            # this as a retry batch so a permanently dead URL cannot loop forever.
                            batches = batch_failures.get(next_to_write, 0) + 1
                            batch_failures[next_to_write] = batches
                            if batches < max_batches_per_segment and await enqueue_segment(old_segment):
                                break
                        missing_seq = next_to_write
                        lost_segments += 1
                        append_log(rid, f"丢失分片：seq={missing_seq}；该分片已无法取得，继续处理后续序号")
                        refresh_monitor()
                        if missing_seq in payload_reserved:
                            payload_reserved.discard(missing_seq); _GLOBAL_PAYLOAD_SLOTS.release()
                        if missing_seq in pending_reserved:
                            pending_reserved.discard(missing_seq); _GLOBAL_PENDING_SLOTS.release()
                        segment_meta.pop(missing_seq, None)
                        batch_failures.pop(missing_seq, None)
                        next_to_write += 1
                        write_ready(out)

                    # Keep discovering/enqueueing new segments even while earlier
                    # segment requests are retrying in the worker pool.
                    for segment in segments:
                        if next_to_write is not None and segment.seq < next_to_write:
                            continue
                        if next_to_write is not None and segment.seq > next_to_write:
                            # A sequence hole in the playlist itself.
                            if next_to_write not in scheduled and next_to_write not in results:
                                gap_key = (next_to_write, segment.seq - 1)
                                if last_gap_report != gap_key:
                                    append_log(rid, f"播放列表序号不连续：缺少 {next_to_write}–{segment.seq - 1}")
                                    last_gap_report = gap_key
                                lost_segments += segment.seq - next_to_write
                                next_to_write = segment.seq
                                refresh_monitor()
                        await enqueue_segment(segment)

                    # Retry a failed segment while it remains in the current live
                    # window. Retries are scheduled independently of new segments.
                    current_by_seq = {s.seq: s for s in segments}
                    for seq, (data, error, old_segment) in list(results.items()):
                        if data is None and seq in current_by_seq and seq not in scheduled:
                            batches = batch_failures.get(seq, 0) + 1
                            batch_failures[seq] = batches
                            if batches < max_batches_per_segment:
                                results.pop(seq, None)
                                await enqueue_segment(current_by_seq[seq])
                            else:
                                append_log(rid, f"分片 {seq} 已完成 {batches} 轮重试仍失败；继续下载后续分片，等待其离开播放列表窗口")

                    # If the head segment has permanently failed and the playlist
                    # has moved beyond it, release the ordered writer.
                    if next_to_write is not None and next_to_write < current_min and next_to_write not in scheduled:
                        next_to_write = current_min

                    write_ready(out)

                refresh_monitor()
                if source_endlist:
                    # VOD/endlist: continue until every discovered segment is either
                    # written or irrecoverably failed; then finish.
                    unfinished = bool(scheduled or results)
                    if not unfinished:
                        reason = "source_end"
                        break

                if end_at is not None and time.time() >= end_at:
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
            write_ready(out)
            while next_to_write is not None:
                available = [seq for seq, item in results.items() if item[0] is not None and seq >= next_to_write]
                if not available:
                    break
                next_available = min(available)
                if next_available > next_to_write:
                    append_log(rid, f"结束收尾：跳过尚未完成的分片 {next_to_write}–{next_available - 1}，按序写入已完成分片")
                    next_to_write = next_available
                if write_ready(out) == 0:
                    break
            out.flush()
            os.fsync(out.fileno())
    finally:
        for seq in list(pending_reserved):
            pending_reserved.discard(seq); _GLOBAL_PENDING_SLOTS.release()
        for seq in list(payload_reserved):
            payload_reserved.discard(seq); _GLOBAL_PAYLOAD_SLOTS.release()
        for task in workers:
            task.cancel()
        await asyncio.gather(*workers, return_exceptions=True)

    append_log(rid, f"HLS 并行原始分片录制结束：成功分片={len(downloaded)}，累计={total_bytes} bytes，分片时长合计={media_seconds:.1f}s，原因={reason}，并发={worker_count}")
    refresh_monitor(status="finished")
    return total_bytes, reason, len(downloaded), media_seconds
