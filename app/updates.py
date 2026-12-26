"""Release availability and reminder preferences for the web interface."""
import asyncio
import json
import re
import time
import urllib.request
from fastapi import APIRouter, HTTPException
from .update_assets import select_asset

RELEASE_URL = "https://api.github.com/repos/RealkevinRepos/Live-Recorder/releases/latest"
INTERVALS = {"daily": 86400, "weekly": 604800, "monthly": 2592000, "off": 0}


def version_tuple(value):
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(value).strip())
    return tuple(map(int, match.groups())) if match else None


def fetch_release():
    req = urllib.request.Request(RELEASE_URL, headers={"Accept": "application/vnd.github+json", "User-Agent": "LiveRecorder"})
    with urllib.request.urlopen(req, timeout=15) as response:
        data = json.load(response)
    if data.get("draft") or data.get("prerelease") or not version_tuple(data.get("tag_name")):
        raise ValueError("No stable release available")
    return {**{key: data.get(key) for key in ("tag_name", "html_url", "published_at", "body")},
            "assets": [{"name": item.get("name"), "browser_download_url": item.get("browser_download_url"), "size": item.get("size")}
                       for item in data.get("assets", [])]}


def setup_updates(app, get_setting, set_settings, current_version):
    router = APIRouter(prefix="/api/updates")
    lock = asyncio.Lock()

    def prefs():
        mode = get_setting("update_interval", "daily")
        if mode not in (*INTERVALS, "custom"):
            mode = "daily"
        try:
            hours = max(1, min(8760, int(get_setting("update_custom_hours", "24"))))
        except (ValueError, TypeError):
            hours = 24
        return mode, hours

    def interval():
        mode, hours = prefs()
        return hours * 3600 if mode == "custom" else INTERVALS[mode]

    def state():
        try:
            release = json.loads(get_setting("update_release", "{}"))
        except (ValueError, TypeError):
            release = {}
        latest = version_tuple(release.get("tag_name"))
        current = version_tuple(current_version)
        skipped = get_setting("update_skipped", "")
        try:
            next_reminder = float(get_setting("update_next_reminder", "0"))
        except (ValueError, TypeError):
            next_reminder = 0
        available = bool(latest and current and latest > current and release.get("tag_name") != skipped)
        return {"current": current_version, "release": release, "available": available,
                "notify": available and time.time() >= next_reminder,
                "download": select_asset(release),
                "mode": prefs()[0], "custom_hours": prefs()[1],
                "last_check": get_setting("update_last_check", ""),
                "error": get_setting("update_error", ""), "skipped": skipped}

    async def check():
        async with lock:
            try:
                release = await asyncio.to_thread(fetch_release)
                old = state()["release"].get("tag_name")
                values = {"update_release": json.dumps(release, ensure_ascii=False),
                          "update_last_check": str(time.time()), "update_error": ""}
                if old != release.get("tag_name"):
                    values["update_next_reminder"] = "0"
                set_settings(values)
            except Exception:
                set_settings({"update_error": "GitHub release check failed",
                              "update_last_check": str(time.time())})
            return state()

    async def loop():
        await asyncio.sleep(30)
        while True:
            try:
                seconds = interval()
                try:
                    last = float(get_setting("update_last_check", "0") or 0)
                except ValueError:
                    last = 0
                if seconds and time.time() - last >= seconds:
                    await check()
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            await asyncio.sleep(30)

    @router.get("")
    async def status():
        return state()

    @router.post("/check")
    async def manual_check():
        result = await check()
        if result["available"]:
            set_settings({"update_next_reminder": "0"})
        return state()

    @router.put("/settings")
    async def settings(payload: dict):
        mode = payload.get("mode", "daily")
        try:
            hours = int(payload.get("custom_hours", 24))
        except (ValueError, TypeError):
            raise HTTPException(400, "Invalid interval")
        if mode not in (*INTERVALS, "custom") or not 1 <= hours <= 8760:
            raise HTTPException(400, "Invalid interval")
        set_settings({"update_interval": mode, "update_custom_hours": hours})
        return state()

    @router.post("/dismiss")
    async def dismiss(payload: dict):
        if payload.get("skip"):
            set_settings({"update_skipped": state()["release"].get("tag_name", "")})
        else:
            set_settings({"update_next_reminder": str(time.time() + (interval() or 86400))})
        return state()

    @router.post("/unskip")
    async def unskip():
        set_settings({"update_skipped": "", "update_next_reminder": "0"})
        return state()

    app.include_router(router)
    return loop
