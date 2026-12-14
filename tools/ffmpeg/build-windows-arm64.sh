#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="$(cat "$ROOT/tools/ffmpeg/VERSION")"
TARGET=windows-arm64
RUNNER_TEMP_POSIX="$(cygpath -u "${RUNNER_TEMP:-/tmp}")"
WORK="${RUNNER_TEMP_POSIX}/lr-ffmpeg-${TARGET}"
PREFIX="$WORK/prefix"
STAGE="$ROOT/third_party/ffmpeg/$TARGET"
mkdir -p "$WORK" "$STAGE/bin" "$STAGE/lib" "$STAGE/source" "$STAGE/licenses"
curl -fL "https://ffmpeg.org/releases/ffmpeg-${VERSION}.tar.xz" -o "$WORK/ffmpeg-${VERSION}.tar.xz"
rm -rf "$WORK/source" && mkdir "$WORK/source"
tar -xJf "$WORK/ffmpeg-${VERSION}.tar.xz" -C "$WORK/source" --strip-components=1
cd "$WORK/source"

# FFmpeg's default windres selection can emit a non-ARM64 COFF resource object
# on native Windows ARM64 runners. Pin LLVM's resource compiler and target
# triple explicitly so resource objects match the AArch64 linker.
WINDRES_BIN="$(command -v llvm-windres || true)"
LLVM_READOBJ_BIN="$(command -v llvm-readobj || true)"
if [[ -z "$WINDRES_BIN" || -z "$LLVM_READOBJ_BIN" ]]; then
  echo "ERROR: CLANGARM64 llvm-windres and llvm-readobj are required." >&2
  exit 1
fi
WINDRES_TARGET="aarch64-w64-mingw32"
"$WINDRES_BIN" --version

# Fail early if the resource compiler does not produce ARM64 COFF objects.
cat > "$WORK/windres-smoke.rc" <<'EOF'
1 VERSIONINFO
FILEVERSION 1,0,0,0
PRODUCTVERSION 1,0,0,0
FILEOS 0x40004L
FILETYPE 0x1L
BEGIN
END
EOF
"$WINDRES_BIN" --target="$WINDRES_TARGET" -i "$WORK/windres-smoke.rc" -o "$WORK/windres-smoke.o"
"$LLVM_READOBJ_BIN" --file-headers "$WORK/windres-smoke.o" | grep -q "COFF-ARM64" || {
  echo "ERROR: llvm-windres did not produce an ARM64 COFF resource object." >&2
  exit 1
}
./configure \
  --prefix="$PREFIX" \
  --target-os=mingw32 --arch=aarch64 \
  --pkg-config=pkg-config \
  --windres="$WINDRES_BIN --target=$WINDRES_TARGET" \
  --disable-gpl --disable-nonfree --disable-autodetect \
  --disable-debug --disable-doc --disable-asm --enable-shared --disable-static \
  --enable-w32threads --enable-schannel \
  --enable-ffmpeg --enable-ffprobe
make -j"${BUILD_JOBS:-2}"
make install
cp "$PREFIX/bin/ffmpeg.exe" "$STAGE/bin/"
cp "$PREFIX/bin/ffprobe.exe" "$STAGE/bin/"
find "$PREFIX/bin" -maxdepth 1 -type f -iname '*.dll' -exec cp {} "$STAGE/bin/" \;
for runtime_dll in libc++.dll libunwind.dll libwinpthread-1.dll libclang_rt.builtins-aarch64.dll; do
  if [[ -f "/clangarm64/bin/$runtime_dll" ]]; then cp "/clangarm64/bin/$runtime_dll" "$STAGE/bin/"; fi
done
cp "$WORK/ffmpeg-${VERSION}.tar.xz" "$STAGE/source/"
cp COPYING.LGPLv2.1 "$STAGE/licenses/"
{
  echo "FFmpeg $VERSION"
  echo "Target: $TARGET"
  echo "License policy: lgpl-only"
  echo "Configure policy: --disable-gpl --disable-nonfree --disable-autodetect"
  echo "Source: https://ffmpeg.org/releases/ffmpeg-${VERSION}.tar.xz"
  echo "Source SHA256: $(sha256sum "$WORK/ffmpeg-${VERSION}.tar.xz" | awk '{print $1}')"
} > "$STAGE/FFmpeg-build-info.txt"
python "$ROOT/tools/ffmpeg/verify.py" "$TARGET"
