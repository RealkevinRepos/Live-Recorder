#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(cat "$ROOT/tools/ffmpeg/VERSION")"
TARGET="${1:?Usage: build-unix.sh <linux-x64|linux-arm64|macos-x64|macos-arm64>}"
WORK="${RUNNER_TEMP:-/tmp}/lr-ffmpeg-${TARGET}"
PREFIX="$WORK/prefix"
STAGE="$ROOT/third_party/ffmpeg/$TARGET"
mkdir -p "$WORK" "$STAGE/bin" "$STAGE/lib" "$STAGE/source" "$STAGE/licenses"
curl -fL "https://ffmpeg.org/releases/ffmpeg-${VERSION}.tar.xz" -o "$WORK/ffmpeg-${VERSION}.tar.xz"
rm -rf "$WORK/source"
mkdir "$WORK/source"
tar -xJf "$WORK/ffmpeg-${VERSION}.tar.xz" -C "$WORK/source" --strip-components=1
cd "$WORK/source"
TLS_ARGS=()
if [[ "$TARGET" == macos-* ]]; then
  TLS_ARGS+=(--enable-securetransport)
  RPATH='-Wl,-rpath,@loader_path/../lib'
else
  TLS_ARGS+=(--enable-securetransport)
  RPATH='-Wl,-rpath,$ORIGIN/../lib'
fi
./configure \
  --prefix="$PREFIX" \
  --disable-gpl --disable-nonfree --disable-autodetect \
  --disable-debug --disable-doc --enable-shared --disable-static \
  --enable-ffmpeg --enable-ffprobe "${TLS_ARGS[@]}" --extra-ldflags="$RPATH"
make -j"${BUILD_JOBS:-2}"
make install
install -m 755 "$PREFIX/bin/ffmpeg" "$STAGE/bin/ffmpeg"
install -m 755 "$PREFIX/bin/ffprobe" "$STAGE/bin/ffprobe"
cp -a "$PREFIX/lib/." "$STAGE/lib/"
cp "$WORK/ffmpeg-${VERSION}.tar.xz" "$STAGE/source/"
cp COPYING.LGPLv2.1 "$STAGE/licenses/"
{
  echo "FFmpeg $VERSION"
  echo "Target: $TARGET"
  echo "License policy: lgpl-only"
  echo "Configure policy: --disable-gpl --disable-nonfree --disable-autodetect"
  echo "Source: https://ffmpeg.org/releases/ffmpeg-${VERSION}.tar.xz"
  if command -v sha256sum >/dev/null 2>&1; then
    echo "Source SHA256: $(sha256sum "$WORK/ffmpeg-${VERSION}.tar.xz" | awk '{print $1}')"
  else
    echo "Source SHA256: $(shasum -a 256 "$WORK/ffmpeg-${VERSION}.tar.xz" | awk '{print $1}')"
  fi
} > "$STAGE/FFmpeg-build-info.txt"
PYTHON_BIN="${PYTHON:-python}"
command -v "$PYTHON_BIN" >/dev/null 2>&1 || { echo "Python interpreter not found: $PYTHON_BIN" >&2; exit 127; }
if [[ "$TARGET" == linux-* ]]; then
  command -v patchelf >/dev/null 2>&1 || { echo "patchelf is required for Linux runtime bundling" >&2; exit 127; }
  command -v ldd >/dev/null 2>&1 || { echo "ldd is required for Linux runtime bundling" >&2; exit 127; }
fi
# Resolve and stage non-OS shared libraries before invoking FFmpeg. On a clean
# runner the first --version call otherwise exits 127 while GnuTLS dependencies
# are not yet available in the staged runtime directory.
"$PYTHON_BIN" "$ROOT/tools/ffmpeg/bundle-runtime-deps.py" "$TARGET"
"$STAGE/bin/ffmpeg" -version >> "$STAGE/FFmpeg-build-info.txt" 2>&1
"$STAGE/bin/ffmpeg" -buildconf >> "$STAGE/FFmpeg-build-info.txt" 2>&1
"$PYTHON_BIN" "$ROOT/tools/ffmpeg/verify.py" "$TARGET"
