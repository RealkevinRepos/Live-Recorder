# FFmpeg build and redistribution policy

Live Recorder bundles FFmpeg/FFprobe as a separate command-line tool. The project
must not silently copy a developer's system FFmpeg into a release package.

## Pinned source

- Upstream: https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz
- Version: 7.1.6 (pinned; update only after recording and testing a new version)
- Intended license: LGPL v2.1-or-later build
- Required configure policy: `--disable-gpl --disable-nonfree`; no GPL/nonfree
  external libraries; shared FFmpeg libraries where the platform supports them.

FFmpeg's own legal page says to build without `--enable-gpl` and
`--enable-nonfree`, distribute the exact corresponding source, and document the
configure line. This policy is a project build gate, not a legal certification.

## Required release layout

Stage each native build before packaging:

- `third_party/ffmpeg/<target>/bin/ffmpeg[.exe]`
- `third_party/ffmpeg/<target>/bin/ffprobe[.exe]`
- `third_party/ffmpeg/<target>/lib/` (shared libraries required at runtime)
- `third_party/ffmpeg/<target>/source/ffmpeg-7.1.6.tar.xz`
- `third_party/ffmpeg/<target>/licenses/COPYING.LGPLv2.1`
- `third_party/ffmpeg/<target>/FFmpeg-build-info.txt`

`FFmpeg-build-info.txt` must contain the exact configure command, compiler/toolchain
versions, source archive SHA-256, `ffmpeg -version`, and `ffmpeg -buildconf` output.

Do not copy FFmpeg from PATH or reuse arbitrary `FFMPEG` / `FFPROBE` environment
variables into a distributable build. Runtime overrides may still be used by an
operator, but they are not eligible for inclusion in release artifacts.

## Build validation

Run `python tools/ffmpeg/verify.py <target>` after staging. It checks that both
executables exist, report the pinned version, report LGPL in `-L`, do not report
`--enable-gpl` or `--enable-nonfree`, and that the source archive and license file
are present. This is a mechanical gate only; third-party dependency licenses and
platform-specific redistribution terms still require review.

## Native builder entry points

- Linux/macOS: `tools/ffmpeg/build-unix.sh <target>` (GnuTLS provides HTTPS support and must be bundled or available at runtime).
- Windows x64: `tools/ffmpeg/build-windows.sh` for the local UCRT64 one-click build, or `tools/ffmpeg/build-windows-x64.sh` for the CI build.
- Windows ARM64: `tools/ffmpeg/build-windows-arm64.sh` from an MSYS2 CLANGARM64 environment.

The Unix builder collects non-OS runtime libraries and rewrites loader paths so the staged FFmpeg bundle does not depend on a developer Homebrew/apt installation. Supported Unix targets are macOS arm64, macOS x86_64, Linux x86_64, and Linux aarch64; run the matching target name on native hardware of that architecture. Windows x64 uses the MSYS2 UCRT64 toolchain, while Windows ARM64 uses CLANGARM64. The Windows ARM64 package must be built on a native ARM64 Windows runner or machine. Each target must be built and tested independently before its package is considered usable.
