# Changelog

All notable changes to Live Recorder are documented here.

## [1.0.0-beta.2] - 2026-12-13

### Desktop packaging refinements
- Package macOS as a standard Finder-launchable LiveRecorder.app bundle with a generated ICNS icon.
- Add the project icon to the Windows executable and provide a portable Windows ZIP alongside the installer.
- Include a Linux executable bundle, PNG application icon, and per-user desktop-menu installation script.
- Fix Linux runtime dependency discovery by exposing the staged FFmpeg library directory to ldd during recursive dependency scanning.

### Build and release
- Add native GitHub Actions build jobs for Windows x64, macOS Apple Silicon arm64, and Linux x64.
- Publish a GitHub Release only after all three platform builds complete successfully.
- Align CI and native packaging on Node.js 24.
- Add HLS helper unit tests and automated checks for Python syntax and required license files.
- Improve macOS FFmpeg dependency relocation by distinguishing a dylib's own install ID from linked dependencies.
- Add explicit Linux runtime packaging tool checks and diagnostics.

### Documentation
- Update the English and Simplified Chinese READMEs with the beta.2 version and platform build/release information.
- Clarify that CI success, package creation, and real-world recording stability are separate validation stages.

### License
- Keep the original project license as LGPL-3.0-only.
- Keep the existing COPYING, COPYING.LESSER, and third-party notices unchanged.
