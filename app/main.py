
import asyncio, gzip, html, json, logging, os, re, shutil, sqlite3, time, uuid, zipfile, urllib.request, urllib.error, io, subprocess, signal, math, shlex, socket, ssl, http.client, unicodedata, sys, threading, hashlib
from contextlib import asynccontextmanager, contextmanager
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
from .ts_monitor import TSMonitor, is_ts
from .hls_raw import record_hls_raw, configure_global_limits, configure_monitor_log_dir, get_runtime_stats, get_latest_monitor_log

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
APP_VERSION = next((candidate.read_text(encoding="utf-8").strip() for candidate in (ASSET_DIR.parent / "VERSION", Path(sys.executable).resolve().parent / "VERSION", ASSET_DIR.parent.parent / "VERSION") if candidate.is_file()), "1.0.0")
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
_recording_runtime = {}
stop_events = {}
pause_events = {}  # set = running; clear = paused
recording_deadlines = {}
POSTCHECK_SAMPLE_BYTES = 188 * 5577  # approximately 1 MiB per end

def current_deadline(value):
    return value() if callable(value) else value
epg_sync_task = None
epg_sync_lock = asyncio.Lock()
active_lock = asyncio.Lock()
scheduler_task = None

@contextmanager
def db():
    """Open a short-lived SQLite connection and always close it.

    sqlite3.Connection's built-in context manager commits/rolls back but does
    not close the connection; the explicit wrapper prevents connection leaks
    across the many request and scheduler database operations.
    """
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

