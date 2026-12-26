"""Select the native release asset for this installation."""
import platform
import sys


def asset_name(tag, system=None, machine=None):
    system = sys.platform if system is None else system
    machine = platform.machine() if machine is None else machine
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(machine.lower())
    version = str(tag or "").removeprefix("v")
    if not arch or not version:
        return None
    if system == "win32":
        return f"LiveRecorder-Setup-{version}-{arch}.exe"
    if system == "darwin":
        return "LiveRecorder-darwin-" + ("x86_64" if arch == "x64" else "arm64") + ".zip"
    if system.startswith("linux"):
        return "LiveRecorder-linux-" + ("x86_64" if arch == "x64" else "aarch64") + ".tar.gz"
    return None


def select_asset(release, system=None, machine=None):
    name = asset_name(release.get("tag_name"), system, machine)
    return next(({"name": item["name"], "url": item["browser_download_url"], "size": item.get("size")}
                 for item in release.get("assets", [])
                 if item.get("name") == name and item.get("browser_download_url")), None)
