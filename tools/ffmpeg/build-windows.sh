#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(cat "$ROOT/tools/ffmpeg/VERSION")"
TARGET=windows-x64
RUNNER_TEMP_POSIX="$(cygpath -u "${RUNNER_TEMP:-/tmp}")"
WORK="${RUNNER_TEMP_POSIX}/lr-ffmpeg-${TARGET}"
PREFIX="$WORK/prefix"
STAGE="$ROOT/third_party/ffmpeg/$TARGET"
mkdir -p "$WORK" "$STAGE/bin" "$STAGE/lib" "$STAGE/source" "$STAGE/licenses"
curl -fL "https://ffmpeg.org/releases/ffmpeg-${VERSION}.tar.xz" -o "$WORK/ffmpeg-${VERSION}.tar.xz"
rm -rf "$WORK/source" && mkdir "$WORK/source"
tar -xJf "$WORK/ffmpeg-${VERSION}.tar.xz" -C "$WORK/source" --strip-components=1
cd "$WORK/source"
./configure \
  --prefix="$PREFIX" \
  --target-os=mingw32 --arch=x86_64 \
  --pkg-config=pkg-config \
  --disable-gpl --disable-nonfree --disable-autodetect \
  --disable-debug --disable-doc --enable-shared --disable-static \
  --enable-w32threads --enable-schannel \
  --enable-ffmpeg --enable-ffprobe
make -j"${BUILD_JOBS:-2}"
make install
cp "$PREFIX/bin/ffmpeg.exe" "$STAGE/bin/"
cp "$PREFIX/bin/ffprobe.exe" "$STAGE/bin/"
find "$PREFIX/bin" -maxdepth 1 -type f -iname '*.dll' -exec cp {} "$STAGE/bin/" \;
for runtime_dll in libgcc_s_seh-1.dll libwinpthread-1.dll libstdc++-6.dll; do
  if [[ -f "/ucrt64/bin/$runtime_dll" ]]; then cp "/ucrt64/bin/$runtime_dll" "$STAGE/bin/"; fi
done
cp "$WORK/ffmpeg-${VERSION}.tar.xz" "$STAGE/source/"
cp COPYING.LGPLv2.1 "$STAGE/licenses/"
{
  echo "FFmpeg $VERSION"
  echo "Target: $TARGET"
  echo "Source: https://ffmpeg.org/releases/ffmpeg-${VERSION}.tar.xz"
  echo "Source SHA256: $(sha256sum "$WORK/ffmpeg-${VERSION}.tar.xz" | awk '{print $1}')"
  echo "Configure: LGPL-only; --disable-gpl --disable-nonfree --enable-shared --disable-static --enable-schannel"
  "$STAGE/bin/ffmpeg.exe" -version
  "$STAGE/bin/ffmpeg.exe" -buildconf
} > "$STAGE/FFmpeg-build-info.txt" 2>&1