def cols(c, table):
    return {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS source_probes (
            source_id TEXT PRIMARY KEY, url_hash TEXT NOT NULL, result TEXT NOT NULL)""")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS sources (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL,
          protocol TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS schedules (
          id TEXT PRIMARY KEY, source_id TEXT NOT NULL, name TEXT NOT NULL,
          repeat TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT,
          start_date TEXT, weekdays TEXT, duration_minutes INTEGER NOT NULL,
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
        CREATE TABLE IF NOT EXISTS epg_followups (
          id TEXT PRIMARY KEY, channel_id TEXT NOT NULL, title TEXT NOT NULL,
          title_key TEXT NOT NULL, anchor_start_ts REAL NOT NULL,
          padding_before INTEGER NOT NULL DEFAULT 5, padding_after INTEGER NOT NULL DEFAULT 5,
          enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS epg_followup_groups (
          id TEXT PRIMARY KEY, followup_id TEXT NOT NULL, group_key TEXT NOT NULL,
          start_ts REAL NOT NULL, stop_ts REAL NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
          schedule_id TEXT, recording_id TEXT, created_at TEXT NOT NULL,
          UNIQUE(followup_id, group_key),
          FOREIGN KEY(followup_id) REFERENCES epg_followups(id) ON DELETE CASCADE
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
        followup_cols = cols(c, "epg_followups")
        if "series_key" not in followup_cols:
            c.execute("ALTER TABLE epg_followups ADD COLUMN series_key TEXT")
        if "series_title" not in followup_cols:
            c.execute("ALTER TABLE epg_followups ADD COLUMN series_title TEXT")
        c.execute("UPDATE epg_followups SET series_key=title_key WHERE series_key IS NULL OR series_key=''")
        c.execute("UPDATE epg_followups SET series_title=title WHERE series_title IS NULL OR series_title=''")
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
        schedule_cols = cols(c, "schedules")
        if "stop_at" not in schedule_cols:
            c.execute("ALTER TABLE schedules ADD COLUMN stop_at REAL")
        if "end_time" not in schedule_cols:
            c.execute("ALTER TABLE schedules ADD COLUMN end_time TEXT")
        # Preserve old schedules: convert their stored duration into a clock-time
        # end point. For legacy schedules longer than 24 hours, duration_minutes
        # remains authoritative until the user edits/saves them in the new UI.
        for old in c.execute("SELECT id,start_time,duration_minutes,end_time FROM schedules WHERE end_time IS NULL OR end_time='' ").fetchall():
            try:
                start_minutes = int(old["start_time"].split(":")[0]) * 60 + int(old["start_time"].split(":")[1])
                end_minutes = (start_minutes + int(old["duration_minutes"] or 60)) % 1440
                end_text = f"{end_minutes // 60:02d}:{end_minutes % 60:02d}"
                c.execute("UPDATE schedules SET end_time=? WHERE id=?", (end_text, old["id"]))
            except (ValueError, TypeError, IndexError):
                c.execute("UPDATE schedules SET end_time='21:00' WHERE id=?", (old["id"],))
        for table, column, definition in (
            ("schedules", "followup_id", "TEXT"),
            ("schedules", "followup_group_id", "TEXT"),
            ("recordings", "followup_group_id", "TEXT"),
        ):
            if column not in cols(c, table):
                c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('max_concurrent',?)", (str(MAX_CONCURRENT),))
        for key, value in (("hls_workers_per_channel","3"),("hls_global_buffer_mb","512"),("hls_global_queue","18"),("hls_per_channel_queue","18"),("frontend_log_cache","100"),("epg_url",""),("epg_interval_hours","12"),("epg_next_sync","0"),("epg_last_sync",""),("epg_last_error","")):
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(key,value))
        # Validate persisted queue settings without collapsing a user-configured
        # global pending-slot limit to the per-channel default. Global: 1-256;
        # per-channel lifecycle cap remains 1-18 for the DS224+ safety profile.
        for key, upper in (("hls_global_queue", 256), ("hls_per_channel_queue", 18)):
            row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            try:
                current_value = int(row["value"]) if row else 18
            except (TypeError, ValueError):
                current_value = 18
            if current_value < 1 or current_value > upper:
                c.execute("UPDATE settings SET value='18' WHERE key=?", (key,))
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

def schedule_duration_minutes(start_time: str, end_time: str) -> int:
    """Convert two HH:MM values into a positive duration, rolling into next day when needed."""
    if not re.fullmatch(r"\d{2}:\d{2}", str(start_time or "")) or not re.fullmatch(r"\d{2}:\d{2}", str(end_time or "")):
        raise ValueError("时间格式应为 HH:MM")
    sh, sm = map(int, start_time.split(":"))
    eh, em = map(int, end_time.split(":"))
    if sh > 23 or eh > 23 or sm > 59 or em > 59:
        raise ValueError("时间无效")
    start_minutes = sh * 60 + sm
    end_minutes = eh * 60 + em
    duration = end_minutes - start_minutes
    if duration <= 0:
        duration += 24 * 60
    return duration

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

def schedule_window(repeat, start_time, end_time, start_date, weekdays):
    """Return the next start and, when already in its window, the absolute end."""
    now = now_local()
    duration = schedule_duration_minutes(start_time, end_time)
    first = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=TZ)
    hh, mm = map(int, start_time.split(":"))
    days = {int(x) for x in (weekdays or "").split(",") if x.strip()}
    if repeat == "once":
        candidate = first.replace(hour=hh, minute=mm)
        finish = candidate + timedelta(minutes=duration)
        if candidate <= now < finish:
            return now.timestamp(), finish.timestamp()
        if candidate <= now:
            raise ValueError("所选录制时间已经结束")
        return candidate.timestamp(), finish.timestamp()
    for day in (now.date() - timedelta(days=1), now.date()):
        candidate = datetime.combine(day, datetime.min.time(), TZ).replace(hour=hh, minute=mm)
        if candidate.date() < first.date() or (repeat == "weekly" and candidate.weekday() not in days):
            continue
        finish = candidate + timedelta(minutes=duration)
        if candidate <= now < finish:
            return now.timestamp(), finish.timestamp()
    return next_occurrence(repeat, start_time, start_date, weekdays), None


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


async def _capture_stderr_stream(stream, rid: str, label: str, runtime=None):
    """Drain FFmpeg stderr continuously and persist useful diagnostics.

    Reading in chunks prevents the child process from blocking on a full pipe.
    Decode with replacement because FFmpeg diagnostics may use the system locale.
    """
    if stream is None:
        return
    pending = b""
    discontinuities = 0
    last_report = time.monotonic()
    try:
        while True:
            chunk = await stream.read(4096)
            if not chunk:
                break
            pending += chunk
            while b"\n" in pending:
                raw, pending = pending.split(b"\n", 1)
                line = raw.decode("utf-8", errors="replace").strip()
                lower=line.lower()
                category=("timestamp_jumps" if "timestamp discontinuity" in lower or "non-monoton" in lower
                          else "corrupt_packets" if any(x in lower for x in ("corrupt", "invalid nal", "pps id out of range", "pes packet size mismatch"))
                          else None)
                if category:
                    if runtime is not None:
                        counters=runtime.setdefault("diagnostics", {})
                        counters[category]=counters.get(category, 0)+1
                        counters.setdefault("first_at", time.time())
                        counters["last_at"]=time.time()
                    discontinuities += 1
                    if discontinuities == 1:
                        append_record_log(rid, f"{label}: {line}")
                    if time.monotonic() - last_report >= 60:
                        append_record_log(rid, f"{label}: 本阶段时间戳或码流警告 {discontinuities} 次")
                        discontinuities = 0
                        last_report = time.monotonic()
                elif line:
                    append_record_log(rid, f"{label}: {line}")
        if discontinuities > 1:
            append_record_log(rid, f"{label}: 剩余时间戳或码流警告 {discontinuities} 次")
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


async def _monitor_size(rid: str, output_path: Path, stop_event: asyncio.Event, runtime=None):
    """Publish file growth and protocol-neutral throughput without redundant DB writes."""
    last_size = None
    last_sample = time.monotonic()
    while not stop_event.is_set():
        try:
            size = output_path.stat().st_size if output_path.exists() else 0
            if size != last_size:
                update_recording(rid, bytes_written=size)
                if runtime is not None:
                    now_mono = time.monotonic()
                    delta = max(0, size - (last_size or 0))
                    elapsed = max(0.001, now_mono - last_sample)
                    runtime["bytes_written"] = size
                    if delta:
                        runtime["last_data_at"] = time.time()
                        runtime["throughput_bps"] = round(delta / elapsed, 1)
                        runtime["state"] = "接收数据中"
                    last_sample = now_mono
                last_size = size
            elif runtime is not None and runtime.get("last_data_at") and time.time() - runtime["last_data_at"] >= 3:
                runtime["throughput_bps"] = 0
                runtime["state"] = "暂未收到新数据"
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
        "-fflags", "+genpts+discardcorrupt", "-dts_delta_threshold", "10",
        "-analyzeduration", "15000000",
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
        "-i", source["url"], "-map", "0:v?", "-map", "0:a?", "-c", "copy", "-copytb", "1",
        "-mpegts_flags", "+resend_headers+initial_discontinuity",
        "-avoid_negative_ts", "make_zero", "-max_interleave_delta", "1000000",
        "-muxdelay", "0", "-muxpreload", "0", "-flush_packets", "0",
        "-f", "mpegts", str(output_target),
    ]
    return cmd


async def _pump_stdout_to_file(stream, output_file, rid: str, runtime=None):
    """Append transport-stream bytes and update protocol-neutral live telemetry."""
    total = 0
    window_bytes = 0
    window_started = time.monotonic()
    while True:
        chunk = await stream.read(64 * 1024)
        if not chunk:
            break
        await asyncio.to_thread(output_file.write, chunk)
        total += len(chunk)
        window_bytes += len(chunk)
        if runtime is not None:
            runtime["bytes_written"] = int(runtime.get("bytes_written", 0)) + len(chunk)
            runtime["last_data_at"] = time.time()
            elapsed = time.monotonic() - window_started
            if elapsed >= 2.0:
                runtime["throughput_bps"] = round(window_bytes / elapsed, 1)
                window_bytes = 0
                window_started = time.monotonic()
            runtime["state"] = "接收数据中"
    if runtime is not None:
        runtime["throughput_bps"] = round(window_bytes / max(0.001, time.monotonic() - window_started), 1) if window_bytes else 0
    append_record_log(rid, f"本次连接实时写入最终 TS 文件：{total} bytes")
    return total


async def _record_http_ts_raw(source, rid, output_path, deadline, stop_event, pause_event, runtime):
    """Copy a positively identified HTTP MPEG-TS stream without remuxing.
    Return None before writing if the response is not TS; FFmpeg can then open it.
    """
    def open_stream():
        req = urllib.request.Request(source["url"], headers={"User-Agent": "LiveRecorder/2", "Accept-Encoding": "identity"})
        return urllib.request.urlopen(req, timeout=10)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    attempts = total = 0
    reason = "retry_exhausted"
    while attempts < MAX_RESTARTS:
        if stop_event.is_set():
            reason = "stopped"
            break
        if current_deadline(deadline) is not None and time.time() >= current_deadline(deadline):
            reason = "planned_end"
            break
        while pause_event is not None and not pause_event.is_set() and not stop_event.is_set():
            await asyncio.sleep(0.2)
            if current_deadline(deadline) is not None and time.time() >= current_deadline(deadline):
                return total, "planned_end", attempts
        if stop_event.is_set():
            reason = "stopped"
            break
        response = None
        attempts += 1
        try:
            response = await asyncio.to_thread(open_stream)
            sample = await asyncio.to_thread(response.read, 188 * 8)
            # Require repeated TS sync bytes at a consistent 188-byte interval.
            offset = next((i for i in range(min(188, len(sample)))
                           if all(i + 188*j < len(sample) and sample[i+188*j] == 0x47
                                  for j in range(5))), None)
            if offset is None:
                if not total:
                    append_record_log(rid, "HTTP 响应未识别为 188 字节 TS，回退 FFmpeg")
                    return None
                raise ValueError("重连响应不是 MPEG-TS")
            runtime["connection_attempts"] = attempts
            runtime["engine"] = "HTTP 原始 TS 直写"
            update_recording(rid, engine="HTTP 原始 TS 直写")
            append_record_log(rid, f"HTTP TS 直写，第 {attempts} 次连接；起始丢弃 {offset} 字节")
            with output_path.open("ab", buffering=0) as output:
                chunk = sample[offset:]
                remainder = b""
                window_start, window_bytes = time.monotonic(), 0
                while chunk:
                    if stop_event.is_set() or (current_deadline(deadline) is not None and time.time() >= current_deadline(deadline)):
                        break
                    while pause_event is not None and not pause_event.is_set() and not stop_event.is_set():
                        await asyncio.sleep(0.2)
                        if current_deadline(deadline) is not None and time.time() >= current_deadline(deadline):
                            break
                    if stop_event.is_set() or (current_deadline(deadline) is not None and time.time() >= current_deadline(deadline)):
                        break
                    data = remainder + chunk
                    complete = len(data) - len(data) % 188
                    remainder = data[complete:]
                    if complete:
                        await asyncio.to_thread(output.write, data[:complete])
                    total += complete
                    window_bytes += complete
                    runtime["bytes_written"] = total
                    runtime["last_data_at"] = time.time()
                    runtime["state"] = "接收数据中"
                    elapsed = time.monotonic() - window_start
                    if elapsed >= 2:
                        runtime["throughput_bps"] = round(window_bytes / elapsed, 1)
                        window_start, window_bytes = time.monotonic(), 0
                    chunk = await asyncio.to_thread(response.read1, 64 * 1024)
            if stop_event.is_set():
                reason = "stopped"
                break
            if current_deadline(deadline) is not None and time.time() >= current_deadline(deadline):
                reason = "planned_end"
                break
            append_record_log(rid, "HTTP TS 连接结束，准备重连；重连处可能存在时间戳不连续")
        except Exception as exc:
            if isinstance(exc, OSError) and getattr(exc, "errno", None) in (28, 30, 13):
                raise
            if not total:
                append_record_log(rid, f"HTTP TS 直写初始化失败，回退 FFmpeg：{exc}")
                return None
            append_record_log(rid, f"HTTP TS 接收异常，准备重连：{exc}")
        finally:
            if response is not None:
                await asyncio.to_thread(response.close)
        # Count failed opens as well as successful connections.
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=min(30, 2 ** min(attempts, 5)))
        except asyncio.TimeoutError:
            pass
    return total, reason, attempts


async def _run_ffmpeg_segmented(source: dict, rid: str, output_path: Path,
                                end_at: float | None, stop_event: asyncio.Event, pause_event=None, runtime=None):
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
            while pause_event is not None and not pause_event.is_set():
                if stop_event.is_set() or (current_deadline(end_at) is not None and time.time() >= current_deadline(end_at)):
                    break
                try: await asyncio.wait_for(pause_event.wait(), timeout=1)
                except asyncio.TimeoutError: pass
            if stop_event.is_set():
                reason = "stopped"
                break
            if current_deadline(end_at) is not None and current_deadline(end_at) <= time.time():
                reason = "planned_end"
                break

            cmd = _build_ffmpeg_segment_command(source, "pipe:1")
            cmd[0] = ffmpeg_bin
            if runtime is not None:
                runtime["connection_attempts"] = attempt
                runtime["state"] = "正在连接"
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
            stderr_task = asyncio.create_task(_capture_stderr_stream(proc.stderr, rid, f"FFmpeg {proto}", runtime))
            pump_task = asyncio.create_task(_pump_stdout_to_file(proc.stdout, output_file, rid, runtime))
            waiter = asyncio.create_task(proc.wait())
            last_size = output_path.stat().st_size if output_path.exists() else 0
            last_progress = time.monotonic()
            idle_timed_out = False
            stop_reason = None

            async def stop_child():
                if proc.returncode is None:
                    try:
                        if pause_event is not None and not pause_event.is_set() and os.name != "nt":
                            os.kill(proc.pid, signal.SIGCONT)
                        request_process_stop(proc)
                    except ProcessLookupError:
                        pass
                try:
                    await asyncio.wait_for(asyncio.shield(waiter), timeout=5)
                except asyncio.TimeoutError:
                    if proc.returncode is None:
                        proc.terminate()
                    try:
                        await asyncio.wait_for(asyncio.shield(waiter), timeout=3)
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
                    if current_deadline(end_at) is not None and time.time() >= current_deadline(end_at):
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
            if runtime is not None:
                runtime["state"] = "连接结束，准备重试" if last_code else "连接已结束"
            total_bytes = output_path.stat().st_size if output_path.exists() else 0
            if stop_event.is_set() or stop_reason == "stopped":
                reason = "stopped"
                break
            if (current_deadline(end_at) is not None and time.time() >= current_deadline(end_at)) or stop_reason == "planned_end":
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
        # Synchronize the closed file during the idle postcheck.

    append_record_log(rid, f"FFmpeg 实时合并录制结束：连接次数={attempts}，最终文件累计={total_bytes} bytes，原因={reason}")
    return total_bytes, reason, attempts




def _probe_media(path: Path):
    """Probe bounded samples through stdin so FFprobe cannot scan the recording."""
    try:
        size = path.stat().st_size
        limit = 2 * 1024 * 1024
        with path.open("rb") as stream:
            head = stream.read(limit)
            if size > limit:
                offset = max(0, ((size - limit) // 188) * 188)
                stream.seek(offset)
                tail = stream.read(limit)
            else:
                tail = b""
        def probe_sample(sample, include_streams=False):
            entries = "packet=pts_time,duration_time"
            if include_streams:
                entries += ":stream=codec_type,codec_name,width,height,sample_rate"
            p = subprocess.run(
                [FFPROBE, "-v", "error", "-f", "mpegts", "-probesize", "1048576",
                 "-analyzeduration", "1000000", "-show_entries", entries, "-of", "json", "-i", "pipe:0"],
                input=sample, capture_output=True, timeout=8
            )
            return json.loads(p.stdout or b"{}")
        first = probe_sample(head, True)
        last = probe_sample(tail) if tail else first
        def timestamps(data):
            values = []
            for packet in data.get("packets", []):
                try:
                    pts = float(packet["pts_time"])
                    values.append((pts, pts + float(packet.get("duration_time") or 0)))
                except (KeyError, ValueError, TypeError):
                    pass
            return values
        a, b = timestamps(first), timestamps(last)
        duration = None
        if a and b:
            span = max(x[1] for x in b) - min(x[0] for x in a)
            # MPEG-TS PTS wraps at 2^33 ticks.
            wrap = (2**33) / 90000
            if span < 0 and min(x[0] for x in a) > wrap - 3600:
                span += wrap
            if span > 0:
                duration = round(span, 3)
        return {
            "duration": duration, "size": size, "streams": first.get("streams", []),
            "duration_method": "sample_pts", "probe_sample_bytes": len(head) + len(tail)
        }
    except Exception as e:
        return {"probe_error": str(e)[:1000]}


def _sync_recording_file(path):
    with path.open("rb") as stream:
        os.fsync(stream.fileno())


async def postcheck_loop():
    """Process pending checks serially after the recorder has been idle."""
    idle_since = None
    while True:
        try:
            if active:
                idle_since = None
            else:
                now = time.monotonic()
                if idle_since is None:
                    idle_since = now
                if now - idle_since >= 10:
                    with db() as c:
                        row = c.execute(
                            """SELECT id,output_path,status,planned_duration,quality_json
                               FROM recordings WHERE quality_json LIKE ?
                               ORDER BY started_at LIMIT 1""",
                            ('%"postcheck": "pending"%',)
                        ).fetchone()
                    if row:
                        row = dict(row)
                        rid, path = row["id"], Path(row["output_path"])
                        payload = json.loads(row["quality_json"])
                        try:
                            if not path.is_file():
                                raise FileNotFoundError("录像文件已不存在")
                            try:
                                await asyncio.to_thread(_sync_recording_file, path)
                            except OSError as exc:
                                payload["sync_warning"] = str(exc)[:500]
                            if active:
                                idle_since = None
                                continue
                            if payload.get("ts", {}).get("mode") != "raw_segment_download":
                                probe = await asyncio.to_thread(_probe_media, path)
                                if active:
                                    idle_since = None
                                    continue
                                quality = await asyncio.to_thread(analyze_ts, path, POSTCHECK_SAMPLE_BYTES)
                                quality["scan_mode"] = "head_sample"
                                quality["sample_limit_bytes"] = POSTCHECK_SAMPLE_BYTES
                                file_size = path.stat().st_size
                                if file_size > 2 * POSTCHECK_SAMPLE_BYTES and not active:
                                    tail_offset = ((file_size - POSTCHECK_SAMPLE_BYTES) // 188) * 188
                                    tail = await asyncio.to_thread(analyze_ts, path, POSTCHECK_SAMPLE_BYTES, tail_offset)
                                    quality["scan_mode"] = "head_tail_sample"
                                    quality["tail_sample"] = tail
                                    for key in ("sync_errors", "continuity_errors", "duplicate_packets"):
                                        quality[key] += tail.get(key, 0)
                                payload["ts"] = quality
                                payload["media"] = probe
                            else:
                                probe = payload.get("media", {})
                            payload["postcheck"] = "done"
                            fields = {"quality_json": json.dumps(payload, ensure_ascii=False)}
                            if probe.get("duration") is not None:
                                fields["media_duration"] = probe["duration"]
                                planned = row["planned_duration"]
                                if row["status"] == "completed" and planned and probe["duration"] < planned - max(20, planned * 0.03):
                                    fields.update(status="partial", error="媒体时长短于计划录制时长")
                            if get_recording(rid):
                                update_recording(rid, **fields)
                                append_record_log(rid, "后台检查完成，TS 仅抽查文件首尾")
                        except Exception as exc:
                            payload["postcheck"] = "failed"
                            payload["postcheck_error"] = str(exc)[:500]
                            if get_recording(rid):
                                update_recording(rid, quality_json=json.dumps(payload, ensure_ascii=False))
                                append_record_log(rid, f"后台检查失败：{exc}")
                        idle_since = time.monotonic()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("后台录制检查异常")
        await asyncio.sleep(5)


async def recording_worker(rid, source, output_path, end_at=None, followup_group_id=None):
    stop_event = stop_events[rid]
    started_epoch = time.time()
    planned = max(0, end_at - started_epoch) if end_at else None
    engine = ("HLS 原始 TS 分片下载 · 不解码" if source["protocol"] == "M3U8" else ("FFmpeg RTSP/TCP · 实时合并" if source["protocol"] == "RTSP" else "FFmpeg HTTP · 实时合并"))
    runtime = {"rid": rid, "source_name": source.get("name", rid), "protocol": source.get("protocol", "HTTP"),
               "engine": engine, "state": "等待媒体数据", "bytes_written": 0, "throughput_bps": 0,
               "last_data_at": None, "connection_attempts": 0, "started_at": started_epoch}
    _recording_runtime[rid] = runtime
    monitor = asyncio.create_task(_monitor_size(rid, output_path, stop_event, runtime))
    update_recording(rid, engine=engine, planned_duration=planned)
    append_record_log(rid, f"录制开始：{source['name']}；引擎={engine}")
    status_value = "error"
    error_text = None
    reason = "unknown"
    try:
        deadline = lambda: recording_deadlines.get(rid, end_at)
        if source["protocol"] == "M3U8":
            total_bytes, reason, connection_count, raw_media_duration = await record_hls_raw(
                source, rid, output_path, deadline, stop_event, append_record_log, MAX_RESTARTS, pause_events.get(rid), setting_int("hls_workers_per_channel",3)
            )
        else:
            raw_result = None
            if (source["protocol"] == "HTTP" and get_setting("http_record_mode", "remux") == "raw"
                    and urlparse(source["url"]).scheme in ("http", "https")):
                raw_result = await _record_http_ts_raw(
                    source, rid, output_path, deadline, stop_event, pause_events.get(rid), runtime
                )
            if raw_result is None:
                total_bytes, reason, connection_count = await _run_ffmpeg_segmented(
                    source, rid, output_path, deadline, stop_event, pause_events.get(rid), runtime
                )
            else:
                total_bytes, reason, connection_count = raw_result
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
            # Finalize immediately. Media probing and the bounded TS sample
            # are processed by the idle postcheck worker.
            probe = {"duration": None, "size": output_path.stat().st_size, "streams": []}
            quality = {"mode": "pending", "note": "等待空闲时抽查文件开头"}
        media_duration = probe.get("duration")
        elapsed = max(0, time.time() - started_epoch)
        if media_duration and elapsed >= 30 and abs(float(media_duration) - elapsed) > max(15.0, elapsed * 0.20):
            append_record_log(
                rid,
                f"警告：媒体时长与实际录制时长差异较大（墙钟={elapsed:.1f}s，媒体={float(media_duration):.1f}s）；请检查直播源 PTS/DTS、HLS 分片时间戳及断流情况"
            )
        size = output_path.stat().st_size
        latest_deadline = recording_deadlines.get(rid)
        planned = max(0, latest_deadline - started_epoch) if latest_deadline else None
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
        quality_payload = {"ts": quality, "media": probe, "finish_reason": reason, "postcheck": "pending",
                           "diagnostics": dict(runtime.get("diagnostics", {})),
                           "connections": segment_count}
        update_recording(
            rid, status=status_value, ended_at=iso_now(), error=error_text,
            bytes_written=size, actual_duration=elapsed, media_duration=media_duration,
            segment_count=segment_count, quality_json=json.dumps(quality_payload, ensure_ascii=False)
        )
        invalidate_dashboard_files()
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
        active_processes.pop(rid, None)
        stop_events.pop(rid, None)
        _recording_runtime.pop(rid, None)
        recording_deadlines.pop(rid, None)
        pause_events.pop(rid, None)
        if followup_group_id:
            rec = get_recording(rid) or {}
            final_status = rec.get("status", "error")
            with db() as c:
                c.execute("UPDATE epg_followup_groups SET status=? WHERE id=?",
                          ("done" if final_status in ("completed", "partial") else "failed", followup_group_id))
        async with active_lock:
            active.pop(rid, None)


async def start_recording(source_id, trigger="manual", duration=None, followup_group_id=None, absolute_end=None):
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
        end_at = absolute_end if absolute_end is not None else (time.time() + duration * 60 if duration else None)
        if end_at is not None and end_at <= time.time():
            raise HTTPException(400, "结束时间必须晚于当前时间")
        with db() as c:
            c.execute(
                """INSERT INTO recordings(
                    id,source_id,source_name,status,started_at,output_path,error,trigger_type,end_at,
                    started_epoch,planned_duration,bytes_written,followup_group_id
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,0,?)""",
                (rid, source_id, src["name"], "recording", start.isoformat(timespec="seconds"),
                 str(out), None, trigger, end_at, time.time(), max(0, end_at-time.time()) if end_at else None, followup_group_id)
            )
        stop_events[rid] = asyncio.Event()
        recording_deadlines[rid] = end_at
        pause_events[rid] = asyncio.Event(); pause_events[rid].set()
        task = asyncio.create_task(recording_worker(rid, src, out, end_at, followup_group_id))
        active[rid] = task
        append_record_log(rid, f"任务已创建：{src['name']}，计划时长={duration or '手动停止'}")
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


def _followup_title_key(title):
    value = unicodedata.normalize("NFKC", str(title or "")).casefold()
    value = re.sub(r"[\s\u3000]+", " ", value).strip()
    return value


def _episode_number(value):
    """Parse a small Chinese/Arabic episode numeral without guessing."""
    value = unicodedata.normalize("NFKC", str(value or "")).strip()
    if value.isdigit():
        return int(value)
    digits = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if not value or any(ch not in digits and ch != "十" for ch in value):
        return None
    if "十" not in value:
        return int("".join(str(digits[ch]) for ch in value))
    left, _, right = value.partition("十")
    tens = digits[left] if left else 1
    ones = digits[right] if right else 0
    return tens * 10 + ones


def _series_identity(title):
    """Return a conservative series identity; only explicit episode markers are stripped."""
    original = unicodedata.normalize("NFKC", str(title or "")).strip()
    value = re.sub(r"\s+", " ", original).strip()
    season = episode = None
    patterns = [
        # S01E02 / S1 E2
        r"(?i)[\s._-]*S(\d{1,3})\s*E(\d{1,4})\s*$",
        # Season 1 Episode 2
        r"(?i)[\s,._-]*Season\s*(\d{1,3})\s*[,._ -]*Episode\s*(\d{1,4})\s*$",
        # 第2季第3集 / 第二季第三集
        r"第([0-9零〇一二两三四五六七八九十]+)季[\s._-]*第([0-9零〇一二两三四五六七八九十]+)(?:集|话|回)$",
        # 电视剧节目单常见写法：剧名(7)、剧名（07）
        r"()[\s._-]*[（(]\s*0*(\d{1,4})\s*[）)]$",
    ]
    for pattern in patterns:
        match = re.search(pattern, value)
        if match:
            season = _episode_number(match.group(1))
            episode = _episode_number(match.group(2))
            value = value[:match.start()].rstrip(" \t-_.:：,，、()（）[]【】")
            break
    if episode is None:
        # Episode-only markers, deliberately anchored at the end to avoid
        # stripping numbers that are part of a programme's actual name.
        patterns = [
            r"(?i)[\s._-]*(?:Episode|EP)\s*0*(\d{1,4})\s*$",
            r"[\s._-]*第([0-9零〇一二两三四五六七八九十]+)(?:集|话|回)$",
        ]
        for pattern in patterns:
            match = re.search(pattern, value)
            if match:
                episode = _episode_number(match.group(1))
                value = value[:match.start()].rstrip(" \t-_.:：,，、()（）[]【】")
                break
    series_title = value or original
    return {"series_title": series_title, "series_key": _followup_title_key(series_title),
            "season_number": season, "episode_number": episode}


def scan_epg_followups():
    """Queue the next airing; merge adjacent episodes of the same series per local day."""
    now = time.time()
    with db() as c:
        rules = [dict(r) for r in c.execute("SELECT * FROM epg_followups WHERE enabled=1")]
        for rule in rules:
            pending = c.execute("SELECT 1 FROM epg_followup_groups WHERE followup_id=? AND status IN ('queued','recording') LIMIT 1", (rule["id"],)).fetchone()
            if pending:
                continue
            identity = _series_identity(rule.get("series_title") or rule["title"])
            stored_series_key = rule.get("series_key") or ""
            # Rules created by older builds stored the complete episode title.
            # Re-derive those keys once when an explicit episode marker exists.
            series_key = (identity["series_key"] if stored_series_key == rule["title_key"]
                          else stored_series_key) or identity["series_key"] or rule["title_key"]
            rows = c.execute("SELECT id,start_ts,stop_ts,title FROM epg_programmes WHERE channel_id=? AND start_ts>=? ORDER BY start_ts,stop_ts,id",
                             (rule["channel_id"], rule["anchor_start_ts"])).fetchall()
            groups = []
            previous_was_series = False
            for raw in rows:
                row = dict(raw)
                row_identity = _series_identity(row["title"])
                is_series = row_identity["series_key"] == series_key
                if not is_series:
                    previous_was_series = False
                    continue
                day = datetime.fromtimestamp(row["start_ts"], TZ).date()
                # Only merge when the immediately preceding EPG entry is this
                # series too; unrelated programmes must break the chain.
                if groups and previous_was_series and groups[-1]["day"] == day and row["start_ts"] - groups[-1]["stop_ts"] <= 15 * 60:
                    groups[-1]["stop_ts"] = max(groups[-1]["stop_ts"], row["stop_ts"])
                    groups[-1]["ids"].append(row["id"])
                else:
                    day_sequence = 1 + sum(1 for group in groups if group["day"] == day)
                    groups.append({"day": day, "day_sequence": day_sequence, "start_ts": row["start_ts"],
                                   "stop_ts": row["stop_ts"], "ids": [row["id"]]})
                previous_was_series = True
            chosen = None
            group_key = None
            for candidate in groups:
                if candidate["stop_ts"] + rule["padding_after"] * 60 <= now:
                    continue
                candidate_key = f"{rule['channel_id']}|{series_key}|{candidate['day'].isoformat()}|{candidate['day_sequence']}"
                seen = c.execute("SELECT 1 FROM epg_followup_groups WHERE followup_id=? AND group_key=?", (rule["id"], candidate_key)).fetchone()
                if not seen:
                    chosen, group_key = candidate, candidate_key
                    break
            if not chosen:
                continue
            gid = str(uuid.uuid4())
            c.execute("INSERT INTO epg_followup_groups(id,followup_id,group_key,start_ts,stop_ts,status,created_at) VALUES(?,?,?,?,?,'queued',?)",
                      (gid, rule["id"], group_key, chosen["start_ts"], chosen["stop_ts"], iso_now()))
            scheduled_start = max(now, chosen["start_ts"] - rule["padding_before"] * 60)
            end_at = chosen["stop_ts"] + rule["padding_after"] * 60
            duration = max(1, int(math.ceil((end_at - scheduled_start) / 60)))
            dt = datetime.fromtimestamp(scheduled_start, TZ)
            qid = str(uuid.uuid4())
            end_dt = datetime.fromtimestamp(end_at, TZ)
            end_time = end_dt.strftime("%H:%M")
            c.execute("INSERT INTO schedules(id,source_id,name,repeat,start_time,end_time,start_date,weekdays,duration_minutes,enabled,next_run,created_at,followup_id,followup_group_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (qid, rule["channel_id"], f"追剧：{rule.get('series_title') or rule['title']}", "once", dt.strftime("%H:%M"), end_time, dt.strftime("%Y-%m-%d"), "", duration, 1, scheduled_start, iso_now(), rule["id"], gid))
            c.execute("UPDATE epg_followup_groups SET schedule_id=? WHERE id=?", (qid, gid))


async def schedule_loop():
    last_followup_scan = 0
    while True:
        try:
            if time.time() - last_followup_scan >= 60:
                with db() as c:
                    scan_enabled = c.execute("SELECT 1 FROM epg_followups WHERE enabled=1 LIMIT 1").fetchone()
                if scan_enabled:
                    scan_epg_followups()
                last_followup_scan = time.time()
            with db() as c:
                due = [dict(x) for x in c.execute(
                    "SELECT * FROM schedules WHERE enabled=1 AND next_run IS NOT NULL AND next_run<=?",
                    (time.time(),)
                )]
            for s in due:
                # A task may have been disabled while another due task was starting.
                with db() as c:
                    fresh = c.execute("SELECT * FROM schedules WHERE id=? AND enabled=1 AND next_run IS NOT NULL AND next_run<=?", (s["id"], time.time())).fetchone()
                if not fresh:
                    continue
                s = dict(fresh)
                try:
                    # New schedules use start/end clock times (end earlier than
                    # start means the next day). Keep >24h legacy schedules intact.
                    duration = int(s.get("duration_minutes") or 60)
                    if duration <= 24 * 60 and s.get("end_time"):
                        try:
                            duration = schedule_duration_minutes(s["start_time"], s["end_time"])
                        except ValueError:
                            log.warning("定时任务 %s 的结束时间无效，跳过本次执行", s["id"])
                            raise
                    if s.get("stop_at") and s["stop_at"] <= time.time():
                        with db() as c:
                            if s["repeat"] == "once":
                                c.execute("DELETE FROM schedules WHERE id=?", (s["id"],))
                            else:
                                nxt = next_occurrence(s["repeat"], s["start_time"], s["start_date"], s["weekdays"])
                                c.execute("UPDATE schedules SET next_run=?,stop_at=NULL WHERE id=? AND enabled=1", (nxt,s["id"]))
                        continue
                    rec = await start_recording(s["source_id"], "scheduled", duration, s.get("followup_group_id"), s.get("stop_at"))
                    if s.get("followup_group_id"):
                        with db() as c:
                            c.execute("UPDATE epg_followup_groups SET status=CASE WHEN status='queued' THEN 'recording' ELSE status END,recording_id=? WHERE id=?", (rec["id"], s["followup_group_id"]))
                    if s["repeat"] == "once":
                        with db() as c:
                            c.execute("DELETE FROM schedules WHERE id=?", (s["id"],))
                    else:
                        nxt = next_occurrence(s["repeat"], s["start_time"], s["start_date"], s["weekdays"], after=now_local() + timedelta(seconds=1))
                        with db() as c:
                            c.execute("UPDATE schedules SET next_run=?,stop_at=NULL WHERE id=? AND enabled=1", (nxt, s["id"]))
                except Exception as e:
                    retry_at = time.time() + 60
                    with db() as c:
                        c.execute("UPDATE schedules SET next_run=? WHERE id=? AND enabled=1", (retry_at, s["id"]))
                    log.error("定时录制启动失败 %s，60 秒后重试：%s", s["id"], e)
        except Exception:
            log.exception("调度循环异常")
        await asyncio.sleep(2)

def cleanup_logs():
    cutoff = time.time() - 7 * 86400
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
    global scheduler_task, epg_sync_task, RECORD_DIR
    init_db()
    with db() as c:
        saved_dir = c.execute("SELECT value FROM settings WHERE key='record_dir'").fetchone()
    if saved_dir and saved_dir["value"]:
        RECORD_DIR = Path(saved_dir["value"]).expanduser().resolve()
        RECORD_DIR.mkdir(parents=True, exist_ok=True)
    configure_global_limits(setting_int("hls_global_buffer_mb",512),setting_int("hls_global_queue",18),setting_int("hls_per_channel_queue",18))
    configure_monitor_log_dir(LOG_DIR / "hls-monitor")
    cleanup_logs()
    with db() as c:
        c.execute(
            "UPDATE recordings SET status='interrupted',ended_at=?,error=? WHERE status IN ('recording','paused','stopping')",
            (iso_now(), "服务重启时录制进程中断")
        )
    scheduler_task = asyncio.create_task(schedule_loop())
    epg_sync_task = asyncio.create_task(epg_sync_loop())
    postcheck_task = asyncio.create_task(postcheck_loop())
    update_task = asyncio.create_task(update_loop())
    yield
    update_task.cancel()
    await asyncio.gather(update_task, return_exceptions=True)
    postcheck_task.cancel()
    await asyncio.gather(postcheck_task, return_exceptions=True)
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


app=FastAPI(title="Live Recorder",version=APP_VERSION,lifespan=lifespan)
from .updates import setup_updates
update_loop = setup_updates(app, lambda *a: get_setting(*a), lambda v: set_settings(v), APP_VERSION)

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
    repeat:str; start_time:str; end_time:str; start_date:str|None=None
    weekdays:list[int]=Field(default_factory=list)
    enabled:bool=True

class RecordingWindowIn(BaseModel):
    start_at: str
    end_at: str

class RecordingEndIn(BaseModel):
    end_at: str

def parse_local_datetime(value):
    try:
        dt = datetime.fromisoformat(value)
        return dt.replace(tzinfo=TZ) if dt.tzinfo is None else dt.astimezone(TZ)
    except (ValueError, TypeError):
        raise HTTPException(400, "日期时间格式无效")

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
    return {"ok":all(engines.values()),"version":APP_VERSION,"running":count_running(),"max_concurrent":setting_int("max_concurrent",0),"timezone":TZ_NAME,"local_date":now_local().strftime("%Y-%m-%d"),"engines":engines}
@app.get("/api/monitor")
async def monitor_status():
    """Compatibility view of the protocol-neutral runtime monitor."""
    stats = await runtime_stats()
    hls_tasks = stats.get("tasks", [])
    recordings = []
    for row in hls_tasks:
        rec = get_recording(row["rid"])
        if not rec:
            continue
        elapsed = row.get("elapsed_seconds", 0)
        size = row.get("bytes_written", 0)
        recordings.append({
            "recording_id": row["rid"], "channel": row.get("source_name"),
            "status": rec.get("status"), "engine": row.get("engine"),
            "started_at": rec.get("started_at"), "elapsed_seconds": elapsed,
            "bytes_written": size, "current_bytes_per_second": row.get("throughput_bps", 0),
            "average_bytes_per_second": size / elapsed if elapsed else 0,
            "file_name": Path(rec["output_path"]).name,
        })
    hls = []
    for row in hls_tasks:
        if row.get("protocol") != "M3U8":
            continue
        item = dict(row)
        item.update(recording_id=row["rid"], channel=row.get("source_name"),
                    queue_size=row.get("queued_downloads", 0),
                    waiting_write_segments=row.get("waiting_write", 0),
                    pending_segments=row.get("pending_reserved", 0),
                    buffer_waiting_workers=row.get("workers_waiting_payload", 0),
                    playlist_min_seq=row.get("latest_playlist_min_seq"),
                    playlist_max_seq=row.get("latest_playlist_max_seq"))
        hls.append(item)
    return {
        "updated_at": iso_now(), "recordings": recordings, "hls_channels": hls,
        "summary": {
            "active_recordings": len(recordings), "hls_channels": len(hls),
            "total_bytes_written": sum(r["bytes_written"] for r in recordings),
            "total_bytes_per_second": sum(r["current_bytes_per_second"] for r in recordings),
            "global_buffer_limit_mb": stats.get("global_payload_limit_mb", 0),
            "global_buffer_reserved_mb": stats.get("global_payload_used_mb", 0),
            "global_pending_slots_limit": stats.get("global_pending_limit", 0),
            "global_pending_slots_used": stats.get("global_pending_used", 0),
        },
    }

@app.get("/api/monitor/logs/dates")
async def monitor_log_dates():
    from .hls_raw import get_monitor_log_dates
    return {"dates": get_monitor_log_dates()}

@app.get("/api/monitor/logs/{date_text}")
async def download_monitor_log(date_text: str):
    return await runtime_stats_logs(date_text)


@app.get("/api/runtime-stats/log-days")
async def runtime_stats_log_days():
    """List available daily HLS monitor logs, newest first."""
    from .hls_raw import get_monitor_log_dates
    return {"dates": get_monitor_log_dates()}

@app.get("/api/runtime-stats/logs")
async def runtime_stats_logs(date: str | None = None):
    """Download a selected daily HLS resource-monitor JSONL log."""
    from .hls_raw import get_monitor_log_for_date
    path = get_monitor_log_for_date(date) if date else get_latest_monitor_log()
    if path is None or not path.is_file():
        raise HTTPException(404, "找不到所选日期的 HLS 资源监控日志。")
    return FileResponse(path, media_type="application/x-ndjson", filename=path.name)


@app.get("/api/runtime-stats")
async def runtime_stats():
    """Protocol-neutral recording telemetry plus HLS-specific queue metrics."""
    hls = get_runtime_stats()
    hls_by_id = {str(item.get("rid")): item for item in hls.get("tasks", [])}
    task_rows = []
    for rid, runtime in list(_recording_runtime.items()):
        row = dict(runtime)
        if row.get("protocol") == "M3U8":
            row.update(hls_by_id.get(str(rid), {}))
            row["state"] = "HLS 分片下载中" if row.get("active_downloads", 0) else row.get("state", "等待媒体数据")
        row["elapsed_seconds"] = max(0, round(time.time() - float(row.get("started_at", time.time())), 1))
        task_rows.append(row)
    return {**hls, "active_recordings": len(task_rows), "tasks": task_rows}
@app.get("/api/settings")
async def get_settings():
    buffer_mb=setting_int("hls_global_buffer_mb",512)
    return {"http_record_mode":get_setting("http_record_mode","remux"),"max_concurrent":setting_int("max_concurrent",0),"hls_workers_per_channel":setting_int("hls_workers_per_channel",3),"hls_global_buffer_mb":buffer_mb,"hls_global_queue":setting_int("hls_global_queue",18),"hls_per_channel_queue":setting_int("hls_per_channel_queue",18),"frontend_log_cache":setting_int("frontend_log_cache",100),"record_dir":str(RECORD_DIR),
            "listen_port":LISTEN_PORT,"port_editable":os.getenv("LIVERECORDER_MANAGED_PORT")=="1"}
@app.put("/api/settings")
async def put_settings(payload:dict):
    global RECORD_DIR
    http_mode=payload.get("http_record_mode",get_setting("http_record_mode","remux"))
    if http_mode not in ("remux","raw"):
        raise HTTPException(400,"HTTP 录制模式无效")
    try: n=int(payload.get("max_concurrent",0))
    except: raise HTTPException(400,"并发上限必须是整数")
    if n<0 or n>100: raise HTTPException(400,"并发上限范围为 0-100，0 表示不限制")
    try:
        hls_workers=int(payload.get("hls_workers_per_channel",setting_int("hls_workers_per_channel",3)))
        current_buffer=setting_int("hls_global_buffer_mb",512)
        # Backward compatibility for an older frontend; new versions send the byte budget in MB.
        if "hls_global_buffer_mb" in payload:
            buffer_mb=int(payload.get("hls_global_buffer_mb",current_buffer))
        elif "hls_global_payload_slots" in payload:
            buffer_mb=int(payload.get("hls_global_payload_slots"))*128
        else:
            buffer_mb=current_buffer
        queue_limit=int(payload.get("hls_global_queue",setting_int("hls_global_queue",18)))
        per_channel_queue=int(payload.get("hls_per_channel_queue",setting_int("hls_per_channel_queue",18)))
        log_cache=int(payload.get("frontend_log_cache",setting_int("frontend_log_cache",100)))
    except Exception: raise HTTPException(400,"性能参数必须是整数")
    if not 1<=hls_workers<=12: raise HTTPException(400,"单频道分片并发数范围为 1-12")
    if not 128<=buffer_mb<=2048: raise HTTPException(400,"全局 HLS 缓存预算范围为 128-2048MB")
    if not 1<=queue_limit<=256: raise HTTPException(400,"全局待处理名额范围为 1-256")
    if not 1<=per_channel_queue<=18: raise HTTPException(400,"单频道待处理分片上限范围为 1-18")
    if not 20<=log_cache<=1000: raise HTTPException(400,"前端日志缓存范围为 20-1000")
    if active and (buffer_mb!=setting_int("hls_global_buffer_mb",512) or queue_limit!=setting_int("hls_global_queue",18) or per_channel_queue!=setting_int("hls_per_channel_queue",18)):
        raise HTTPException(409,"录制进行中不能调整缓存或队列容量，请停止所有录制后再修改")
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
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('http_record_mode',?)",(http_mode,))
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('max_concurrent',?)",(str(n),))
        for k,v in (("hls_workers_per_channel",hls_workers),("hls_global_buffer_mb",buffer_mb),("hls_global_queue",queue_limit),("hls_per_channel_queue",per_channel_queue),("frontend_log_cache",log_cache)):
            c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(k,str(v)))
        if "record_dir" in payload:
            c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('record_dir',?)",(new_dir,))
    if not active:
        configure_global_limits(buffer_mb,queue_limit,per_channel_queue)
    if "record_dir" in payload:
        RECORD_DIR = Path(new_dir)
        write_runtime_config({"record_dir":new_dir})
    return {"max_concurrent":n,"hls_workers_per_channel":hls_workers,"hls_global_buffer_mb":buffer_mb,"hls_global_queue":queue_limit,"hls_per_channel_queue":per_channel_queue,"frontend_log_cache":log_cache,"record_dir":str(RECORD_DIR),"listen_port":new_port,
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
_probe_slots = asyncio.Semaphore(2)
_probing = set()

def _url_hash(url):
    return hashlib.sha256(url.encode()).hexdigest()

@app.get("/api/source-probes")
async def source_probes():
    with db() as c:
        rows = c.execute("SELECT p.source_id,p.url_hash,p.result,s.url FROM source_probes p JOIN sources s ON s.id=p.source_id").fetchall()
    return {r["source_id"]:json.loads(r["result"]) for r in rows if r["url_hash"]==_url_hash(r["url"])}

def _sample_http_source(url, seconds=4):
    start=time.monotonic()
    req=urllib.request.Request(url,headers={"User-Agent":"LiveRecorder/2","Accept-Encoding":"identity"})
    data=bytearray()
    with urllib.request.urlopen(req,timeout=7) as response:
        first=response.read1(65536)
        first_ms=round((time.monotonic()-start)*1000)
        data.extend(first)
        until=time.monotonic()+seconds
        while time.monotonic()<until and len(data)<24*1024*1024:
            chunk=response.read1(min(65536,24*1024*1024-len(data)))
            if not chunk: break
            data.extend(chunk)
    return bytes(data),first_ms

def _sample_ts_continuity(data):
    if not is_ts(data): return None
    monitor=TSMonitor()
    monitor.feed(data,final=True)
    stats=monitor.stats
    return {"continuity_errors":stats["continuity_errors"],"sync_errors":stats["sync_losses"],
            "packets":stats["packets"],"sample_bytes":len(data),"discarded_bytes":stats["discarded_bytes"],
            "continuity_rate":stats["continuity_errors"]/max(1,stats["packets"])}

def _probe_grade(ts, stderr, video):
    reasons=[]
    if ts and ts["continuity_errors"]:
        reasons.append("TS 连续计数异常")
    if ts and ts["sync_errors"]:
        reasons.append("TS 包边界失步")
    message=stderr.decode("utf-8","replace").strip()[:1200]
    if message:
        reasons.append("FFprobe 探测提示")
    if ts and (ts["continuity_rate"] >= 0.005 or ts["sync_errors"] >= 3):
        state="severe"
    elif ts and (ts["continuity_errors"] or ts["sync_errors"]):
        state="warning"
    elif not video.get("width") or not video.get("height"):
        state="incomplete"
        reasons.append("视频参数尚未完整识别")
    else:
        state="ok"
    return state,reasons,message

async def _probe_source_once(sid, src, attempt):
    started=time.monotonic()
    proc=None
    stage="读取录像样本"
    result={"checked_at":iso_now(),"state":"error","attempt":attempt}
    try:
        started=time.monotonic()
        with db() as c:
            rec=c.execute("SELECT output_path FROM recordings WHERE source_id=? AND status='recording' ORDER BY started_at DESC LIMIT 1",(sid,)).fetchone()
        sample=None
        from_recording=False
        first_ms=None
        target=src["url"]
        if rec:
            try:
                with Path(rec["output_path"]).open("rb") as stream:
                    size=stream.seek(0,2)
                    stream.seek(max(0,((size-8*1024*1024)//188)*188))
                    sample=await asyncio.to_thread(stream.read, 8*1024*1024)
                if sample:
                    target="pipe:0"
                    from_recording=True
            except OSError:
                sample=None
        if not sample and src["protocol"]=="HTTP":
            stage="连接或采样"
            sample,first_ms=await asyncio.to_thread(_sample_http_source,src["url"],4 if attempt==1 else 6)
            if sample: target="pipe:0"
        ts_stats=await asyncio.to_thread(_sample_ts_continuity,sample) if sample else None
        stage="媒体识别"
        args=[FFPROBE,"-v","error","-rw_timeout","7000000","-probesize","8000000",
              "-analyzeduration","5000000"]
        if src["protocol"]=="RTSP" and target!="pipe:0":
            args += ["-rtsp_transport","tcp"]
        args += ["-read_intervals","%+5","-show_streams","-show_packets",
                 "-show_entries","stream=index,codec_type,codec_name,width,height,avg_frame_rate,sample_rate,channels,bit_rate:packet=stream_index,size,pts_time",
                 "-of","json",target]
        proc=await asyncio.create_subprocess_exec(*args,stdin=asyncio.subprocess.PIPE if sample else asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
        out,err=await asyncio.wait_for(proc.communicate(sample),timeout=18)
        if proc.returncode or not out: raise ValueError("未收到有效媒体数据")
        info=json.loads(out)
        streams=info.get("streams",[])
        video=next((x for x in streams if x.get("codec_type")=="video"),None)
        audio=next((x for x in streams if x.get("codec_type")=="audio"),None)
        if not video: raise ValueError("未检测到视频流")
        packets=info.get("packets",[])
        pts=[float(x["pts_time"]) for x in packets if x.get("pts_time") not in (None,"N/A") and x.get("stream_index")==video.get("index")]
        span=max(pts)-min(pts) if len(pts)>1 else 0
        size=sum(int(x.get("size",0)) for x in packets)
        state,reasons,probe_message=_probe_grade(ts_stats,err,video)
        result.update(state=state,reasons=reasons,probe_message=probe_message,video=video,audio=audio,
            bitrate=round(size*8/span) if 0.5<=span<=10 else None,ts=ts_stats,first_data_ms=first_ms,from_recording=from_recording,
            elapsed_seconds=round(time.monotonic()-started,2))
    except asyncio.TimeoutError:
        result["message"]=stage+"超时"
    except (TimeoutError, urllib.error.URLError) as exc:
        result["message"]=stage+"失败："+str(exc)[:160]
    except Exception as exc:
        result["message"]=stage+"失败："+str(exc)[:160]
    finally:
        if proc and proc.returncode is None:
            proc.kill()
            await proc.wait()
    result["elapsed_seconds"]=round(time.monotonic()-started,2)
    return result


@app.post("/api/sources/{sid}/probe")
async def probe_source(sid:str):
    src=get_source(sid)
    if not src: raise HTTPException(404,"频道不存在")
    if sid in _probing: raise HTTPException(409,"频道正在检测")
    _probing.add(sid)
    try:
        url_hash=_url_hash(src["url"])
        with db() as c:
            row=c.execute("SELECT result FROM source_probes WHERE source_id=? AND url_hash=?",(sid,url_hash)).fetchone()
        previous=json.loads(row["result"]) if row else {}
        last_success=previous if previous.get("state") not in (None,"error") else previous.get("last_success")
        async with _probe_slots:
            for attempt in (1,2):
                try:
                    result=await asyncio.wait_for(_probe_source_once(sid,src,attempt),timeout=32)
                except asyncio.TimeoutError:
                    result={"checked_at":iso_now(),"state":"error","message":"检测总耗时超限","attempt":attempt}
                if result["state"]!="error": break
                if attempt==1: await asyncio.sleep(1)
        if result["state"]=="error" and last_success:
            result["last_success"]=last_success
        with db() as c:
            c.execute("INSERT OR REPLACE INTO source_probes(source_id,url_hash,result) VALUES(?,?,?)",
                      (sid,url_hash,json.dumps(result,ensure_ascii=False)))
        return result
    finally:
        _probing.discard(sid)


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

@app.post("/api/sources/{sid}/record-window")
async def record_window(sid: str, data: RecordingWindowIn):
    src = get_source(sid)
    if not src or not src["enabled"]:
        raise HTTPException(400, "频道不存在或未启用")
    start, end = parse_local_datetime(data.start_at), parse_local_datetime(data.end_at)
    now = now_local()
    if end <= max(start, now):
        raise HTTPException(400, "结束时间必须晚于开始时间和当前时间")
    if start <= now:
        rec = await start_recording(sid, "manual", absolute_end=end.timestamp())
        return {"recording": rec, "scheduled": False}
    qid = str(uuid.uuid4())
    duration = max(1, math.ceil((end-start).total_seconds()/60))
    with db() as c:
        c.execute("""INSERT INTO schedules(id,source_id,name,repeat,start_time,end_time,start_date,
                     weekdays,duration_minutes,enabled,next_run,created_at,stop_at)
                     VALUES(?,?,?,'once',?,?,?,'',?,1,?,?,?)""",
                  (qid,sid,src["name"],start.strftime("%H:%M"),end.strftime("%H:%M"),
                   start.strftime("%Y-%m-%d"),duration,start.timestamp(),iso_now(),end.timestamp()))
    return {"scheduled": True, "id": qid}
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
            # 先遵循系统 HTTP(S)_PROXY 环境变量，再尝试直连 IPv4。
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
                # 最后强制 IPv4，规避运行环境没有 IPv6 默认路由的情况。
                ("IPv4直连",urllib.request.build_opener(urllib.request.ProxyHandler({}),IPv4HTTPHandler,IPv4HTTPSHandler)),
            ]
            req=urllib.request.Request(url,headers={
                "User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36 LiveRecorder/1.0.0",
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
            raise RuntimeError(f"节目单下载失败（系统代理、直连双栈、IPv4 直连共尝试 4 次）：{detail}。请检查运行环境的出站网络、DNS、代理设置或源站访问限制")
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
async def schedule_epg_programme(programme_id:int, payload:dict|None=None):
    payload = payload or {}
    before = int(payload.get("padding_before", 5))
    after = int(payload.get("padding_after", 5))
    if before not in (5, 10) or after not in (5, 10):
        raise HTTPException(400, "录制前后延长时间仅支持 5 或 10 分钟")
    with db() as c:
        row=c.execute("SELECT p.*,s.name AS source_name FROM epg_programmes p JOIN sources s ON s.id=p.channel_id WHERE p.id=?", (programme_id,)).fetchone()
    if not row:
        raise HTTPException(404,"节目不存在")
    title = str(row["title"] or "").strip()
    identity = _series_identity(title)
    title_key = _followup_title_key(title)
    series_key = identity["series_key"] or title_key
    if not title_key or not series_key:
        raise HTTPException(400,"节目名称为空，无法创建追剧计划")
    fid = str(uuid.uuid4())
    with db() as c:
        existing_rules = [dict(item) for item in c.execute(
            "SELECT id,title,title_key,series_key,series_title FROM epg_followups WHERE channel_id=? AND enabled=1",
            (row["channel_id"],))]
        for existing_rule in existing_rules:
            existing_identity = _series_identity(existing_rule.get("series_title") or existing_rule["title"])
            stored_key = existing_rule.get("series_key") or ""
            effective_key = (existing_identity["series_key"] if stored_key == existing_rule["title_key"]
                             else stored_key) or existing_identity["series_key"] or existing_rule["title_key"]
            if effective_key == series_key:
                raise HTTPException(409,"该频道的电视剧系列已在追剧列表中")
        c.execute("INSERT INTO epg_followups(id,channel_id,title,title_key,series_key,series_title,anchor_start_ts,padding_before,padding_after,enabled,created_at) VALUES(?,?,?,?,?,?,?,?,?,1,?)",
                  (fid,row["channel_id"],title,title_key,series_key,identity["series_title"],row["start_ts"],before,after,iso_now()))
    scan_epg_followups()
    return {"mode":"followup","id":fid,"message":"已添加持续追剧计划，后续节目将根据 EPG 自动安排录制"}


@app.get("/api/epg/followups")
async def list_epg_followups():
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT f.*,s.name AS channel_name,(SELECT COUNT(*) FROM epg_followup_groups g WHERE g.followup_id=f.id AND g.status='queued') AS queued_count FROM epg_followups f LEFT JOIN sources s ON s.id=f.channel_id ORDER BY f.created_at DESC")]
    return rows


@app.post("/api/epg/followups/{followup_id}/toggle")
async def toggle_epg_followup(followup_id:str):
    with db() as c:
        row=c.execute("SELECT * FROM epg_followups WHERE id=?",(followup_id,)).fetchone()
        if not row: raise HTTPException(404,"追剧计划不存在")
        enabled=not bool(row["enabled"])
        c.execute("UPDATE epg_followups SET enabled=? WHERE id=?",(int(enabled),followup_id))
        if not enabled:
            c.execute("DELETE FROM schedules WHERE followup_id=?",(followup_id,))
            c.execute("DELETE FROM epg_followup_groups WHERE followup_id=? AND status='queued'",(followup_id,))
    return {"ok":True,"enabled":enabled}


@app.delete("/api/epg/followups/{followup_id}")
async def delete_epg_followup(followup_id:str):
    with db() as c:
        c.execute("DELETE FROM schedules WHERE followup_id=?",(followup_id,))
        c.execute("DELETE FROM epg_followup_groups WHERE followup_id=?",(followup_id,))
        c.execute("DELETE FROM epg_followups WHERE id=?",(followup_id,))
    return {"ok":True}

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
            r["file_exists"] = p.is_file()
            r["file_size"] = p.stat().st_size if r["file_exists"] else 0
        except Exception:
            r["file_exists"] = False
            r["file_size"] = 0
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
    runtime=_recording_runtime.get(rid, {})
    quality=json.loads(rec["quality_json"]) if rec.get("quality_json") else {}
    if runtime:
        quality["diagnostics"]=dict(runtime.get("diagnostics", {}))
    return {
        "engine":rec.get("engine"), "status":rec.get("status"),
        "bytes_written":rec.get("bytes_written") or 0,
        "actual_duration":rec.get("actual_duration"),
        "planned_duration":rec.get("planned_duration"),
        "media_duration":rec.get("media_duration"),
        "segment_count":rec.get("segment_count"),
        "quality":quality
    }


@app.post("/api/recordings/{rid}/stop")
async def stop_source(rid:str): return await stop_recording(rid)

@app.put("/api/recordings/{rid}/end")
async def change_recording_end(rid: str, data: RecordingEndIn):
    rec = get_recording(rid)
    if not rec or rid not in recording_deadlines or rec["status"] not in ("recording", "paused"):
        raise HTTPException(409, "仅可修改正在录制或已暂停任务的结束时间")
    end = parse_local_datetime(data.end_at).timestamp()
    if end <= time.time():
        raise HTTPException(400, "结束时间必须晚于当前时间")
    recording_deadlines[rid] = end
    update_recording(rid, end_at=end, planned_duration=max(0, end-float(rec["started_epoch"] or time.time())))
    append_record_log(rid, "任务结束时间已修改：" + datetime.fromtimestamp(end,TZ).isoformat(timespec="minutes"))
    return get_recording(rid)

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
    if r["status"] in ("recording","paused","stopping"): raise HTTPException(409,"请先停止录制")
    if delete_file:
        p=Path(r["output_path"])
        try:
            if p.exists() and p.resolve().is_relative_to(RECORD_DIR.resolve()): p.unlink()
        except Exception as e: raise HTTPException(500,"删除录像文件失败："+str(e))
    # The explicit record-delete action removes the database entry and its
    # recording log. Deleting a media file from the Files page is independent.
    log_path = (RECORD_LOG_DIR / f"{rid}.log").resolve()
    try:
        if log_path.is_relative_to(RECORD_LOG_DIR.resolve()) and log_path.is_file():
            log_path.unlink()
    except Exception as e:
        raise HTTPException(500,"删除录制日志失败："+str(e))
    with db() as c: c.execute("DELETE FROM recordings WHERE id=?",(rid,))
    invalidate_dashboard_files()
    return {"ok":True}
@app.get("/api/schedules")
async def list_schedules():
    with db() as c: return [dict(x) for x in c.execute("SELECT q.*,s.name AS source_name FROM schedules q LEFT JOIN sources s ON s.id=q.source_id ORDER BY q.enabled DESC, CASE WHEN q.enabled=1 AND q.next_run IS NULL THEN 1 ELSE 0 END, CASE WHEN q.enabled=1 THEN q.next_run END ASC, q.created_at DESC, q.id DESC")]
@app.post("/api/schedules")
async def create_schedule(data:ScheduleIn):
    if not get_source(data.source_id): raise HTTPException(404,"频道不存在")
    if data.repeat not in ("once","daily","weekly"): raise HTTPException(400,"重复方式无效")
    try:
        duration = schedule_duration_minutes(data.start_time, data.end_time)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if data.repeat in ("once","daily","weekly") and not data.start_date: raise HTTPException(400,"请选择开始日期")
    if data.repeat=="weekly" and not data.weekdays: raise HTTPException(400,"每周任务至少选择一天")
    if any(x<0 or x>6 for x in data.weekdays): raise HTTPException(400,"星期值无效")
    try:
        nxt, stop_at = schedule_window(data.repeat,data.start_time,data.end_time,data.start_date,",".join(map(str,data.weekdays)))
    except ValueError as exc:
        raise HTTPException(400,str(exc))
    if data.enabled and not nxt: raise HTTPException(400,"无法计算下次执行时间")
    qid=str(uuid.uuid4())
    with db() as c:
        c.execute("INSERT INTO schedules(id,source_id,name,repeat,start_time,end_time,start_date,weekdays,duration_minutes,enabled,next_run,created_at,stop_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (qid,data.source_id,data.name,data.repeat,data.start_time,data.end_time,data.start_date,",".join(map(str,data.weekdays)),duration,int(data.enabled),nxt if data.enabled else None,iso_now(),stop_at))
    return {"id":qid}
@app.put("/api/schedules/{qid}")
async def update_schedule(qid:str, data:ScheduleIn):
    if not get_source(data.source_id): raise HTTPException(404,"频道不存在")
    if data.repeat not in ("once","daily","weekly"): raise HTTPException(400,"重复方式无效")
    try:
        duration = schedule_duration_minutes(data.start_time, data.end_time)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if data.repeat in ("once","daily","weekly") and not data.start_date: raise HTTPException(400,"请选择开始日期")
    if data.repeat=="weekly" and not data.weekdays: raise HTTPException(400,"每周任务至少选择一天")
    if any(x<0 or x>6 for x in data.weekdays): raise HTTPException(400,"星期值无效")
    try:
        nxt, stop_at = schedule_window(data.repeat,data.start_time,data.end_time,data.start_date,",".join(map(str,data.weekdays))) if data.enabled else (None,None)
    except ValueError as exc:
        raise HTTPException(400,str(exc))
    if data.enabled and not nxt: raise HTTPException(400,"无法计算下次执行时间")
    with db() as c:
        cur=c.execute("UPDATE schedules SET source_id=?,name=?,repeat=?,start_time=?,end_time=?,start_date=?,weekdays=?,duration_minutes=?,enabled=?,next_run=?,stop_at=? WHERE id=?",
          (data.source_id,data.name,data.repeat,data.start_time,data.end_time,data.start_date,",".join(map(str,data.weekdays)),duration,int(data.enabled),nxt,stop_at,qid))
        if not cur.rowcount: raise HTTPException(404,"定时任务不存在")
    return {"ok":True,"id":qid}

@app.post("/api/schedules/{qid}/toggle")
async def toggle_schedule(qid:str):
    with db() as c:
        row=c.execute("SELECT * FROM schedules WHERE id=?",(qid,)).fetchone()
        if not row: raise HTTPException(404,"定时任务不存在")
        enabled=not bool(row["enabled"])
        if not enabled:
            c.execute("UPDATE schedules SET enabled=0,next_run=NULL,stop_at=NULL WHERE id=?",(qid,))
            return {"ok":True,"enabled":False,"next_run":None}
        try:
            if enabled and row["repeat"]=="once" and row["stop_at"] and row["stop_at"] > time.time():
                nxt, stop_at = max(time.time(), row["next_run"] or time.time()), row["stop_at"]
            else:
                nxt, stop_at = schedule_window(row["repeat"],row["start_time"],row["end_time"],row["start_date"],row["weekdays"]) if enabled else (None,None)
        except ValueError as exc:
            raise HTTPException(400,str(exc))
        if enabled and not nxt: raise HTTPException(400,"无法计算下次执行时间，请检查开始日期")
        c.execute("UPDATE schedules SET enabled=?,next_run=?,stop_at=? WHERE id=?",(int(enabled),nxt,stop_at,qid))
    return {"ok":True,"enabled":enabled,"next_run":nxt}

@app.delete("/api/schedules/{qid}")
async def delete_schedule(qid:str):
    with db() as c: c.execute("DELETE FROM schedules WHERE id=?",(qid,))
    return {"ok":True}
_dashboard_file_cache = {"at": 0.0, "count": None}
_dashboard_file_lock = threading.Lock()

@app.get("/api/dashboard")
def dashboard():
    # A bounded cache avoids walking a large recording tree on every refresh.
    with _dashboard_file_lock:
        now = time.monotonic()
        if _dashboard_file_cache["count"] is None or now - _dashboard_file_cache["at"] >= 60:
            with db() as c:
                active_paths = {str(r[0]) for r in c.execute(
                    "SELECT output_path FROM recordings WHERE status IN ('recording','paused','stopping')")}
            try:
                count = sum(1 for path in RECORD_DIR.rglob("*.ts") if path.is_file() and str(path) not in active_paths)
            except OSError:
                count = None
            _dashboard_file_cache.update(at=now, count=count)
        count = _dashboard_file_cache["count"]
    with db() as c:
        running = c.execute("SELECT COUNT(*) FROM recordings WHERE status IN ('recording','paused','stopping')").fetchone()[0]
        next_row = c.execute("""SELECT q.id,q.name,q.next_run,s.name AS source_name FROM schedules q
            LEFT JOIN sources s ON s.id=q.source_id WHERE q.enabled=1 AND q.next_run IS NOT NULL
            ORDER BY q.next_run ASC LIMIT 1""").fetchone()
    try:
        disk = shutil.disk_usage(RECORD_DIR)
        space = {"total": disk.total, "used": disk.used, "free": disk.free}
    except OSError:
        space = None
    return {"running": running, "next": dict(next_row) if next_row else None, "file_count": count, "disk": space}

def invalidate_dashboard_files():
    with _dashboard_file_lock:
        _dashboard_file_cache["count"] = None

@app.get("/api/files")
async def list_files():
    out=[]
    with db() as c:
        running = {r[0] for r in c.execute("SELECT output_path FROM recordings WHERE status IN ('recording','paused','stopping')")}
    for p in RECORD_DIR.rglob("*.ts"):
        try:
            st=p.stat(); out.append({"name":p.name,"path":str(p.relative_to(RECORD_DIR)),"size":st.st_size,"modified":datetime.fromtimestamp(st.st_mtime,TZ).isoformat(timespec="seconds"),"recording":str(p) in running})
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

@app.get("/api/files/mediainfo")
async def file_mediainfo(path: str):
    p = (RECORD_DIR / path).resolve()
    if not p.is_relative_to(RECORD_DIR.resolve()) or p.suffix.lower() != ".ts" or not p.is_file():
        raise HTTPException(404, "录像文件不存在")
    def read_info():
        try:
            result = subprocess.run(["mediainfo", "--Output=JSON", str(p)], capture_output=True, text=True, timeout=45)
            if result.returncode:
                raise RuntimeError(result.stderr or "MediaInfo 读取失败")
            return json.loads(result.stdout)
        except (OSError, subprocess.TimeoutExpired, ValueError, RuntimeError) as exc:
            raise HTTPException(500, str(exc)[:500])
    return await asyncio.to_thread(read_info)

@app.delete("/api/files")
async def delete_file(path:str):
    p=(RECORD_DIR/path).resolve()
    if not p.is_relative_to(RECORD_DIR.resolve()) or p.suffix.lower()!=".ts": raise HTTPException(400,"文件路径无效")
    if not p.exists(): raise HTTPException(404,"文件不存在")
    with db() as c:
        if c.execute("SELECT 1 FROM recordings WHERE output_path=? AND status IN ('recording','paused','stopping')", (str(p),)).fetchone():
            raise HTTPException(409, "请先停止录制")
    # Keep the recording history and its log even when the TS media file is
    # manually removed from the file browser.
    p.unlink()
    invalidate_dashboard_files()
    return {"ok":True}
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
            "SELECT id,source_id,name,repeat,start_time,end_time,start_date,weekdays,duration_minutes,enabled,next_run FROM schedules ORDER BY id")]
        recordings = [tuple(r) for r in c.execute(
            "SELECT id,status,ended_at,error,quality_json,engine FROM recordings ORDER BY started_at DESC LIMIT 500")]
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
                        current = json.loads(encoded)
                        changed = []
                        for key in ("sources", "schedules", "recordings", "recording_files", "settings", "system_logs"):
                            if old.get(key) != current.get(key):
                                category = {"system_logs":"logs", "recording_logs":"recording_logs", "recording_files":"files"}.get(key,key)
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

