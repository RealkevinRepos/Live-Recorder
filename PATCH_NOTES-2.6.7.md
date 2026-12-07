# Live Recorder 2.6.7 preparation changes

## Applied

- Added Simplified Chinese / Traditional Chinese / English translations for all 201 literal `t(...)` keys found in Vue SFCs, including recording engine labels, schedule date labels, and confirmation / loading messages.
- Added Element Plus ConfigProvider locale switching for Simplified Chinese, Traditional Chinese, and English. Added Day.js locale setup so date-picker calendar text follows the selected language.
- Schedule next-run timestamps now use the selected UI locale.
- Fixed API version reporting to read the project `VERSION` file, with a packaged-app fallback. Bumped the preparation version to 2.6.7 and synchronized the Windows package filenames.
- Confirmed the logo API is server-relative (`/api/logos/...`) and can serve a logo to a remote/LAN browser; no client-local filesystem path is used by this endpoint.
- Changed the original Live Recorder project-code license from MIT to GNU LGPL v3.0-only. Added the full LGPL and referenced GPL texts, and included the license texts in Docker/native/Windows package outputs. FFmpeg remains a separate LGPL v2.1-or-later build; third-party dependencies keep their own licenses.
- Changed the Windows x64 FFmpeg CI environment from deprecated MSYS2 MINGW64 to UCRT64. Pinned the workflow actions where verified, removed automatic multi-platform release packaging, and made Windows x64 a manual test-artifact workflow.

## Local checks passed

- Python `compileall` for backend and Windows launcher.
- JavaScript syntax checks and extracted Vue `<script setup>` syntax checks.
- Translation-key audit: 201 literal keys, no missing keys.
- FastAPI TestClient startup and `/api/health` response reports version 2.6.7.
- FastAPI TestClient logo endpoint returns uploaded server-side logo bytes (LAN-style relative endpoint test).
- Workflow YAML parse and Windows FFmpeg build-script Bash syntax check.

## Not yet verified

- Frontend production build: `npm install` timed out in this environment, so Vite could not be run locally. The CI workflow must pass this step.
- Windows x64 PE build / installer execution: must run on the GitHub Windows runner. The workflow is prepared but has not yet been dispatched because the repository still needs the complete source tree committed.
- Windows ARM64: deferred. The current toolchain and build scripts are x64-only.
- HLS recording reliability against live IPTV sources: no engine algorithm change is included in this UI/license pass; the previous sequence-gap / 404 behavior still requires a dedicated controlled stream test and log review.
- Full third-party transitive license inventory: pending a reproducible npm lockfile and a generated Python/npm dependency SBOM before any formal release.
