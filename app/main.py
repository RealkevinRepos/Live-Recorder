
import asyncio, gzip, html, json, logging, os, re, shutil, sqlite3, time, uuid, zipfile, urllib.request, urllib.error, io, subprocess, signal, math, shlex, socket, ssl, http.client, unicodedata, sys
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .ts_analyzer import analyze_ts
from .hls_raw import record_hls_raw, configure_global_limits
from .monitoring import (append_monitor_log, clear_hls_state, configure_monitoring, get_hls_states, list_monitor_log_dates, monitor_log_path, cleanup_monitor_logs)

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
RECORD_DIR = Path(os.getenv("RECORD_DIR", "/recordings"))
TZ_NAME = os.getenv("TZ", "Asia/Shanghai")
MAX_CONCURRENT = int(os.getenv("MAX_CONCURRENT", "0"))  # 0 = unlimited
LISTEN_PORT = int(os.getenv("LIVERECORDER_PORT", "8088"))
CONFIG_FILE = Path(os.getenv("LIVERECORDER_CONFIG_FILE", "")) if os.getenv("LIVERECORDER_CONFIG_FILE") else None
FFMPEG = os.getenv("FFMPEG", "/usr/bin/ffmpeg")
DB_PATH = DATA_DIR / "recorder.db"
LOG_DIR = DATA_DIR / "logs"
LOGO_DIR = DATA_DIR / "logos"
RECORD_LOG_DIR = DATA_DIR / "recording-logs"
SEGMENT_DIR = DATA_DIR / "segments"
ASSET_DIR = Path(__file__).resolve().parent
APP_VERSION = next((candidate.read_text(encoding="utf-8").strip() for candidate in (ASSET_DIR.parent / "VERSION", Path(sys.executable).resolve().parent / "VERSION", ASSET_DIR.parent.parent / "VERSION") if candidate.is_file()), "1.0.0-beta.2")
FFPROBE = os.getenv("FFPROBE", "ffprobe")
MAX_RESTARTS = max(1, min(100, int(os.getenv("MAX_RESTARTS", "20"))))
LIVE_IDLE_TIMEOUT = max(30, min(600, int(os.getenv("LIVE_IDLE_TIMEOUT", "120"))))
for p in (DATA_DIR, RECORD_DIR, LOG_DIR, LOGO_DIR, RECORD_LOG_DIR, SEGMENT_DIR):
    p.mkdir(parents=True, exist_ok=True)

logger = logging.getLogger("live-recorder")
logger.setLevel(getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO))
logger.handlers.clear()
fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
fh = TimedRotatingFileHandler(LOG_DIR / "app.log", when="midnight", backupCount=7, encoding="utf-8")
fh.setFormatter(fmt); logger.addHandler(fh)
sh = logging.StreamHandler(); sh.setFormatter(fmt); logger.addHandler(sh)
log = logger
TZ = ZoneInfo(TZ_NAME)
active = {}
active_processes = {}
stop_events = {}
pause_events = {}  # set = running; clear = paused
epg_sync_task = None
epg_sync_lock = asyncio.Lock()
active_lock = asyncio.Lock()
scheduler_task = None
monitor_task = None
recording_progress = {}

def db():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c

