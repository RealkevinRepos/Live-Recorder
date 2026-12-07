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
  TLS_ARGS+=(--enable-gnutls)
  RPATH='-Wl,-rpath,@loader_path/../lib'
else
  TLS_ARGS+=(--enable-gnutls)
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
  echo "Source: https://ffmpeg.org/releases/ffmpeg-${VERSION}.tar.xz"
  echo "Source SHA256: $(sha256sum "$WORK/ffmpeg-${VERSION}.tar.xz" 2>/dev/null | awk '{print $1}' || shasum -a 256 "$WORK/ffmpeg-${VERSION}.tar.xz" | awk '{print $1}')"
  echo "Configure: $(grep '^  --prefix' "$WORK/source/config.log" | head -1 || true)"
  "$STAGE/bin/ffmpeg" -version
  "$STAGE/bin/ffmpeg" -buildconf
} > "$STAGE/FFmpeg-build-info.txt" 2>&1
python3 "$ROOT/tools/ffmpeg/bundle-runtime-deps.py" "$TARGET"
python3 "$ROOT/tools/ffmpeg/verify.py" "$TARGET"
