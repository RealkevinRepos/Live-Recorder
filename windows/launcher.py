import json
import os
import shutil
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


def resource_root():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)).resolve()
    executable_dir = Path(sys.executable).resolve().parent
    # PyInstaller macOS .app bundles can place collected data in Contents/Resources
    # while the bootloader's extraction/runtime directory is Contents/Frameworks.
    candidates = (
        base,
        base.parent / "Resources",
        executable_dir,
        executable_dir.parent / "Resources",
    )
    for candidate in candidates:
        if (candidate / "vendor" / "ffmpeg" / "bin").is_dir():
            return candidate
    return base


BASE = resource_root()
APP_HOME = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "LiveRecorder"
DATA_HOME = APP_HOME / "data"
CONFIG_FILE = APP_HOME / "config.json"
APP_HOME.mkdir(parents=True, exist_ok=True)
DATA_HOME.mkdir(parents=True, exist_ok=True)


def valid_executable(value):
    if not value:
        return None
    candidate = Path(os.path.expandvars(os.path.expanduser(str(value).strip().strip('"'))))
    if candidate.is_file():
        return str(candidate.resolve())
    found = shutil.which(str(value))
    return str(Path(found).resolve()) if found else None


def load_config():
    try:
        data = json.loads(CONFIG_FILE.read_text("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_config(updates):
    data = load_config()
    data.update(updates)
    tmp = CONFIG_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(CONFIG_FILE)


def choose_record_dir():
    env_value = os.environ.get("LIVERECORDER_RECORD_DIR") or os.environ.get("RECORD_DIR")
    if env_value:
        chosen = Path(os.path.expandvars(os.path.expanduser(env_value))).resolve()
        chosen.mkdir(parents=True, exist_ok=True)
        return chosen
    saved = load_config().get("record_dir")
    if saved:
        chosen = Path(saved).expanduser().resolve()
        chosen.mkdir(parents=True, exist_ok=True)
        return chosen
    default = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Videos" / "LiveRecorder"
    default.mkdir(parents=True, exist_ok=True)
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        selected = filedialog.askdirectory(
            title="选择 Live Recorder 录像保存目录",
            initialdir=str(default),
            mustexist=False,
        )
        root.destroy()
        if selected:
            default = Path(selected).expanduser().resolve()
            default.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    save_config({"record_dir": str(default)})
    return default


record_dir = choose_record_dir()
os.environ["DATA_DIR"] = str(DATA_HOME)
os.environ["RECORD_DIR"] = str(record_dir)
os.environ["LIVERECORDER_CONFIG_FILE"] = str(CONFIG_FILE)
os.environ["LIVERECORDER_MANAGED_PORT"] = "1"
os.environ.setdefault("TZ", "Asia/Shanghai")
os.environ.setdefault("MAX_CONCURRENT", "0")

# Prefer valid pre-existing environment variables, then PATH, then the bundled tools.
binary_suffix = ".exe" if os.name == "nt" else ""
for env_name, bundled_name in (("FFMPEG", "ffmpeg" + binary_suffix), ("FFPROBE", "ffprobe" + binary_suffix)):
    current = valid_executable(os.environ.get(env_name))
    system = valid_executable(shutil.which(env_name.lower()))
    bundled = BASE / "vendor" / "ffmpeg" / "bin" / bundled_name
    selected = current or system or (str(bundled.resolve()) if bundled.is_file() else None)
    if selected:
        os.environ[env_name] = selected

# FFmpeg shared DLLs are shipped beside the bundled executables.
if os.name == "nt":
    vendor_dir = BASE / "vendor" / "ffmpeg" / "bin"
    if vendor_dir.is_dir():
        os.environ["PATH"] = str(vendor_dir) + os.pathsep + os.environ.get("PATH", "")
        try:
            os.add_dll_directory(str(vendor_dir))
        except (AttributeError, OSError):
            pass

try:
    PORT = int(os.environ.get("LIVERECORDER_PORT") or load_config().get("listen_port", 8088))
except (TypeError, ValueError):
    PORT = 8088
PORT = PORT if 1024 <= PORT <= 65535 else 8088
os.environ["LIVERECORDER_PORT"] = str(PORT)


def open_browser():
    time.sleep(1.8)
    webbrowser.open(f"http://127.0.0.1:{PORT}")


def main():
    import multiprocessing
    multiprocessing.freeze_support()
    try:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", PORT))
    except OSError:
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
            messagebox.showerror("Live Recorder", f"本机端口 {PORT} 已被占用。请关闭旧实例，或设置 LIVERECORDER_PORT 后重试。")
            root.destroy()
        except Exception:
            pass
        return 2

    threading.Thread(target=open_browser, daemon=True).start()
    import uvicorn
    from app.main import app
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="info", access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
