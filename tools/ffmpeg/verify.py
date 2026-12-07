#!/usr/bin/env python3
"""Mechanical release gate for a staged, separately built FFmpeg bundle."""
from pathlib import Path
import hashlib
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
VERSION = (Path(__file__).with_name("VERSION")).read_text(encoding="utf-8").strip()


def run(path: Path, *args: str) -> str:
    p = subprocess.run([str(path), *args], capture_output=True, text=True, timeout=30)
    if p.returncode not in (0, 1):
        raise RuntimeError(f"{path.name} {' '.join(args)} failed: {p.stderr.strip()}")
    return (p.stdout or "") + (p.stderr or "")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python tools/ffmpeg/verify.py <target>", file=sys.stderr)
        return 2
    target = sys.argv[1]
    root = ROOT / "third_party" / "ffmpeg" / target
    suffix = ".exe" if target.startswith("windows-") else ""
    ffmpeg, ffprobe = root / "bin" / f"ffmpeg{suffix}", root / "bin" / f"ffprobe{suffix}"
    source = root / "source" / f"ffmpeg-{VERSION}.tar.xz"
    license_file = root / "licenses" / "COPYING.LGPLv2.1"
    info = root / "FFmpeg-build-info.txt"
    missing = [str(p.relative_to(ROOT)) for p in (ffmpeg, ffprobe, source, license_file, info) if not p.is_file()]
    if missing:
        raise SystemExit("Missing required staged FFmpeg files:\n- " + "\n- ".join(missing))
    version_text = run(ffmpeg, "-version")
    if f"ffmpeg version {VERSION}" not in version_text:
        raise SystemExit(f"Unexpected FFmpeg version; expected {VERSION}")
    probe_version = run(ffprobe, "-version")
    if f"ffprobe version {VERSION}" not in probe_version:
        raise SystemExit(f"Unexpected FFprobe version; expected {VERSION}")
    # FFmpeg's -L output is not a reliable machine-readable license identifier
    # across platforms/build configurations. Validate the actual configure
    # policy instead: explicitly disable GPL/nonfree and reject enabled flags.
    buildconf = run(ffmpeg, "-buildconf").lower()
    if "--enable-gpl" in buildconf or "--enable-nonfree" in buildconf:
        raise SystemExit("GPL/nonfree configure option detected")
    if "--disable-gpl" not in buildconf or "--disable-nonfree" not in buildconf:
        raise SystemExit("Explicit --disable-gpl and --disable-nonfree flags are required")
    build_info = info.read_text(encoding="utf-8", errors="replace").lower()
    if "lgpl-only" not in build_info or "--disable-gpl" not in build_info or "--disable-nonfree" not in build_info:
        raise SystemExit("FFmpeg build metadata does not record the required LGPL-only configure policy")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    print(f"PASS target={target} version={VERSION} source_sha256={digest}")
    print("NOTE: this check does not audit transitive library licenses or replace legal review.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