def cols(c, table):
    return {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS sources (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL,
          protocol TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS schedules (
          id TEXT PRIMARY KEY, source_id TEXT NOT NULL, name TEXT NOT NULL,
          repeat TEXT NOT NULL, start_time TEXT NOT NULL, start_date TEXT,
          weekdays TEXT, duration_minutes INTEGER NOT NULL,
          enabled INTEGER NOT NULL DEFAULT 1, next_run REAL, created_at TEXT NOT NULL,
          FOREIGN KEY(source_id) REFERENCES sources(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS recordings (
          id TEXT PRIMARY KEY, source_id TEXT, source_name TEXT NOT NULL,
          status TEXT NOT NULL, started_at TEXT NOT NULL, ended_at TEXT,
          output_path TEXT NOT NULL, error TEXT, trigger_type TEXT NOT NULL, end_at REAL,
          engine TEXT, started_epoch REAL, bytes_written INTEGER NOT NULL DEFAULT 0,
          actual_duration REAL, media_duration REAL, planned_duration REAL,
          segment_count INTEGER, quality_json TEXT
        );
        CREATE TABLE IF NOT EXISTS epg_programmes (
          id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id TEXT NOT NULL,
          start_ts REAL NOT NULL, stop_ts REAL NOT NULL, title TEXT NOT NULL,
          subtitle TEXT, description TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_epg_channel_time ON epg_programmes(channel_id,start_ts);
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS logo_subscriptions (
          id TEXT PRIMARY KEY, url TEXT NOT NULL, interval_hours INTEGER NOT NULL DEFAULT 24,
          enabled INTEGER NOT NULL DEFAULT 1, next_sync REAL NOT NULL DEFAULT 0,
          last_sync TEXT, last_error TEXT, created_at TEXT NOT NULL
        );
        """)
        sc = cols(c, "sources")
        migrations = {
          "group_name":"TEXT", "tvg_id":"TEXT", "tvg_name":"TEXT",
          "logo_url":"TEXT", "logo_path":"TEXT", "catchup":"TEXT",
          "catchup_source":"TEXT", "catchup_days":"INTEGER", "epg_channel_id":"TEXT"
        }
        for k,v in migrations.items():
            if k not in sc: c.execute(f"ALTER TABLE sources ADD COLUMN {k} {v}")
        rc = cols(c, "recordings")
        recording_migrations = {
            "end_at": "REAL",
            "engine": "TEXT",
            "started_epoch": "REAL",
            "bytes_written": "INTEGER NOT NULL DEFAULT 0",
            "actual_duration": "REAL",
            "media_duration": "REAL",
            "planned_duration": "REAL",
            "segment_count": "INTEGER",
            "quality_json": "TEXT"
        }
        for k, v in recording_migrations.items():
            if k not in rc:
                c.execute(f"ALTER TABLE recordings ADD COLUMN {k} {v}")
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('max_concurrent',?)", (str(MAX_CONCURRENT),))
        for key, value in (("hls_workers_per_channel","3"),("hls_global_buffer_mb","512"),("hls_global_queue","18"),("frontend_log_cache","100"),("epg_url",""),("epg_interval_hours","12"),("epg_next_sync","0"),("epg_last_sync",""),("epg_last_error","")):
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(key,value))
        if MAX_CONCURRENT == 0:
            c.execute("UPDATE settings SET value='0' WHERE key='max_concurrent' AND value='3'")

def read_runtime_config():
    if not CONFIG_FILE:
        return {}
    try:
        data = json.loads(CONFIG_FILE.read_text("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}

def write_runtime_config(updates):
    if not CONFIG_FILE:
        return
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = read_runtime_config()
    data.update(updates)
    tmp = CONFIG_FILE.with_suffix(CONFIG_FILE.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(CONFIG_FILE)

def setting_int(key, default=0):
    with db() as c:
        r=c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    try: return int(r["value"]) if r else default
    except: return default

def now_local(): return datetime.now(TZ)
def iso_now(): return now_local().isoformat(timespec="seconds")
def safe_name(v):
    v = re.sub(r'[^\w\u4e00-\u9fff.-]+', '_', str(v).strip(), flags=re.UNICODE)
    return v[:80] or "stream"
def detect_protocol(url):
    scheme=urlparse(url).scheme.lower()
    if scheme=="rtsp": return "RTSP"
    if scheme in ("http","https"): return "M3U8" if ".m3u8" in url.lower() else scheme.upper()
    raise ValueError("仅支持 RTSP、HTTP、HTTPS 地址")
def validate_url(url):
    url=url.strip(); p=urlparse(url)
    if p.scheme.lower() not in ("rtsp","http","https") or not p.netloc or any(x in url for x in ("\n","\r","\x00")):
        raise ValueError("请输入有效的 RTSP、HTTP 或 HTTPS 地址")
    return url

def get_source(sid):
    with db() as c: r=c.execute("SELECT * FROM sources WHERE id=?", (sid,)).fetchone()
    return dict(r) if r else None
def get_recording(rid):
    with db() as c: r=c.execute("SELECT * FROM recordings WHERE id=?", (rid,)).fetchone()
    return dict(r) if r else None
def update_recording(rid, **fields):
    if not fields: return
    with db() as c:
        c.execute("UPDATE recordings SET "+",".join(f"{k}=?" for k in fields)+" WHERE id=?", (*fields.values(),rid))
def count_running():
    with db() as c: return c.execute("SELECT COUNT(*) FROM recordings WHERE status IN ('recording','paused','stopping')").fetchone()[0]

def request_process_stop(proc):
    """Stop a child process using a signal supported by the current platform."""
    if os.name == "nt":
        # FFmpeg is spawned in its own process group so CTRL_BREAK lets it flush TS output.
        proc.send_signal(signal.CTRL_BREAK_EVENT)
    else:
        proc.send_signal(signal.SIGINT)

def parse_m3u(raw):
    text=None
    for enc in ("utf-8-sig","gb18030","big5","utf-16"):
        try: text=raw.decode(enc); break
        except UnicodeDecodeError: pass
    if text is None: text=raw.decode("utf-8","replace")
    lines=[x.strip() for x in text.replace("\r\n","\n").replace("\r","\n").split("\n")]
    result=[]; pending=None
    attr_re=re.compile(r'([\w-]+)="([^"]*)"')
    for line in lines:
        if not line: continue
        if line.startswith("#EXTINF:"):
            left,_,name=line.partition(",")
            attrs=dict(attr_re.findall(left))
            pending={"name":name.strip() or "未命名频道","tvg_id":attrs.get("tvg-id","").strip(),
                     "tvg_name":attrs.get("tvg-name","").strip(),"logo_url":attrs.get("tvg-logo","").strip(),
                     "group_name":attrs.get("group-title","").strip(),"catchup":attrs.get("catchup","").strip(),
                     "catchup_source":attrs.get("catchup-source","").strip(),
                     "catchup_days":int(attrs.get("catchup-days","0") or 0) if attrs.get("catchup-days","0").isdigit() else 0}
        elif line.startswith("#") or line.startswith("http://") is False and line.startswith("https://") is False and line.startswith("rtsp://") is False:
            continue
        elif pending:
            try:
                url=validate_url(line); pending["url"]=url; pending["protocol"]=detect_protocol(url)
                result.append(pending)
            except ValueError: pass
            pending=None
    return result

def next_occurrence(repeat,start_time,start_date=None,weekdays=None,after=None):
    after=after or now_local(); hh,mm=map(int,start_time.split(":"))
    if repeat=="once":
        if not start_date: return None
        dt=datetime.strptime(start_date,"%Y-%m-%d").replace(hour=hh,minute=mm,tzinfo=TZ)
        return dt.timestamp() if dt>after else None
    if repeat=="daily":
        earliest = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=TZ) if start_date else None
        base = max(after, earliest) if earliest else after
        dt=base.replace(hour=hh,minute=mm,second=0,microsecond=0)
        if dt<=after or (earliest and dt<earliest): dt+=timedelta(days=1)
        return dt.timestamp()
    if repeat=="weekly":
        days=[int(x) for x in (weekdays or "").split(",") if x.strip().isdigit()]
        earliest = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=TZ) if start_date else None
        base = max(after, earliest) if earliest else after
        for n in range(8):
            dt=(base+timedelta(days=n)).replace(hour=hh,minute=mm,second=0,microsecond=0)
            if dt.weekday() in days and dt>after and (not earliest or dt>=earliest): return dt.timestamp()
    return None


def append_record_log(rid: str, message: str):
    path = RECORD_LOG_DIR / f"{rid}.log"
    line = f"{iso_now()} {message.rstrip()}\n"
    try:
        with path.open("a", encoding="utf-8") as f:
            f.write(line)
        if path.stat().st_size > 5 * 1024 * 1024:
            lines = path.read_text("utf-8", errors="replace").splitlines()[-3000:]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:
        log.exception("写入录制日志失败：%s", rid)


async def _capture_stderr_stream(stream, rid: str, label: str):
    """Drain FFmpeg stderr continuously and persist useful diagnostics.

    Reading in chunks prevents the child process from blocking on a full pipe.
    Decode with replacement because FFmpeg diagnostics may use the system locale.
    """
    if stream is None:
        return
    pending = b""
    try:
        while True:
            chunk = await stream.read(4096)
            if not chunk:
                break
            pending += chunk
            while b"\n" in pending:
                raw, pending = pending.split(b"\n", 1)
                line = raw.decode("utf-8", errors="replace").strip()
                if line:
                    append_record_log(rid, f"{label}: {line}")
        tail = pending.decode("utf-8", errors="replace").strip()
        if tail:
            append_record_log(rid, f"{label}: {tail}")
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        append_record_log(rid, f"{label} 日志读取异常：{exc}")


def _hms(seconds: float) -> str:
    n = max(1, int(math.ceil(seconds)))
    h, rem = divmod(n, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


async def _capture_output(proc, rid: str, prefix: str):
    if proc.stdout is None:
        return
    buf = ""
    while True:
        chunk = await proc.stdout.read(4096)
        if not chunk:
            break
        buf += chunk.decode("utf-8", "replace").replace("\r", "\n")
        parts = buf.split("\n")
        buf = parts.pop()
        for line in parts:
            line = line.strip()
            if line:
                append_record_log(rid, f"{prefix}: {line[:1800]}")
                if any(k in line.lower() for k in ("error", "failed", "retry", "timeout", "skipping")):
                    log.warning("%s %s: %s", prefix, rid, line[-500:])
    if buf.strip():
        append_record_log(rid, f"{prefix}: {buf.strip()[:1800]}")


def _media_bytes(root: Path) -> int:
    """Count downloaded media bytes only; log/config churn must not reset the watchdog."""
    if not root.exists():
        return 0
    media_ext = {".ts", ".m4s", ".mp4", ".aac", ".vtt", ".mp3", ".mkv"}
    total = 0
    try:
        for item in root.rglob("*"):
            if item.is_file() and item.suffix.lower() in media_ext:
                try:
                    total += item.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


async def _wait_for_process(
    proc, rid: str, stop_event: asyncio.Event, end_at: float | None, prefix: str,
    idle_timeout: int | None = None, progress_dir: Path | None = None
):
    reader = asyncio.create_task(_capture_output(proc, rid, prefix))
    waiter = asyncio.create_task(proc.wait())
    sent_interrupt = False
    idle_timed_out = False
    last_bytes = _media_bytes(progress_dir) if progress_dir and idle_timeout else 0
    last_progress = time.monotonic()

    async def stop_child():
        if proc.returncode is None:
            try:
                request_process_stop(proc)
            except ProcessLookupError:
                pass
        try:
            await asyncio.wait_for(asyncio.shield(waiter), timeout=25)
        except asyncio.TimeoutError:
            if proc.returncode is None:
                proc.terminate()
            try:
                await asyncio.wait_for(asyncio.shield(waiter), timeout=8)
            except asyncio.TimeoutError:
                if proc.returncode is None:
                    proc.kill()
                await waiter

    try:
        while not waiter.done():
            if stop_event.is_set() or (end_at is not None and time.time() >= end_at):
                if not sent_interrupt:
                    sent_interrupt = True
                    await stop_child()
                break
            if idle_timeout and progress_dir:
                current_bytes = _media_bytes(progress_dir)
                if current_bytes > last_bytes:
                    last_bytes = current_bytes
                    last_progress = time.monotonic()
                elif time.monotonic() - last_progress >= idle_timeout:
                    idle_timed_out = True
                    append_record_log(rid, f"{prefix} 连续 {idle_timeout}s 没有新增媒体数据，主动停止本次进程并准备重连")
                    await stop_child()
                    break
            try:
                await asyncio.wait_for(asyncio.shield(waiter), timeout=1)
            except asyncio.TimeoutError:
                pass
        code = await waiter
    finally:
        if not waiter.done():
            if proc.returncode is None:
                proc.kill()
            await waiter
        await asyncio.gather(reader, return_exceptions=True)
    return code, idle_timed_out


async def _monitor_size(rid: str, output_path: Path, stop_event: asyncio.Event):
    """Publish file growth and a low-cost one-second throughput sample."""
    last_size = None
    last_sample = time.monotonic()
    while not stop_event.is_set():
        try:
            size = output_path.stat().st_size if output_path.exists() else 0
            now = time.monotonic()
            elapsed = max(0.001, now - last_sample)
            previous = size if last_size is None else last_size
            recording_progress[rid] = {"current_bytes_per_second": max(0.0, (size - previous) / elapsed), "sampled_at": time.time()}
            if size != last_size:
                update_recording(rid, bytes_written=size)
                last_size = size
            last_sample = now
        except Exception:
            pass
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=1)
        except asyncio.TimeoutError:
            pass


def _build_ffmpeg_segment_command(source: dict, output_target: str = "pipe:1"):
    """Build an FFmpeg attempt that streams MPEG-TS to stdout for live append."""
    protocol = source.get("protocol", "HTTP")
    cmd = [
        FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "warning",
        "-fflags", "+genpts+discardcorrupt", "-analyzeduration", "15000000",
        "-probesize", "15000000", "-rw_timeout", "60000000",
        "-thread_queue_size", "512",
    ]
    if protocol == "RTSP":
        cmd += ["-rtsp_transport", "tcp", "-rw_timeout", "15000000"]
    elif protocol == "M3U8":
        cmd += [
            "-seg_max_retry", "20", "-max_reload", "1000", "-m3u8_hold_counters", "1000",
            "-http_persistent", "1", "-http_multiple", "1",
            "-live_start_index", "-1",
            "-reconnect", "1", "-reconnect_streamed", "1",
            "-reconnect_on_network_error", "1", "-reconnect_on_http_error", "4xx,5xx",
            "-reconnect_delay_max", "10", "-reconnect_max_retries", "5",
        ]
    else:
        cmd += [
            "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_at_eof", "1",
            "-reconnect_on_network_error", "1", "-reconnect_on_http_error", "4xx,5xx",
            "-reconnect_delay_max", "10", "-reconnect_max_retries", "10",
            "-reconnect_delay_total_max", "120",
        ]
    cmd += [
        "-i", source["url"], "-map", "0:v?", "-map", "0:a?", "-c", "copy",
        "-mpegts_flags", "+resend_headers+initial_discontinuity",
        "-avoid_negative_ts", "make_zero", "-max_interleave_delta", "0",
        "-muxdelay", "0", "-muxpreload", "0", "-flush_packets", "1",
        "-f", "mpegts", str(output_target),
    ]
    return cmd


async def _pump_stdout_to_file(stream, output_file, rid: str):
    """Append transport-stream bytes to the final file while recording is running."""
    total = 0
    while True:
        chunk = await stream.read(64 * 1024)
        if not chunk:
            break
        output_file.write(chunk)
        output_file.flush()
        total += len(chunk)
    append_record_log(rid, f"本次连接实时写入最终 TS 文件：{total} bytes")
    return total


async def _run_ffmpeg_segmented(source: dict, rid: str, output_path: Path,
                                end_at: float | None, stop_event: asyncio.Event, pause_event=None):
    """Reconnect FFmpeg as needed, appending every connection's TS bytes directly to one output file."""
    ffmpeg_bin = shutil.which(FFMPEG)
    if not ffmpeg_bin and Path(FFMPEG).is_file() and os.access(FFMPEG, os.X_OK):
        ffmpeg_bin = str(Path(FFMPEG).resolve())
    if not ffmpeg_bin or not Path(ffmpeg_bin).is_file() or not os.access(ffmpeg_bin, os.X_OK):
        raise RuntimeError(f"找不到可执行的 FFmpeg：{FFMPEG}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    reason = "retry_exhausted"
    attempts = 0
    total_bytes = 0
    proto = source.get("protocol", "HTTP")

    # Keep one open file descriptor for the entire task. Reconnected FFmpeg
    # processes write to stdout; their TS packets are appended immediately.
    with output_path.open("ab", buffering=0) as output_file:
        for attempt in range(1, MAX_RESTARTS + 1):
            if pause_event is not None: await pause_event.wait()
            if stop_event.is_set():
                reason = "stopped"
                break
            if end_at is not None and end_at - time.time() <= 0:
                reason = "planned_end"
                break

            cmd = _build_ffmpeg_segment_command(source, "pipe:1")
            cmd[0] = ffmpeg_bin
            append_record_log(
                rid,
                f"启动 FFmpeg {proto} 实时合并录制，第 {attempt} 次连接；输出直接追加到同一个 TS 文件；"
                f"分片重试=20，播放列表刷新容忍=1000次，HTTP 超时=60s，空闲监控={LIVE_IDLE_TIMEOUT}s"
            )
            append_record_log(rid, "FFmpeg 参数：" + " ".join(shlex.quote(str(x)) for x in cmd[1:]))
            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                    **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {})
                )
            except FileNotFoundError as e:
                raise RuntimeError(f"无法执行 FFmpeg：{ffmpeg_bin}") from e
            active_processes[rid] = proc
            if pause_event is not None and not pause_event.is_set():
                try: os.kill(proc.pid, signal.SIGSTOP)
                except Exception: pass
            stderr_task = asyncio.create_task(_capture_stderr_stream(proc.stderr, rid, f"FFmpeg {proto}"))
            pump_task = asyncio.create_task(_pump_stdout_to_file(proc.stdout, output_file, rid))
            waiter = asyncio.create_task(proc.wait())
            last_size = output_path.stat().st_size if output_path.exists() else 0
            last_progress = time.monotonic()
            idle_timed_out = False
            stop_reason = None

            async def stop_child():
                if proc.returncode is None:
                    try:
                        request_process_stop(proc)
                    except ProcessLookupError:
                        pass
                try:
                    await asyncio.wait_for(asyncio.shield(waiter), timeout=20)
                except asyncio.TimeoutError:
                    if proc.returncode is None:
                        proc.terminate()
                    try:
                        await asyncio.wait_for(asyncio.shield(waiter), timeout=8)
                    except asyncio.TimeoutError:
                        if proc.returncode is None:
                            proc.kill()
                        await waiter

            try:
                while not waiter.done():
                    if stop_event.is_set():
                        stop_reason = "stopped"
                        await stop_child()
                        break
                    if end_at is not None and time.time() >= end_at:
                        stop_reason = "planned_end"
                        await stop_child()
                        break
                    current_size = output_path.stat().st_size if output_path.exists() else 0
                    if current_size > last_size:
                        last_size = current_size
                        last_progress = time.monotonic()
                    elif time.monotonic() - last_progress >= LIVE_IDLE_TIMEOUT:
                        idle_timed_out = True
                        stop_reason = "idle_timeout"
                        append_record_log(rid, f"FFmpeg 连续 {LIVE_IDLE_TIMEOUT}s 没有新增 TS 数据；结束本次连接并准备重连")
                        await stop_child()
                        break
                    try:
                        await asyncio.wait_for(asyncio.shield(waiter), timeout=1)
                    except asyncio.TimeoutError:
                        pass
                last_code = await waiter
            finally:
                if not waiter.done():
                    if proc.returncode is None:
                        proc.kill()
                    await waiter
                # stdout must be drained to EOF before the next FFmpeg process starts.
                await asyncio.gather(pump_task, stderr_task, return_exceptions=True)
                active_processes.pop(rid, None)

            attempts = attempt
            total_bytes = output_path.stat().st_size if output_path.exists() else 0
            if stop_event.is_set() or stop_reason == "stopped":
                reason = "stopped"
                break
            if (end_at is not None and time.time() >= end_at) or stop_reason == "planned_end":
                reason = "planned_end"
                break
            if attempt >= MAX_RESTARTS:
                reason = "retry_exhausted"
                break

            delay = min(60, 2 ** min(attempt, 6))
            detail = f"媒体数据空闲超过 {LIVE_IDLE_TIMEOUT}s" if idle_timed_out else f"FFmpeg 连接结束/异常（code={last_code}）"
            append_record_log(rid, f"{detail}；{delay}s 后重新连接；新连接的数据将实时追加到同一个 TS 文件")
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=delay)
                reason = "stopped"
                break
            except asyncio.TimeoutError:
                pass

        output_file.flush()
        os.fsync(output_file.fileno())

    append_record_log(rid, f"FFmpeg 实时合并录制结束：连接次数={attempts}，最终文件累计={total_bytes} bytes，原因={reason}")
    return total_bytes, reason, attempts

def _probe_media(path: Path):
    if not path.exists() or path.stat().st_size <= 0:
        return {}
    try:
        p = subprocess.run(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,sample_rate",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=45
        )
        if p.returncode != 0:
            return {"probe_error": (p.stderr or "ffprobe failed")[-1000:]}
        data = json.loads(p.stdout or "{}")
        fmt = data.get("format", {})
        return {
            "duration": float(fmt["duration"]) if fmt.get("duration") else None,
            "size": int(fmt["size"]) if fmt.get("size") else path.stat().st_size,
            "streams": data.get("streams", [])
        }
    except Exception as e:
        return {"probe_error": str(e)[:1000]}


async def recording_worker(rid, source, output_path, end_at=None):
    stop_event = stop_events[rid]
    started_epoch = time.time()
    planned = max(0, end_at - started_epoch) if end_at else None
    engine = ("HLS 原始 TS 分片下载 · 不解码" if source["protocol"] == "M3U8" else ("FFmpeg RTSP/TCP · 实时合并" if source["protocol"] == "RTSP" else "FFmpeg HTTP · 实时合并"))
    monitor = asyncio.create_task(_monitor_size(rid, output_path, stop_event))
    update_recording(rid, engine=engine, planned_duration=planned)
    append_record_log(rid, f"录制开始：{source['name']}；引擎={engine}")
    status_value = "error"
    error_text = None
    reason = "unknown"
    try:
        if source["protocol"] == "M3U8":
            total_bytes, reason, connection_count, raw_media_duration = await record_hls_raw(
                source, rid, output_path, end_at, stop_event, append_record_log, MAX_RESTARTS, pause_events.get(rid), setting_int("hls_workers_per_channel",3)
            )
        else:
            total_bytes, reason, connection_count = await _run_ffmpeg_segmented(
                source, rid, output_path, end_at, stop_event, pause_events.get(rid)
            )
            raw_media_duration = None
        if total_bytes:
            append_record_log(rid, f"实时合并完成：{output_path.name}；最终文件={total_bytes} bytes；连接次数={connection_count}")
        else:
            append_record_log(rid, "本任务没有收到有效 TS 数据")
        if not output_path.exists() or output_path.stat().st_size <= 0:
            if stop_event.is_set():
                elapsed = max(0, time.time() - started_epoch)
                update_recording(
                    rid, status="stopped", ended_at=iso_now(), error="停止时尚未收到有效 TS 数据",
                    actual_duration=elapsed, bytes_written=0
                )
                append_record_log(rid, "用户停止时尚未收到有效 TS 数据；任务按已停止处理")
                return
            raise RuntimeError("录制结束但没有生成有效 TS 文件；请查看本任务日志")
        if source["protocol"] == "M3U8":
            # Raw HLS mode deliberately avoids ffprobe, codec probing and full-file TS analysis.
            probe = {"mode": "raw_hls_ts", "duration": raw_media_duration, "size": output_path.stat().st_size,
                     "streams": [], "note": "未进行视频/音频解码、ffprobe 探测或全文件质量扫描"}
            quality = {"mode": "raw_segment_download", "downloaded_segments": connection_count,
                       "note": "仅执行分片下载完整性及 TS 同步字节检查，不解析音视频码流"}
        else:
            probe = await asyncio.to_thread(_probe_media, output_path)
            quality = await asyncio.to_thread(analyze_ts, output_path)
        media_duration = probe.get("duration")
        elapsed = max(0, time.time() - started_epoch)
        if media_duration and elapsed >= 30 and abs(float(media_duration) - elapsed) > max(15.0, elapsed * 0.20):
            append_record_log(
                rid,
                f"警告：媒体时长与实际录制时长差异较大（墙钟={elapsed:.1f}s，媒体={float(media_duration):.1f}s）；请检查直播源 PTS/DTS、HLS 分片时间戳及断流情况"
            )
        size = output_path.stat().st_size
        segment_count = int(connection_count)
        if stop_event.is_set() or reason == "stopped":
            status_value = "stopped"
        elif reason == "planned_end":
            status_value = "completed"
        elif reason == "source_end":
            status_value = "partial" if planned and elapsed < planned - 15 else "completed"
        elif reason in ("retry_exhausted", "engine_option_error"):
            status_value = "partial"
        else:
            status_value = "completed"
        if planned and media_duration:
            tolerance = max(20.0, planned * 0.03)
            if media_duration < planned - tolerance and status_value == "completed":
                status_value = "partial"
                error_text = f"媒体时长短于计划：计划约 {planned:.0f}s，实际媒体约 {media_duration:.0f}s"
        if status_value == "partial" and not error_text:
            if reason == "source_end":
                error_text = "源端提前结束，录制时长可能短于计划"
            elif reason == "engine_option_error":
                error_text = "FFmpeg 录制进程异常退出，请查看任务日志"
            else:
                error_text = "达到重连上限或源站持续无数据，录制不完整"
        if quality.get("sync_errors", 0) or quality.get("continuity_errors", 0):
            append_record_log(
                rid,
                f"TS 检测：sync_errors={quality.get('sync_errors', 0)}, "
                f"continuity_errors={quality.get('continuity_errors', 0)}, "
                f"duplicate_packets={quality.get('duplicate_packets', 0)}"
            )
        quality_payload = {"ts": quality, "media": probe, "finish_reason": reason}
        update_recording(
            rid, status=status_value, ended_at=iso_now(), error=error_text,
            bytes_written=size, actual_duration=elapsed, media_duration=media_duration,
            segment_count=segment_count, quality_json=json.dumps(quality_payload, ensure_ascii=False)
        )
        append_record_log(rid, f"录制结束：状态={status_value}，文件={size} bytes，媒体时长={media_duration}")
    except asyncio.CancelledError:
        proc = active_processes.get(rid)
        if proc and proc.returncode is None:
            try:
                request_process_stop(proc)
                await asyncio.wait_for(proc.wait(), timeout=20)
            except Exception:
                try: proc.kill()
                except Exception: pass
        update_recording(rid, status="interrupted", ended_at=iso_now(), error="服务停止时录制进程被中断")
        raise
    except Exception as e:
        log.exception("录制任务异常：%s", rid)
        error_text = str(e)[:1000]
        update_recording(
            rid, status="error", ended_at=iso_now(), error=error_text,
            actual_duration=max(0, time.time() - started_epoch)
        )
        append_record_log(rid, f"录制异常：{error_text}")
    finally:
        stop_event.set()
        monitor.cancel()
        await asyncio.gather(monitor, return_exceptions=True)
        final_hls = clear_hls_state(rid)
        final_record = get_recording(rid)
        append_monitor_log("task_cleanup", {"recording_id":rid,"channel":source.get("name"),"status":final_record.get("status") if final_record else status_value,"hls_final":final_hls,"live_state_cleared":True})
        recording_progress.pop(rid, None)
        active_processes.pop(rid, None)
        stop_events.pop(rid, None)
        pause_events.pop(rid, None)
        async with active_lock:
            active.pop(rid, None)


async def start_recording(source_id, trigger="manual", duration=None):
    src = get_source(source_id)
    if not src:
        raise HTTPException(404, "频道不存在")
    if not src["enabled"]:
        raise HTTPException(400, "频道已禁用")
    async with active_lock:
        limit = setting_int("max_concurrent", 0)
        if limit > 0 and len(active) >= limit:
            raise HTTPException(409, f"已达到并发上限 {limit}")
        rid = str(uuid.uuid4())
        start = now_local()
        folder = RECORD_DIR / start.strftime("%Y") / start.strftime("%m") / start.strftime("%d") / safe_name(src["name"])
        folder.mkdir(parents=True, exist_ok=True)
        base_name = f"{safe_name(src['name'])}_{start:%Y-%m-%d_%H%M%S}"
        out = folder / f"{base_name}.ts"
        suffix = 2
        while out.exists():
            out = folder / f"{base_name}_{suffix}.ts"
            suffix += 1
        end_at = time.time() + duration * 60 if duration else None
        with db() as c:
            c.execute(
                """INSERT INTO recordings(
                    id,source_id,source_name,status,started_at,output_path,error,trigger_type,end_at,
                    started_epoch,planned_duration,bytes_written
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,0)""",
                (rid, source_id, src["name"], "recording", start.isoformat(timespec="seconds"),
                 str(out), None, trigger, end_at, time.time(), duration * 60 if duration else None)
            )
        stop_events[rid] = asyncio.Event()
        pause_events[rid] = asyncio.Event(); pause_events[rid].set()
        task = asyncio.create_task(recording_worker(rid, src, out, end_at))
        active[rid] = task
        append_record_log(rid, f"任务已创建：{src['name']}，计划时长={duration or '手动停止'}")
        append_monitor_log("task_started", {"recording_id":rid,"channel":src["name"],"protocol":src["protocol"],"started_at":iso_now()})
    return get_recording(rid)


async def stop_recording(rid):
    async with active_lock:
        task = active.get(rid)
        if not task:
            rec = get_recording(rid)
            if not rec:
                raise HTTPException(404, "录制任务不存在")
            return rec
        update_recording(rid, status="stopping")
        event = stop_events.get(rid)
        if event:
            event.set()
        resume_event=pause_events.get(rid)
        if resume_event: resume_event.set()
        proc=active_processes.get(rid)
        if proc and proc.returncode is None:
            try: os.kill(proc.pid, signal.SIGCONT)
            except Exception: pass
    try:
        await asyncio.wait_for(asyncio.shield(task), timeout=45)
    except asyncio.TimeoutError:
        proc = active_processes.get(rid)
        if proc and proc.returncode is None:
            proc.terminate()
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=8)
        except Exception:
            if proc and proc.returncode is None:
                proc.kill()
    return get_recording(rid)


async def schedule_loop():
    while True:
        try:
            with db() as c:
                due = [dict(x) for x in c.execute(
                    "SELECT * FROM schedules WHERE enabled=1 AND next_run IS NOT NULL AND next_run<=?",
                    (time.time(),)
                )]
            for s in due:
                try:
                    await start_recording(s["source_id"], "scheduled", s["duration_minutes"])
                    if s["repeat"] == "once":
                        # One-shot schedules are consumed once the recording has
                        # successfully started. The recording remains visible in
                        # the recordings module, so retaining a completed schedule
                        # only creates duplicate/stale entries.
                        with db() as c:
                            c.execute("DELETE FROM schedules WHERE id=?", (s["id"],))
                    else:
                        nxt = next_occurrence(
                            s["repeat"], s["start_time"], s["start_date"], s["weekdays"],
                            after=now_local() + timedelta(seconds=1)
                        )
                        with db() as c:
                            c.execute("UPDATE schedules SET next_run=?,enabled=1 WHERE id=?", (nxt, s["id"]))
                except Exception as e:
                    retry_at = time.time() + 60
                    with db() as c:
                        c.execute("UPDATE schedules SET next_run=? WHERE id=?", (retry_at, s["id"]))
                    log.error("定时录制启动失败 %s，60 秒后重试：%s", s["id"], e)
        except Exception:
            log.exception("调度循环异常")
        await asyncio.sleep(2)

def build_monitor_snapshot():
    hls_states = get_hls_states()
    hls_by_id = {item.get("recording_id"): item for item in hls_states}
    recordings = []
    now = time.time()
    for rid in list(active.keys()):
        rec = get_recording(rid)
        if not rec:
            continue
        try:
            output = Path(rec["output_path"])
            size = output.stat().st_size if output.exists() else int(rec.get("bytes_written") or 0)
        except Exception:
            size = int(rec.get("bytes_written") or 0)
        started = float(rec.get("started_epoch") or now)
        elapsed = max(0.0, now - started)
        progress = recording_progress.get(rid, {})
        current_speed = float(progress.get("current_bytes_per_second") or 0)
        recordings.append({
            "recording_id": rid,
            "channel": rec.get("source_name") or rid,
            "status": rec.get("status") or "recording",
            "engine": rec.get("engine") or ("HLS" if rid in hls_by_id else "FFmpeg"),
            "started_at": rec.get("started_at"),
            "elapsed_seconds": elapsed,
            "bytes_written": size,
            "current_bytes_per_second": current_speed,
            "average_bytes_per_second": size / elapsed if elapsed > 0 else 0,
            "file_name": Path(rec["output_path"]).name,
            "hls": hls_by_id.get(rid),
        })
    active_ids = {item["recording_id"] for item in recordings}
    hls_channels = [dict(item) for item in hls_states if item.get("recording_id") in active_ids]
    hls_tasks = len(hls_channels)
    base = hls_channels[0] if hls_channels else {}
    buffer_limit_mb = setting_int("hls_global_buffer_mb", 512)
    queue_limit = setting_int("hls_global_queue", 18)
    payload_slots_limit = int(base.get("global_payload_slots_limit") or max(1, buffer_limit_mb // 128))
    pending_slots_limit = int(base.get("global_pending_slots_limit") or queue_limit)
    payload_slots_used = int(base.get("global_payload_slots_used") or 0)
    pending_slots_used = int(base.get("global_pending_slots_used") or 0)
    return {
        "updated_at": iso_now(),
        "summary": {
            "active_recordings": len(recordings),
            "hls_channels": hls_tasks,
            "total_bytes_written": sum(int(item["bytes_written"]) for item in recordings),
            "total_bytes_per_second": sum(float(item["current_bytes_per_second"]) for item in recordings),
            "global_buffer_limit_mb": buffer_limit_mb,
            "global_buffer_reserved_mb": int(base.get("global_payload_reserved_mb") or 0),
            "global_payload_slots_used": payload_slots_used,
            "global_payload_slots_limit": payload_slots_limit,
            "global_pending_slots_used": pending_slots_used,
            "global_pending_slots_limit": pending_slots_limit,
        },
        "recordings": recordings,
        "hls_channels": hls_channels,
    }


async def monitor_log_loop():
    last_snapshot = 0.0
    last_signature = None
    last_cleanup = 0.0
    while True:
        try:
            if time.time() - last_cleanup >= 3600:
                cleanup_monitor_logs(7)
                last_cleanup = time.time()
            snapshot = build_monitor_snapshot()
            recordings = snapshot["recordings"]
            hls_channels = snapshot["hls_channels"]
            signature = (
                tuple((item["recording_id"], item["status"]) for item in recordings),
                tuple((item.get("recording_id"), item.get("playlist_failures"), item.get("playlist_recoveries"), item.get("failed_segments"), item.get("lost_segments"), bool(item.get("buffer_waiting_workers")), item.get("global_buffer_full"), item.get("global_pending_full"), item.get("queue_backpressure_active"), item.get("last_error")) for item in hls_channels),
            )
            if signature != last_signature:
                if last_signature is not None or recordings:
                    append_monitor_log("state_change", {
                        "active_recordings": [
                            {"recording_id": item["recording_id"], "channel": item["channel"], "status": item["status"], "engine": item["engine"]}
                            for item in recordings
                        ],
                        "hls_channels": [
                            {"recording_id": item.get("recording_id"), "channel": item.get("channel"),
                             "playlist_failures": item.get("playlist_failures"), "playlist_recoveries": item.get("playlist_recoveries"), "failed_segments": item.get("failed_segments"),
                             "lost_segments": item.get("lost_segments"), "buffer_waiting_workers": item.get("buffer_waiting_workers"),
                             "global_buffer_full": item.get("global_buffer_full"), "global_pending_full": item.get("global_pending_full"),
                             "queue_backpressure_active": item.get("queue_backpressure_active"),
                             "pending_slot_waits": item.get("pending_slot_waits"), "queue_backpressure_events": item.get("queue_backpressure_events"),
                             "last_error": item.get("last_error")}
                            for item in hls_channels
                        ],
                    })
                last_signature = signature
            if recordings and time.time() - last_snapshot >= 60:
                append_monitor_log("snapshot", snapshot)
                last_snapshot = time.time()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("实时监控采样失败")
        await asyncio.sleep(2)


def cleanup_logs():
    cutoff = time.time() - 7 * 86400
    cleanup_monitor_logs(7)
    for folder in (LOG_DIR, RECORD_LOG_DIR):
        for p in folder.glob("*"):
            try:
                if p.is_file() and p.stat().st_mtime < cutoff:
                    p.unlink()
            except Exception:
                pass
    files = sorted([p for p in LOG_DIR.glob("*") if p.is_file()], key=lambda p: p.stat().st_mtime, reverse=True)
    total = 0
    for p in files:
        total += p.stat().st_size
        if total > 50 * 1024 * 1024:
            try: p.unlink()
            except Exception: pass
    for p in SEGMENT_DIR.iterdir():
        try:
            if p.is_dir() and p.stat().st_mtime < cutoff:
                shutil.rmtree(p, ignore_errors=True)
        except Exception:
            pass


@asynccontextmanager
async def lifespan(app):
    global scheduler_task, epg_sync_task, monitor_task, RECORD_DIR
    init_db()
    with db() as c:
        saved_dir = c.execute("SELECT value FROM settings WHERE key='record_dir'").fetchone()
    if saved_dir and saved_dir["value"]:
        RECORD_DIR = Path(saved_dir["value"]).expanduser().resolve()
        RECORD_DIR.mkdir(parents=True, exist_ok=True)
    configure_global_limits(setting_int("hls_global_buffer_mb",512),setting_int("hls_global_queue",18))
    configure_monitoring(LOG_DIR / "hls-monitor", TZ_NAME)
    cleanup_logs()
    with db() as c:
        c.execute(
            "UPDATE recordings SET status='interrupted',ended_at=?,error=? WHERE status IN ('recording','stopping')",
            (iso_now(), "容器重启时录制进程中断")
        )
    scheduler_task = asyncio.create_task(schedule_loop())
    epg_sync_task = asyncio.create_task(epg_sync_loop())
    monitor_task = asyncio.create_task(monitor_log_loop())
    yield
    if epg_sync_task:
        epg_sync_task.cancel()
        try: await epg_sync_task
        except asyncio.CancelledError: pass
    if scheduler_task:
        scheduler_task.cancel()
        try: await scheduler_task
        except asyncio.CancelledError: pass
    for rid, event in list(stop_events.items()):
        event.set()
        if pause_events.get(rid): pause_events[rid].set()
        proc = active_processes.get(rid)
        if proc and proc.returncode is None:
            try:
                os.kill(proc.pid, signal.SIGCONT)
                request_process_stop(proc)
            except Exception: pass
    tasks = list(active.values())
    if tasks:
        try:
            await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=45)
        except asyncio.TimeoutError:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    if monitor_task:
        monitor_task.cancel()
        try: await monitor_task
        except asyncio.CancelledError: pass


app=FastAPI(title="Live Recorder",version=APP_VERSION,lifespan=lifespan)

class SourceIn(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    url:str
    enabled:bool=True
    group_name:str|None=None
    tvg_id:str|None=None
    tvg_name:str|None=None
    logo_url:str|None=None
class ScheduleIn(BaseModel):
    source_id:str; name:str=Field(min_length=1,max_length=100)
    repeat:str; start_time:str; start_date:str|None=None
    weekdays:list[int]=Field(default_factory=list)
    duration_minutes:int=Field(gt=0,le=10080); enabled:bool=True

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    app.mount("/frontend", StaticFiles(directory=FRONTEND_DIST), name="frontend")

@app.get("/")
async def index():
    index_file = FRONTEND_DIST / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    raise HTTPException(503, "前端资源尚未构建，请先完成应用构建")
@app.get("/api/health")
async def health():
    engines={"ffmpeg":bool(shutil.which(FFMPEG)),"ffprobe":bool(shutil.which(FFPROBE))}
    return {"ok":all(engines.values()),"version":APP_VERSION,"running":count_running(),"timezone":TZ_NAME,"local_date":now_local().strftime("%Y-%m-%d"),"engines":engines}
@app.get("/api/settings")
async def get_settings():
    return {"max_concurrent":setting_int("max_concurrent",0),"hls_workers_per_channel":setting_int("hls_workers_per_channel",3),"hls_global_buffer_mb":setting_int("hls_global_buffer_mb",512),"hls_global_queue":setting_int("hls_global_queue",18),"frontend_log_cache":setting_int("frontend_log_cache",100),"record_dir":str(RECORD_DIR),
            "listen_port":LISTEN_PORT,"port_editable":os.getenv("LIVERECORDER_MANAGED_PORT")=="1"}
@app.put("/api/settings")
async def put_settings(payload:dict):
    global RECORD_DIR
    try: n=int(payload.get("max_concurrent",0))
    except: raise HTTPException(400,"并发上限必须是整数")
    if n<0 or n>100: raise HTTPException(400,"并发上限范围为 0-100，0 表示不限制")
    try:
        hls_workers=int(payload.get("hls_workers_per_channel",setting_int("hls_workers_per_channel",3)))
        buffer_mb=int(payload.get("hls_global_buffer_mb",setting_int("hls_global_buffer_mb",512)))
        queue_limit=int(payload.get("hls_global_queue",setting_int("hls_global_queue",18)))
        log_cache=int(payload.get("frontend_log_cache",setting_int("frontend_log_cache",100)))
    except Exception: raise HTTPException(400,"性能参数必须是整数")
    if not 1<=hls_workers<=12: raise HTTPException(400,"单频道分片并发数范围为 1-12")
    if not 128<=buffer_mb<=2048 or buffer_mb%128: raise HTTPException(400,"全局缓存上限范围为 128-2048MB，且必须为 128MB 的倍数")
    if not 1<=queue_limit<=256: raise HTTPException(400,"全局待写入队列范围为 1-256")
    if not 20<=log_cache<=1000: raise HTTPException(400,"前端日志缓存范围为 20-1000")
    if active and (buffer_mb!=setting_int("hls_global_buffer_mb",512) or queue_limit!=setting_int("hls_global_queue",18)):
        raise HTTPException(409,"录制进行中不能调整全局缓存或队列容量，请停止所有录制后再修改")
    new_dir = str(RECORD_DIR)
    if "record_dir" in payload:
        raw = str(payload.get("record_dir") or "").strip()
        if not raw: raise HTTPException(400,"录像保存目录不能为空")
        try:
            candidate = Path(raw).expanduser().resolve()
            candidate.mkdir(parents=True, exist_ok=True)
            if not candidate.is_dir(): raise ValueError("不是有效目录")
            new_dir = str(candidate)
        except Exception as e:
            raise HTTPException(400,f"无法使用该录像目录：{e}")
    new_port = LISTEN_PORT
    if "listen_port" in payload:
        if os.getenv("LIVERECORDER_MANAGED_PORT")!="1":
            raise HTTPException(400,"当前运行方式不支持在此处修改服务端口")
        try: new_port=int(payload.get("listen_port"))
        except: raise HTTPException(400,"服务端口必须是整数")
        if not 1024 <= new_port <= 65535: raise HTTPException(400,"服务端口范围为 1024-65535")
        write_runtime_config({"listen_port":new_port})
    with db() as c:
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('max_concurrent',?)",(str(n),))
        for k,v in (("hls_workers_per_channel",hls_workers),("hls_global_buffer_mb",buffer_mb),("hls_global_queue",queue_limit),("frontend_log_cache",log_cache)):
            c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(k,str(v)))
        if "record_dir" in payload:
            c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('record_dir',?)",(new_dir,))
    if not active:
        configure_global_limits(buffer_mb,queue_limit)
    if "record_dir" in payload:
        RECORD_DIR = Path(new_dir)
        write_runtime_config({"record_dir":new_dir})
    return {"max_concurrent":n,"hls_workers_per_channel":hls_workers,"hls_global_buffer_mb":buffer_mb,"hls_global_queue":queue_limit,"frontend_log_cache":log_cache,"record_dir":str(RECORD_DIR),"listen_port":new_port,
            "restart_required":new_port != LISTEN_PORT}

@app.get("/api/sources")
async def list_sources():
    with db() as c: return [dict(x) for x in c.execute("SELECT * FROM sources ORDER BY group_name,name")]
@app.post("/api/sources")
async def create_source(data:SourceIn):
    try: url=validate_url(data.url); proto=detect_protocol(url)
    except ValueError as e: raise HTTPException(400,str(e))
    sid=str(uuid.uuid4())
    with db() as c:
        c.execute("""INSERT INTO sources(id,name,url,protocol,enabled,created_at,group_name,tvg_id,tvg_name,logo_url)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",(sid,data.name.strip(),url,proto,int(data.enabled),iso_now(),data.group_name,data.tvg_id,data.tvg_name,data.logo_url))
    return get_source(sid)
@app.post("/api/sources/{sid}/toggle")
async def toggle_source(sid:str):
    with db() as c:
        row=c.execute("SELECT enabled FROM sources WHERE id=?",(sid,)).fetchone()
        if not row: raise HTTPException(404,"频道不存在")
        enabled=not bool(row["enabled"])
        c.execute("UPDATE sources SET enabled=? WHERE id=?",(int(enabled),sid))
    return {"ok":True,"enabled":enabled}

@app.put("/api/sources/{sid}")
async def edit_source(sid:str,data:SourceIn):
    if not get_source(sid): raise HTTPException(404,"频道不存在")
    try: url=validate_url(data.url); proto=detect_protocol(url)
    except ValueError as e: raise HTTPException(400,str(e))
    with db() as c:
        c.execute("UPDATE sources SET name=?,url=?,protocol=?,enabled=?,group_name=?,tvg_id=?,tvg_name=?,logo_url=? WHERE id=?",
        (data.name.strip(),url,proto,int(data.enabled),data.group_name,data.tvg_id,data.tvg_name,data.logo_url,sid))
    return get_source(sid)
@app.delete("/api/sources/{sid}")
async def delete_source(sid:str):
    with db() as c:
        if c.execute("SELECT 1 FROM recordings WHERE source_id=? AND status IN ('recording','stopping')",(sid,)).fetchone(): raise HTTPException(409,"频道正在录制")
        c.execute("DELETE FROM schedules WHERE source_id=?",(sid,)); c.execute("DELETE FROM sources WHERE id=?",(sid,))
    return {"ok":True}

@app.post("/api/sources/bulk")
async def bulk_sources(payload:dict):
    ids=list(dict.fromkeys(str(x) for x in payload.get("ids",[]) if str(x)))
    action=str(payload.get("action",""))
    if not ids: raise HTTPException(400,"请先选择频道")
    marks=",".join("?" for _ in ids)
    with db() as c:
        if action=="delete":
            running=c.execute(f"SELECT COUNT(*) FROM recordings WHERE source_id IN ({marks}) AND status IN ('recording','stopping')",ids).fetchone()[0]
            if running: raise HTTPException(409,"所选频道中有正在录制的任务，请先停止录制")
            c.execute(f"DELETE FROM schedules WHERE source_id IN ({marks})",ids)
            c.execute(f"DELETE FROM sources WHERE id IN ({marks})",ids)
        elif action in ("enable","disable"):
            c.execute(f"UPDATE sources SET enabled=? WHERE id IN ({marks})",(1 if action=="enable" else 0,*ids))
        elif action=="group":
            value=str(payload.get("group_name","")).strip()[:100]
            c.execute(f"UPDATE sources SET group_name=? WHERE id IN ({marks})",(value,*ids))
        elif action=="logo":
            value=str(payload.get("logo_url","")).strip()[:2000]
            c.execute(f"UPDATE sources SET logo_url=? WHERE id IN ({marks})",(value,*ids))
        else:
            raise HTTPException(400,"不支持的批量操作")
    return {"ok":True,"count":len(ids)}

@app.get("/api/sources/{sid}/play.m3u")
async def export_one_channel_m3u(sid:str):
    src=get_source(sid)
    if not src:
        raise HTTPException(404,"频道不存在")
    name=str(src["name"]).replace("\\"," ").replace("\r"," ").replace("\n"," ")
    body=f"#EXTM3U\n#EXTINF:-1,{name}\n{src['url']}\n"
    return Response(body,media_type="audio/x-mpegurl",
                    headers={"Content-Disposition":'attachment; filename="channel.m3u"'})

@app.post("/api/sources/{sid}/start")
async def start_source(sid:str): return await start_recording(sid)
@app.post("/api/sources/import-m3u")
async def import_m3u(file:UploadFile=File(...)):
    raw=await file.read()
    if len(raw)>10*1024*1024: raise HTTPException(413,"M3U 文件不能超过 10MB")
    items=parse_m3u(raw)
    if not items: raise HTTPException(400,"没有解析到有效频道，请检查 M3U 格式")
    added=updated=0
    with db() as c:
        for x in items:
            old=c.execute("SELECT id FROM sources WHERE url=?",(x["url"],)).fetchone()
            if old:
                c.execute("""UPDATE sources SET name=?,protocol=?,group_name=?,tvg_id=?,tvg_name=?,logo_url=?,catchup=?,catchup_source=?,catchup_days=?
                WHERE id=?""",(x["name"],x["protocol"],x["group_name"],x["tvg_id"],x["tvg_name"],x["logo_url"],x["catchup"],x["catchup_source"],x["catchup_days"],old["id"]))
                updated+=1
            else:
                sid=str(uuid.uuid4())
                c.execute("""INSERT INTO sources(id,name,url,protocol,enabled,created_at,group_name,tvg_id,tvg_name,logo_url,catchup,catchup_source,catchup_days)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",(sid,x["name"],x["url"],x["protocol"],1,iso_now(),x["group_name"],x["tvg_id"],x["tvg_name"],x["logo_url"],x["catchup"],x["catchup_source"],x["catchup_days"]))
                added+=1
    return {"total":len(items),"added":added,"updated":updated,"message":"导入完成；无 tvg-id 的频道已使用内部 ID 管理"}
@app.get("/api/sources/export-m3u")
async def export_m3u(ids:str|None=None):
    with db() as c:
        if ids:
            selected=[x.strip() for x in ids.split(",") if x.strip()]
            if not selected: raise HTTPException(400,"未选择要导出的频道")
            marks=",".join("?" for _ in selected)
            rows=c.execute(f"SELECT * FROM sources WHERE id IN ({marks}) ORDER BY group_name,name",selected).fetchall()
        else:
            rows=c.execute("SELECT * FROM sources ORDER BY group_name,name").fetchall()
    out=["#EXTM3U"]
    for r in rows:
        attrs=[]
        for k,v in (("tvg-id",r["tvg_id"]),("tvg-name",r["tvg_name"]),("tvg-logo",r["logo_url"]),("group-title",r["group_name"])):
            if v: attrs.append(f'{k}="{str(v).replace(chr(34),"")}"')
        out.append("#EXTINF:-1 "+ " ".join(attrs)+","+r["name"])
        out.append(r["url"])
    return Response("\n".join(out)+"\n",media_type="audio/x-mpegurl",headers={"Content-Disposition":"attachment; filename=channels.m3u"})

@app.post("/api/logos/import")
async def import_logos(file:UploadFile=File(...)):
    raw=await file.read()
    if len(raw)>50*1024*1024: raise HTTPException(413,"台标包不能超过 50MB")
    count=0
    try:
        import io
        z=zipfile.ZipFile(io.BytesIO(raw))
        for info in z.infolist():
            if info.is_dir() or info.file_size>5*1024*1024: continue
            name=Path(info.filename).name
            ext=Path(name).suffix.lower()
            if ext not in (".png",".jpg",".jpeg",".webp"): continue
            stem=Path(name).stem
            target=LOGO_DIR/(safe_name(stem)+ext)
            target.write_bytes(z.read(info))
            with db() as c:
                cur=c.execute("UPDATE sources SET logo_path=? WHERE lower(coalesce(tvg_id,''))=lower(?) OR lower(name)=lower(?)",(str(target),stem,stem))
                count+=cur.rowcount
        return {"matched":count,"message":"台标压缩包处理完成；文件名建议使用 tvg-id 或频道名称"}
    except zipfile.BadZipFile:
        raise HTTPException(400,"请上传 ZIP 格式台标包，图片文件名使用 tvg-id 或频道名称")
@app.get("/favicon.svg")
@app.get("/static/favicon.svg")
async def favicon_asset():
    p = ASSET_DIR / "favicon.svg"
    if p.is_file():
        return FileResponse(p, media_type="image/svg+xml")
    return await default_logo()


@app.get("/static/logo.png")
async def app_logo_asset():
    p = ASSET_DIR / "live-recorder-logo.png"
    if p.is_file():
        return FileResponse(p, media_type="image/png")
    return await default_logo()


@app.get("/static/default-logo.svg")
async def default_logo():
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96"><rect width="96" height="96" rx="18" fill="#172536"/><circle cx="48" cy="48" r="29" fill="#1769aa"/><path d="M40 31 L65 48 L40 65 Z" fill="#ffffff"/><circle cx="72" cy="22" r="7" fill="#f59e0b"/></svg>"""
    return Response(svg, media_type="image/svg+xml")

@app.get("/api/logos/{filename}")
async def get_logo(filename:str):
    name=Path(filename).name
    p=(LOGO_DIR/name).resolve()
    if p.parent != LOGO_DIR.resolve() or not p.is_file():
        raise HTTPException(404,"台标不存在")
    return FileResponse(p)

def parse_xmltv_time(s):
    m=re.match(r"(\d{14})(?:\s*([+-]\d{2}:?\d{2}))?",s or "")
    if not m: return None
    dt=datetime.strptime(m.group(1),"%Y%m%d%H%M%S")
    off=m.group(2)
    if off:
        from datetime import timezone
        digits=off[1:].replace(":",""); mins=(1 if off[0]=="+" else -1)*(int(digits[:2])*60+int(digits[2:4]))
        dt=dt.replace(tzinfo=timezone(timedelta(minutes=mins)))
    else: dt=dt.replace(tzinfo=TZ)
    return dt.timestamp()
def normalize_epg_name(value):
    """Normalize XMLTV/M3U channel names for safe exact-name fallback matching."""
    value=unicodedata.normalize("NFKC",str(value or "")).casefold()
    return re.sub(r"[\W_]+","",value,flags=re.UNICODE)

def import_xmltv(raw):
    # Stream-parse the XML twice instead of expanding the whole XML tree in RAM.
    # The compressed download is already capped; decompressed XML is capped at 512MB.
    if len(raw)>100*1024*1024:
        raise ValueError("节目单压缩文件或 XML 超过 100MB 限制")
    is_gzip=raw[:2]==b"\x1f\x8b"
    max_xml_bytes=512*1024*1024
    class BoundedReader:
        def __init__(self,stream): self.stream=stream; self.total=0
        def __enter__(self): return self
        def __exit__(self,*args): self.stream.close()
        def read(self,size=-1):
            chunk=self.stream.read(size)
            self.total+=len(chunk)
            if self.total>max_xml_bytes: raise ValueError("解压后的节目单超过 512MB 限制")
            return chunk
    def open_xml():
        source=gzip.GzipFile(fileobj=io.BytesIO(raw)) if is_gzip else io.BytesIO(raw)
        return BoundedReader(source)

    channel_names={}
    with open_xml() as stream:
        for _,elem in ET.iterparse(stream,events=("end",)):
            if elem.tag=="channel":
                cid=str(elem.attrib.get("id","")).strip()
                names=[x.text.strip() for x in elem.findall("display-name") if x.text and x.text.strip()]
                if cid: channel_names[cid]=names
                elem.clear()
            elif elem.tag=="programme":
                elem.clear()

    sources=[]
    with db() as c:
        sources=[dict(r) for r in c.execute("SELECT id,name,tvg_id,tvg_name,epg_channel_id FROM sources")]
    id_map={}; name_map={}; ambiguous=set()
    # Process explicit links for every source before considering any tvg-id.
    for src in sources:
        value=src.get("epg_channel_id")
        if value and str(value).strip(): id_map.setdefault(str(value).strip(),src["id"])
    for src in sources:
        value=src.get("tvg_id")
        if value and str(value).strip(): id_map.setdefault(str(value).strip(),src["id"])
    for src in sources:
        for value in (src.get("name"),src.get("tvg_name")):
            key=normalize_epg_name(value)
            if not key: continue
            if key in name_map and name_map[key]!=src["id"]: ambiguous.add(key)
            else: name_map[key]=src["id"]
    for key in ambiguous: name_map.pop(key,None)
    channel_map={}; matched_by_id=0; matched_by_name=0
    for cid,names in channel_names.items():
        if cid in id_map:
            channel_map[cid]=id_map[cid]; matched_by_id+=1; continue
        candidates={name_map[normalize_epg_name(n)] for n in names if normalize_epg_name(n) in name_map}
        if len(candidates)==1:
            channel_map[cid]=candidates.pop(); matched_by_name+=1

    programme_count=0; matched_sources=set(); batch=[]
    with db() as c:
        c.execute("CREATE TEMP TABLE epg_staging (channel_id TEXT,start_ts REAL,stop_ts REAL,title TEXT,subtitle TEXT,description TEXT)")
        with open_xml() as stream:
            for _,elem in ET.iterparse(stream,events=("end",)):
                if elem.tag=="programme":
                    cid=str(elem.attrib.get("channel","")).strip()
                    if cid in channel_map:
                        start_ts=parse_xmltv_time(elem.attrib.get("start")); stop_ts=parse_xmltv_time(elem.attrib.get("stop"))
                        if start_ts is not None and stop_ts is not None and stop_ts>start_ts:
                            title=(elem.findtext("title") or "未命名节目").strip() or "未命名节目"
                            batch.append((channel_map[cid],start_ts,stop_ts,title,elem.findtext("sub-title"),elem.findtext("desc")))
                            programme_count+=1; matched_sources.add(channel_map[cid])
                            if len(batch)>=500:
                                c.executemany("INSERT INTO epg_staging VALUES(?,?,?,?,?,?)",batch); batch.clear()
                    elem.clear()
        if batch: c.executemany("INSERT INTO epg_staging VALUES(?,?,?,?,?,?)",batch)
        if not programme_count:
            raise ValueError("节目单中没有可匹配的有效节目；已保留旧节目单。请检查频道 tvg-id、EPG 频道 ID，或确保 XMLTV display-name 与频道名称一致")
        c.execute("DELETE FROM epg_programmes")
        c.execute("INSERT INTO epg_programmes(channel_id,start_ts,stop_ts,title,subtitle,description) SELECT channel_id,start_ts,stop_ts,title,subtitle,description FROM epg_staging")
    return {"channels":len(channel_names),"matched_channels":len(matched_sources),"programmes":programme_count,"matched_by_id":matched_by_id,"matched_by_name":matched_by_name}

def get_setting(key, default=""):
    with db() as c:
        row=c.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
    return row["value"] if row else default

def set_settings(values):
    with db() as c:
        for k,v in values.items(): c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(k,str(v)))

async def sync_epg_now():
    async with epg_sync_lock:
        url=get_setting("epg_url","").strip()
        if not url: raise ValueError("尚未设置节目单 URL")
        parsed=urlparse(url)
        if parsed.scheme not in ("http","https") or not parsed.netloc: raise ValueError("节目单 URL 必须是 HTTP/HTTPS 地址")
        def fetch():
            # 先遵循容器 HTTP(S)_PROXY 环境变量，再尝试直连 IPv4。
            # 51zmt 使用非标准 HTTP 端口 8000；部分 NAS/路由环境的 IPv6
            # 默认路由不可用，因此保留 IPv4 直连作为第二通道。
            class IPv4HTTPConnection(http.client.HTTPConnection):
                def connect(self):
                    infos=socket.getaddrinfo(self.host,self.port or 80,socket.AF_INET,socket.SOCK_STREAM)
                    last=None
                    for family,socktype,proto,canon,sockaddr in infos:
                        sock=socket.socket(family,socktype,proto); sock.settimeout(self.timeout)
                        try:
                            sock.connect(sockaddr); self.sock=sock
                            if self._tunnel_host: self._tunnel()
                            return
                        except OSError as exc: last=exc; sock.close()
                    raise last or OSError("DNS 未返回可用的 IPv4 地址")
            class IPv4HTTPSConnection(http.client.HTTPSConnection):
                def connect(self):
                    infos=socket.getaddrinfo(self.host,self.port or 443,socket.AF_INET,socket.SOCK_STREAM)
                    last=None
                    for family,socktype,proto,canon,sockaddr in infos:
                        sock=socket.socket(family,socktype,proto); sock.settimeout(self.timeout)
                        try:
                            sock.connect(sockaddr); self.sock=sock
                            if self._tunnel_host: self._tunnel()
                            self.sock=self._context.wrap_socket(self.sock,server_hostname=self._tunnel_host or self.host)
                            return
                        except OSError as exc: last=exc; sock.close()
                    raise last or OSError("DNS 未返回可用的 IPv4 地址")
            class IPv4HTTPHandler(urllib.request.HTTPHandler):
                def http_open(self,req): return self.do_open(IPv4HTTPConnection,req)
            class IPv4HTTPSHandler(urllib.request.HTTPSHandler):
                def https_open(self,req): return self.do_open(IPv4HTTPSConnection,req,context=self._context)

            openers=[
                ("系统代理/双栈",urllib.request.build_opener()),
                # 不经过代理的常规双栈连接：系统代理配置错误时仍可尝试直接访问。
                ("直连双栈",urllib.request.build_opener(urllib.request.ProxyHandler({}))),
                # 最后强制 IPv4，规避容器没有 IPv6 默认路由的情况。
                ("IPv4直连",urllib.request.build_opener(urllib.request.ProxyHandler({}),IPv4HTTPHandler,IPv4HTTPSHandler)),
            ]
            req=urllib.request.Request(url,headers={
                "User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36 LiveRecorder/1.0.0-beta.2",
                "Accept":"application/xml, text/xml, application/gzip, application/octet-stream, */*",
                # 51zmt 的文档建议下载端启用 GZIP；若响应带 Content-Encoding，下面会解开传输层压缩。
                "Accept-Encoding":"gzip",
                "Referer":f"{parsed.scheme}://{parsed.netloc}/",
                "Connection":"close",
            })
            last_error=None; attempts=[]
            # 先各试一次不同网络路径，再对直连路径做一次有限重试。
            route_order=[0,1,2,1]
            for attempt,route_index in enumerate(route_order):
                label,opener=openers[route_index]
                try:
                    with opener.open(req,timeout=35) as response:
                        content_encoding=(response.headers.get("Content-Encoding") or "").lower()
                        data=response.read(100*1024*1024+1)
                        status=getattr(response,"status",200)
                    if status!=200: raise RuntimeError(f"HTTP {status}")
                    if len(data)>100*1024*1024: raise ValueError("下载的节目单超过 100MB 限制")
                    if not data: raise ValueError("节目单服务器返回空内容")
                    if "gzip" in content_encoding:
                        with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz: data=gz.read(100*1024*1024+1)
                        if len(data)>100*1024*1024: raise ValueError("HTTP gzip 解压后的节目单超过 100MB 限制")
                    log.info("EPG 下载成功：通道=%s，字节数=%s，URL=%s",label,len(data),url)
                    return data
                except urllib.error.HTTPError as exc:
                    last_error=f"HTTP {exc.code} {exc.reason}"
                    attempts.append(f"{label}: {last_error}")
                    if exc.code not in (408,425,500,502,503,504): break
                except (urllib.error.URLError,TimeoutError,ConnectionError,OSError,RuntimeError,ValueError) as exc:
                    reason=getattr(exc,"reason",exc)
                    last_error=f"{type(reason).__name__}: {reason}"
                    attempts.append(f"{label}: {last_error}")
                if attempt<len(route_order)-1: time.sleep((1,2,3)[min(attempt,2)])
            detail="；".join(attempts[-len(route_order):]) or str(last_error)
            if "Connection reset by peer" in detail:
                detail += "。对端或中间网络设备主动重置了 TCP 连接；这不是 XML/GZIP 解析错误。社区曾报告 51zmt 存在每日下载次数限制，请避免短时间重复点更新"
            if "HTTP 429" in detail:
                detail += "。源站返回访问频率限制（429），本次停止重试，避免继续消耗下载额度"
            raise RuntimeError(f"节目单下载失败（系统代理、直连双栈、IPv4 直连共尝试 4 次）：{detail}。请检查容器出站网络、DNS、代理设置或源站访问限制")
        raw=await asyncio.to_thread(fetch)
        result=await asyncio.to_thread(import_xmltv,raw)
        now=iso_now(); interval=max(1,min(168,int(get_setting("epg_interval_hours","12"))))
        next_sync=time.time()+interval*3600
        set_settings({"epg_last_sync":now,"epg_last_error":"","epg_next_sync":str(next_sync)})
        log.info("EPG 更新成功：%s 个频道，%s 条节目",result["matched_channels"],result["programmes"])
        return {**result,"last_sync":now,"next_sync":next_sync}

async def epg_sync_loop():
    while True:
        try:
            url=get_setting("epg_url","").strip()
            if url:
                due=float(get_setting("epg_next_sync","0") or 0)
                if due<=time.time():
                    try: await sync_epg_now()
                    except Exception as exc:
                        set_settings({"epg_last_error":str(exc)[:500],"epg_next_sync":str(time.time()+3600)})
                        log.error("EPG 自动更新失败，保留旧节目单：%s",exc)
        except Exception: log.exception("EPG 自动更新循环异常")
        await asyncio.sleep(30)

@app.get("/api/epg/settings")
async def epg_settings():
    return {"url":get_setting("epg_url",""),"interval_hours":int(get_setting("epg_interval_hours","12")),"last_sync":get_setting("epg_last_sync",""),"last_error":get_setting("epg_last_error",""),"next_sync":float(get_setting("epg_next_sync","0") or 0)}

@app.put("/api/epg/settings")
async def update_epg_settings(payload:dict):
    url=str(payload.get("url","")).strip(); interval=int(payload.get("interval_hours",12))
    if url and (urlparse(url).scheme not in ("http","https") or not urlparse(url).netloc): raise HTTPException(400,"节目单 URL 必须是 HTTP/HTTPS 地址")
    if not 1<=interval<=168: raise HTTPException(400,"更新间隔应为 1–168 小时")
    set_settings({"epg_url":url,"epg_interval_hours":interval,"epg_next_sync":str(time.time() if url else 0)})
    return await epg_settings()

@app.post("/api/epg/sync")
async def epg_sync_manual():
    try: return await sync_epg_now()
    except Exception as exc:
        set_settings({"epg_last_error":str(exc)[:500]})
        raise HTTPException(400,"节目单更新失败，旧数据已保留："+str(exc)[:300])

@app.post("/api/epg/import")
async def epg_upload(file:UploadFile=File(...)):
    raw=await file.read()
    if len(raw)>100*1024*1024: raise HTTPException(413,"EPG 文件不能超过 100MB")
    try: return import_xmltv(raw)
    except Exception as e: raise HTTPException(400,"XMLTV 解析失败："+str(e)[:300])


@app.get("/api/epg")
async def epg_list(source_id:str|None=None,date:str|None=None):
    day=date or now_local().strftime("%Y-%m-%d")
    try: start=datetime.strptime(day,"%Y-%m-%d").replace(tzinfo=TZ).timestamp()
    except: raise HTTPException(400,"日期格式应为 YYYY-MM-DD")
    end=start+86400
    sql="""SELECT p.*,s.name AS channel_name FROM epg_programmes p JOIN sources s ON s.id=p.channel_id
    WHERE p.start_ts<? AND p.stop_ts>?"""
    args=[end,start]
    if source_id: sql+=" AND p.channel_id=?"; args.append(source_id)
    sql+=" ORDER BY p.start_ts,s.name"
    with db() as c: rows=c.execute(sql,args).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/epg/day-info")
async def epg_day_info(date:str|None=None):
    day=date or now_local().strftime("%Y-%m-%d")
    try:
        start_dt=datetime.strptime(day,"%Y-%m-%d").replace(tzinfo=TZ)
    except Exception:
        raise HTTPException(400,"日期格式应为 YYYY-MM-DD")
    next_dt=start_dt+timedelta(days=1)
    return {"date":day,"start_ts":start_dt.timestamp(),"end_ts":next_dt.timestamp(),"timezone":TZ_NAME}


@app.get("/api/epg/now")
async def epg_now_playing():
    now=time.time()
    with db() as c:
        sources=c.execute("SELECT id,name,logo_path,logo_url FROM sources ORDER BY group_name,name").fetchall()
        result=[]
        for src in sources:
            current=c.execute("SELECT id,title,subtitle,description,start_ts,stop_ts FROM epg_programmes WHERE channel_id=? AND start_ts<=? AND stop_ts>? ORDER BY start_ts DESC LIMIT 1",(src["id"],now,now)).fetchone()
            upcoming=c.execute("SELECT id,title,start_ts,stop_ts FROM epg_programmes WHERE channel_id=? AND start_ts>=? ORDER BY start_ts LIMIT 1",(src["id"],now)).fetchone()
            item={"source_id":src["id"],"channel_name":src["name"],"logo_path":src["logo_path"],"logo_url":src["logo_url"],"current":dict(current) if current else None,"next":dict(upcoming) if upcoming else None}
            if current:
                item["progress"] = max(0,min(100,(now-current["start_ts"])/(current["stop_ts"]-current["start_ts"])*100))
                item["remaining_seconds"] = max(0,int(current["stop_ts"]-now))
            result.append(item)
    return {"now":now,"timezone":TZ_NAME,"local_date":now_local().strftime("%Y-%m-%d"),"channels":result}


@app.post("/api/epg/{programme_id}/schedule")
async def schedule_epg_programme(programme_id:int):
    with db() as c:
        row=c.execute(
            """SELECT p.*,s.name AS source_name FROM epg_programmes p
               JOIN sources s ON s.id=p.channel_id WHERE p.id=?""",
            (programme_id,)
        ).fetchone()
    if not row:
        raise HTTPException(404,"节目不存在")
    now=time.time()
    if row["stop_ts"] <= now:
        raise HTTPException(400,"该节目已经结束，不能预约录制")
    start_ts=max(row["start_ts"],now)
    duration=max(1,int(math.ceil((row["stop_ts"]-start_ts)/60)))
    if row["start_ts"] <= now + 60:
        rec=await start_recording(row["channel_id"],"epg",duration)
        return {"mode":"started","id":rec["id"],"message":"节目正在播出，已立即开始录制"}
    start_dt=datetime.fromtimestamp(row["start_ts"],TZ)
    start_time=start_dt.strftime("%H:%M")
    start_date=start_dt.strftime("%Y-%m-%d")
    nxt=next_occurrence("once",start_time,start_date)
    if not nxt:
        rec=await start_recording(row["channel_id"],"epg",duration)
        return {"mode":"started","id":rec["id"],"message":"节目即将开始，已立即开始录制"}
    qid=str(uuid.uuid4())
    with db() as c:
        c.execute(
            """INSERT INTO schedules(id,source_id,name,repeat,start_time,start_date,weekdays,
               duration_minutes,enabled,next_run,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (qid,row["channel_id"],f"EPG：{row['title']}","once",start_time,start_date,"",
             duration,1,nxt,iso_now())
        )
    return {"mode":"scheduled","id":qid,"message":"已添加节目定时录制"}
@app.put("/api/sources/{sid}/epg-link")
async def epg_link(sid:str,payload:dict):
    cid=str(payload.get("epg_channel_id","")).strip()
    with db() as c:
        if not c.execute("SELECT 1 FROM sources WHERE id=?",(sid,)).fetchone(): raise HTTPException(404,"频道不存在")
        c.execute("UPDATE sources SET epg_channel_id=? WHERE id=?",(cid or None,sid))
    return {"ok":True}

@app.get("/api/recordings")
async def list_recordings():
    with db() as c:
        rows=[dict(x) for x in c.execute("SELECT * FROM recordings ORDER BY started_at DESC LIMIT 500")]
    for r in rows:
        p=Path(r["output_path"])
        try:
            r["file_size"]=p.stat().st_size if p.exists() else int(r.get("bytes_written") or 0)
        except Exception:
            r["file_size"]=int(r.get("bytes_written") or 0)
        if r.get("status") in ("recording","stopping") and r.get("started_epoch"):
            r["actual_duration"]=max(0, time.time()-float(r["started_epoch"]))
        r["quality"]=json.loads(r["quality_json"]) if r.get("quality_json") else None
    return rows


@app.get("/api/recordings/{rid}/logs")
async def recording_logs(rid:str,tail:int|None=None,offset:int|None=None,limit:int|None=None,after:int|None=None):
    """Read recording logs in bounded pages; never load an entire large log into RAM."""
    if not get_recording(rid):
        raise HTTPException(404,"录制记录不存在")
    p=RECORD_LOG_DIR/f"{rid}.log"
    if not p.exists():
        return {"lines":[],"start":0,"total":0,"has_more":False}
    cache_limit=setting_int("frontend_log_cache",100)
    page_size=max(1,min(cache_limit,2000,int(limit if limit is not None else cache_limit)))
    # Count lines with streaming I/O, keeping memory bounded for multi-hour recordings.
    with p.open("r",encoding="utf-8",errors="replace") as f:
        total=sum(1 for _ in f)
    if after is not None and offset is None:
        offset=max(0,int(after))
    if offset is None:
        start=max(0,total-max(1,min(cache_limit,2000,int(tail if tail is not None else cache_limit))))
    else:
        start=max(0,min(total,int(offset)))
    selected=[]
    with p.open("r",encoding="utf-8",errors="replace") as f:
        for _ in range(start):
            if not f.readline(): break
        for _ in range(page_size):
            line=f.readline()
            if not line: break
            selected.append(line.rstrip("\r\n"))
    return {"lines":selected,"start":start,"total":total,"has_more":start+len(selected)<total}


@app.get("/api/recordings/{rid}/quality")
async def recording_quality(rid:str):
    rec=get_recording(rid)
    if not rec:
        raise HTTPException(404,"录制记录不存在")
    return {
        "bytes_written":rec.get("bytes_written") or 0,
        "actual_duration":rec.get("actual_duration"),
        "planned_duration":rec.get("planned_duration"),
        "media_duration":rec.get("media_duration"),
        "segment_count":rec.get("segment_count"),
        "quality":json.loads(rec["quality_json"]) if rec.get("quality_json") else None
    }


@app.post("/api/recordings/{rid}/stop")
async def stop_source(rid:str): return await stop_recording(rid)

@app.post("/api/recordings/{rid}/pause")
async def pause_recording(rid:str):
    rec=get_recording(rid)
    if not rec: raise HTTPException(404,"录制任务不存在")
    if rec.get("status")!="recording": raise HTTPException(409,"当前任务不能暂停")
    ev=pause_events.get(rid)
    if not ev: raise HTTPException(409,"任务暂停控制不可用")
    ev.clear()
    proc=active_processes.get(rid)
    if proc and proc.returncode is None:
        try: os.kill(proc.pid, signal.SIGSTOP)
        except Exception as e:
            ev.set(); raise HTTPException(500,"暂停录制进程失败："+str(e))
    update_recording(rid,status="paused")
    append_record_log(rid,"用户暂停录制")
    return get_recording(rid)

@app.post("/api/recordings/{rid}/resume")
async def resume_recording(rid:str):
    rec=get_recording(rid)
    if not rec: raise HTTPException(404,"录制任务不存在")
    if rec.get("status")!="paused": raise HTTPException(409,"当前任务不是暂停状态")
    ev=pause_events.get(rid)
    if not ev: raise HTTPException(409,"任务恢复控制不可用")
    proc=active_processes.get(rid)
    if proc and proc.returncode is None:
        try: os.kill(proc.pid, signal.SIGCONT)
        except Exception as e: raise HTTPException(500,"恢复录制进程失败："+str(e))
    ev.set(); update_recording(rid,status="recording")
    append_record_log(rid,"用户继续录制")
    return get_recording(rid)

@app.delete("/api/recordings/{rid}")
async def delete_recording(rid:str,delete_file:bool=False):
    r=get_recording(rid)
    if not r: raise HTTPException(404,"录制记录不存在")
    if r["status"] in ("recording","stopping"): raise HTTPException(409,"请先停止录制")
    if delete_file:
        p=Path(r["output_path"])
        try:
            if p.exists() and p.resolve().is_relative_to(RECORD_DIR.resolve()): p.unlink()
        except Exception as e: raise HTTPException(500,"删除录像文件失败："+str(e))
    with db() as c: c.execute("DELETE FROM recordings WHERE id=?",(rid,))
    return {"ok":True}
@app.get("/api/schedules")
async def list_schedules():
    with db() as c: return [dict(x) for x in c.execute("SELECT q.*,s.name AS source_name FROM schedules q LEFT JOIN sources s ON s.id=q.source_id ORDER BY next_run")]
@app.post("/api/schedules")
async def create_schedule(data:ScheduleIn):
    if not get_source(data.source_id): raise HTTPException(404,"频道不存在")
    if data.repeat not in ("once","daily","weekly"): raise HTTPException(400,"重复方式无效")
    if not re.fullmatch(r"\d{2}:\d{2}",data.start_time): raise HTTPException(400,"时间格式应为 HH:MM")
    hh,mm=map(int,data.start_time.split(":"))
    if hh>23 or mm>59: raise HTTPException(400,"时间无效")
    if data.repeat in ("once","daily","weekly") and not data.start_date: raise HTTPException(400,"请选择开始日期")
    if data.repeat=="weekly" and not data.weekdays: raise HTTPException(400,"每周任务至少选择一天")
    if any(x<0 or x>6 for x in data.weekdays): raise HTTPException(400,"星期值无效")
    nxt=next_occurrence(data.repeat,data.start_time,data.start_date,",".join(map(str,data.weekdays)))
    if not nxt: raise HTTPException(400,"无法计算下次执行时间")
    qid=str(uuid.uuid4())
    with db() as c:
        c.execute("INSERT INTO schedules(id,source_id,name,repeat,start_time,start_date,weekdays,duration_minutes,enabled,next_run,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (qid,data.source_id,data.name,data.repeat,data.start_time,data.start_date,",".join(map(str,data.weekdays)),data.duration_minutes,int(data.enabled),nxt,iso_now()))
    return {"id":qid}
@app.put("/api/schedules/{qid}")
async def update_schedule(qid:str, data:ScheduleIn):
    if not get_source(data.source_id): raise HTTPException(404,"频道不存在")
    if data.repeat not in ("once","daily","weekly"): raise HTTPException(400,"重复方式无效")
    if not re.fullmatch(r"\d{2}:\d{2}",data.start_time): raise HTTPException(400,"时间格式应为 HH:MM")
    hh,mm=map(int,data.start_time.split(":"))
    if hh>23 or mm>59: raise HTTPException(400,"时间无效")
    if data.repeat in ("once","daily","weekly") and not data.start_date: raise HTTPException(400,"请选择开始日期")
    if data.repeat=="weekly" and not data.weekdays: raise HTTPException(400,"每周任务至少选择一天")
    if any(x<0 or x>6 for x in data.weekdays): raise HTTPException(400,"星期值无效")
    nxt=next_occurrence(data.repeat,data.start_time,data.start_date,",".join(map(str,data.weekdays))) if data.enabled else None
    if data.enabled and not nxt: raise HTTPException(400,"无法计算下次执行时间")
    with db() as c:
        cur=c.execute("UPDATE schedules SET source_id=?,name=?,repeat=?,start_time=?,start_date=?,weekdays=?,duration_minutes=?,enabled=?,next_run=? WHERE id=?",
          (data.source_id,data.name,data.repeat,data.start_time,data.start_date,",".join(map(str,data.weekdays)),data.duration_minutes,int(data.enabled),nxt,qid))
        if not cur.rowcount: raise HTTPException(404,"定时任务不存在")
    return {"ok":True,"id":qid}

@app.post("/api/schedules/{qid}/toggle")
async def toggle_schedule(qid:str):
    with db() as c:
        row=c.execute("SELECT * FROM schedules WHERE id=?",(qid,)).fetchone()
        if not row: raise HTTPException(404,"定时任务不存在")
        enabled=not bool(row["enabled"])
        nxt=next_occurrence(row["repeat"],row["start_time"],row["start_date"],row["weekdays"]) if enabled else None
        if enabled and not nxt: raise HTTPException(400,"无法计算下次执行时间，请检查开始日期")
        c.execute("UPDATE schedules SET enabled=?,next_run=? WHERE id=?",(int(enabled),nxt,qid))
    return {"ok":True,"enabled":enabled,"next_run":nxt}

@app.delete("/api/schedules/{qid}")
async def delete_schedule(qid:str):
    with db() as c: c.execute("DELETE FROM schedules WHERE id=?",(qid,))
    return {"ok":True}
@app.get("/api/files")
async def list_files():
    out=[]
    for p in RECORD_DIR.rglob("*.ts"):
        try:
            st=p.stat(); out.append({"name":p.name,"path":str(p.relative_to(RECORD_DIR)),"size":st.st_size,"modified":datetime.fromtimestamp(st.st_mtime,TZ).isoformat(timespec="seconds")})
        except: pass
    return sorted(out,key=lambda x:x["modified"],reverse=True)

@app.get("/api/files/download")
async def download_file(path:str):
    try:
        base=RECORD_DIR.resolve()
        requested=Path(path)
        p=(requested if requested.is_absolute() else base/requested).resolve()
        if p==base or base not in p.parents or not p.is_file():
            raise HTTPException(404,"录像文件不存在")
        return FileResponse(p,media_type="video/mp2t",filename=p.name)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400,"无效的文件路径")

@app.delete("/api/files")
async def delete_file(path:str):
    p=(RECORD_DIR/path).resolve()
    if not p.is_relative_to(RECORD_DIR.resolve()) or p.suffix.lower()!=".ts": raise HTTPException(400,"文件路径无效")
    if not p.exists(): raise HTTPException(404,"文件不存在")
    p.unlink()
    with db() as c: c.execute("DELETE FROM recordings WHERE output_path=?",(str(p),))
    return {"ok":True}
@app.get("/api/monitor")
async def monitor_status():
    return build_monitor_snapshot()


@app.get("/api/monitor/logs/dates")
async def monitor_log_dates():
    return {"dates": list_monitor_log_dates()}


@app.get("/api/monitor/logs/{date_text}")
async def download_monitor_log(date_text: str):
    try:
        path = monitor_log_path(date_text)
    except ValueError:
        raise HTTPException(400, "监控日志日期格式无效")
    if not path.is_file():
        raise HTTPException(404, "所选日期没有监控日志")
    return FileResponse(path, media_type="application/x-ndjson", filename=path.name)


@app.get("/api/logs")
async def logs():
    p=LOG_DIR/"app.log"
    if not p.exists(): return {"lines":[]}
    return {"lines":p.read_text("utf-8",errors="replace").splitlines()[-250:]}


def _event_snapshot():
    """Compact change fingerprint for server-sent UI notifications.

    The browser no longer polls every page on a timer. This lightweight server
    watcher emits an event only when persisted application state or log files
    actually change.
    """
    with db() as c:
        sources = [tuple(r) for r in c.execute(
            "SELECT id,name,url,group_name,tvg_id,enabled,logo_path FROM sources ORDER BY id")]
        schedules = [tuple(r) for r in c.execute(
            "SELECT id,source_id,name,repeat,start_time,start_date,weekdays,duration_minutes,enabled,next_run FROM schedules ORDER BY id")]
        recordings = [tuple(r) for r in c.execute(
            "SELECT id,status,bytes_written,actual_duration,ended_at,error,quality_json FROM recordings ORDER BY started_at DESC LIMIT 500")]
        recording_files = [tuple(r) for r in c.execute(
            "SELECT id,status,output_path,ended_at FROM recordings ORDER BY started_at DESC LIMIT 500")]
        settings = [tuple(r) for r in c.execute("SELECT key,value FROM settings ORDER BY key") ]
    def file_state(folder):
        state=[]
        try:
            for item in folder.iterdir():
                if item.is_file():
                    st=item.stat()
                    state.append((item.name,st.st_size,st.st_mtime_ns))
        except OSError:
            pass
        return sorted(state)
    return {
        "sources": sources,
        "schedules": schedules,
        "recordings": recordings,
        "recording_files": recording_files,
        "settings": settings,
        "system_logs": file_state(LOG_DIR),
        "recording_logs": file_state(RECORD_LOG_DIR),
    }


@app.get("/api/events")
async def ui_events():
    async def stream():
        previous = None
        while True:
            try:
                snapshot = _event_snapshot()
                encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, default=str)
                if encoded != previous:
                    if previous is None:
                        changed = ["sources", "schedules", "recordings", "logs", "files", "settings"]
                    else:
                        old = json.loads(previous)
                        current = snapshot
                        changed = []
                        for key in ("sources", "schedules", "recordings", "recording_files", "settings", "system_logs", "recording_logs"):
                            if old.get(key) != current.get(key):
                                category = {"system_logs":"logs", "recording_logs":"recordings", "recording_files":"files"}.get(key,key)
                                if category not in changed:
                                    changed.append(category)
                    previous = encoded
                    yield "data: " + json.dumps({"changed": changed}, ensure_ascii=False) + "\n\n"
                else:
                    # SSE comment keeps reverse proxies from treating the stream as idle.
                    yield ": keep-alive\n\n"
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("UI 变更事件监控异常")
                yield "event: error\ndata: {}\n\n"
            await asyncio.sleep(1)
    return StreamingResponse(stream(), media_type="text/event-stream", headers={
        "Cache-Control":"no-cache", "Connection":"keep-alive", "X-Accel-Buffering":"no"
    })

