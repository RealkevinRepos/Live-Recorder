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
- Preserve the upstream COPYING and COPYING.LESSER license texts; update third-party notices for beta.2 and clarify the prerelease dependency-inventory status.

---

## [1.0.0-beta.2] - 2026-12-13（简体中文）

### 桌面程序打包
- macOS 改为标准的 `LiveRecorder.app` 应用包，生成并嵌入 ICNS 应用图标，可从 Finder 或 Launchpad 启动。
- Windows x64 可执行程序嵌入项目图标，同时提供安装程序和便携版 ZIP。
- Linux x64 提供独立可执行程序包、PNG 图标及当前用户桌面菜单安装脚本。
- 修复 Linux 打包阶段的 FFmpeg 动态库依赖扫描，使扫描过程能够找到随包提供的 FFmpeg 共享库。

### 构建与发布
- 增加 Windows x64、macOS Apple Silicon ARM64、Linux x64 三个平台的原生构建矩阵。
- 只有三个平台的构建任务全部成功后，才允许生成 GitHub Release。
- 统一 CI 和原生构建使用的 Node.js 版本。
- 增加 HLS 辅助函数单元测试、Python 语法检查及许可证文件检查。
- 改进 macOS FFmpeg 动态库依赖路径处理，并增加 Linux 打包工具检查。

### 文档与许可证
- 同步更新中英文 README、版本号和平台打包说明。
- 明确区分 CI 检查通过、安装包构建成功和实际录制稳定性验证。
- 保留 Live Recorder 原创项目代码的 LGPL-3.0-only 许可证及原有 COPYING、COPYING.LESSER 许可证正文；同步更新第三方声明，不改变第三方依赖各自的许可证。
