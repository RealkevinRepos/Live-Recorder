# Third-party notices

SPDX-License-Identifier: LGPL-3.0-only

Copyright (c) 2026 RealkevinRepos. Live Recorder original project code is licensed under GNU LGPL v3.0 only (`LGPL-3.0-only`); see `LICENSE`, `COPYING.LESSER`, and `COPYING`. This project license does not relicense bundled or runtime third-party software.

## Python runtime dependencies

The backend uses FastAPI, Uvicorn, python-multipart, cryptography and tzdata. Their
licenses remain those of their respective upstream projects. Exact direct versions are listed in `requirements.txt`; transitive dependency license inventory must be generated from a reproducible lock/install manifest before a stable (non-prerelease) release. This beta prerelease does not claim that the complete transitive inventory has been finalized.

## Frontend runtime/build dependencies

The frontend uses Vue 3, Element Plus and the Element Plus icon package. Build-time
dependencies include Vite, `@vitejs/plugin-vue` and `unplugin-vue-components`.
Exact direct versions are listed in `frontend/package.json`. A committed npm lockfile and transitive dependency license inventory are still required before a stable (non-prerelease) release; this beta prerelease does not claim that the complete transitive inventory has been finalized. Retain upstream notices when redistributing generated bundles.

## FFmpeg / FFprobe

Release policy: build FFmpeg from the pinned upstream 7.1.6 source archive with
an LGPL-only configuration. Do not copy an arbitrary system FFmpeg into release
artifacts. The Windows x64 package builds this version from source. Native Windows/macOS/
Linux release artifacts must include the staged FFmpeg source archive, LGPL text,
shared runtime libraries, exact build configuration and SHA-256 record.

The project build gate is documented in `tools/ffmpeg/README.md`; run
`python tools/ffmpeg/verify.py <target>` on every staged native bundle. A passing
mechanical check is not a legal opinion and does not replace review of every
transitive dependency and platform-specific redistribution condition.

FFmpeg upstream legal information: https://ffmpeg.org/legal.html

## Reference projects

`N_m3u8DL-RE` and `RtspRecServer` were consulted during development. No source code
from either project is included in this repository's current 1.0.0-beta.2 beta tree.
Do not treat their licenses as the license for Live Recorder.
