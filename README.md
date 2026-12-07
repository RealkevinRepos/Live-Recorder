# Live Recorder

Live Recorder is a local web-based live-stream recording manager. It records original transport-stream data without video decoding or transcoding.

## Project status

- Current preparation version: **2.6.7**, based on the 2.6.6 source archive with translation, version-reporting, and licensing corrections.
- Docker deployment targets Synology DS224+ (`linux/amd64`).
- Windows x64 build scripts are included.
- Linux and macOS packaging workflows are planned as portable local-web-service bundles; they are not native desktop GUI applications.
- macOS builds are unsigned and not notarized in the first iteration.
- The GitHub repository is public; release artifacts remain unpublished until dependency-license and platform-build validation is complete.

## Features and defaults

- Maximum concurrent recording tasks: `0` (unlimited).
- Per-channel HLS segment workers: `3`.
- Global HLS download/decrypt/write reservation: `512 MB` (not a total process/container RSS cap).
- Global pending segment queue: `18` shared slots.
- Frontend log cache: `100` rows; complete logs remain on disk.
- Original TS recording; no video decode/transcode.

## Docker / Synology

See `docker-compose.yml` and `.env.example`. Default web port is `8088`. Persist `/data` and `/recordings`; do not remove the data volume during upgrades.

## Windows

See `windows/README-Windows.txt`. The package is a reproducible build kit, not a prebuilt installer. Release builds require a separately staged, project-built LGPL FFmpeg/FFprobe bundle under `third_party/ffmpeg/windows-x64`; arbitrary system binaries are not copied into distributable packages.

## Linux and macOS

Portable bundles require Python 3.11, Node.js 20 at build time, plus a separately staged, project-built LGPL FFmpeg/FFprobe bundle for the target platform. The application runs a local web server and opens the browser. macOS artifacts are unsigned and will trigger Gatekeeper warnings.

## Build validation

GitHub Actions runs source validation on pushes and pull requests. Windows x64 packaging is a manual test workflow; it builds a pinned LGPL FFmpeg bundle and uploads a short-lived test artifact. Native ARM64, macOS, and Linux packaging remain out of scope for this validation round. A successful CI build does not replace real-device testing on Synology or real recording tests against each stream source.

## License

Original Live Recorder project code is licensed under GNU LGPL v3.0 only (`LGPL-3.0-only`); see `LICENSE` / `COPYING.LESSER` and the referenced GNU GPL v3 text in `COPYING`. Third-party dependencies and bundled FFmpeg remain under their respective licenses; see `THIRD_PARTY_NOTICES.md`.
