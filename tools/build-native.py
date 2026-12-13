from pathlib import Path
import os, shutil, subprocess, sys, tarfile
ROOT=Path(__file__).resolve().parents[1]
DIST=ROOT/'dist'; DIST.mkdir(exist_ok=True)
platform=sys.platform
arch=os.uname().machine if hasattr(os,'uname') else 'x86_64'
target=('macos-' if platform=='darwin' else 'linux-') + ('arm64' if arch in ('arm64','aarch64') else 'x64')
ffroot=ROOT/'third_party'/'ffmpeg'/target
ffmpeg=ffroot/'bin'/'ffmpeg'; ffprobe=ffroot/'bin'/'ffprobe'
if not ffmpeg.is_file() or not ffprobe.is_file(): raise SystemExit(f'Missing staged project-built LGPL FFmpeg for {target}')
subprocess.run([sys.executable,str(ROOT/'tools'/'ffmpeg'/'verify.py'),target],check=True)
for p in (ROOT/'build',DIST/'LiveRecorder',DIST/'LiveRecorder.app'): shutil.rmtree(p,ignore_errors=True)
from PIL import Image
icon=Image.open(ROOT/'windows'/'assets'/'LiveRecorder.ico').convert('RGBA')
icon.thumbnail((512,512),Image.Resampling.LANCZOS)
icon_work=ROOT/'build'/'icons'; icon_work.mkdir(parents=True,exist_ok=True)
png=icon_work/'LiveRecorder.png'; icon.save(png)
args=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--name','LiveRecorder',
'--paths',str(ROOT),'--add-data',f'{ROOT/"app"}{os.pathsep}app',
'--add-data',f'{ROOT/"frontend"/"dist"}{os.pathsep}frontend/dist',
'--add-data',f'{ffroot}{os.pathsep}vendor/ffmpeg',
'--collect-all','uvicorn','--collect-all','fastapi','--collect-all','starlette',
'--collect-all','pydantic','--collect-all','pydantic_core','--collect-all','cryptography',
'--hidden-import','python_multipart','--hidden-import','multipart','--hidden-import','uvicorn.logging',
'--hidden-import','uvicorn.loops.auto','--hidden-import','uvicorn.protocols.http.auto','--hidden-import','uvicorn.lifespan.on']
if platform=='darwin':
    iconset=icon_work/'LiveRecorder.iconset'; iconset.mkdir(exist_ok=True)
    sizes=[('icon_16x16.png',16),('icon_16x16@2x.png',32),('icon_32x32.png',32),('icon_32x32@2x.png',64),
    ('icon_128x128.png',128),('icon_128x128@2x.png',256),('icon_256x256.png',256),('icon_256x256@2x.png',512),
    ('icon_512x512.png',512),('icon_512x512@2x.png',1024)]
    for filename,size in sizes: icon.resize((size,size),Image.Resampling.LANCZOS).save(iconset/filename)
    icns=icon_work/'LiveRecorder.icns'
    subprocess.run(['iconutil','-c','icns',str(iconset),'-o',str(icns)],check=True)
    args += ['--windowed','--icon',str(icns),'--osx-bundle-identifier','com.realkevinrepos.liverecorder']
subprocess.run(args+[str(ROOT/'windows'/'launcher.py')],cwd=ROOT,check=True)
licenses=('VERSION','LICENSE','COPYING.LESSER','COPYING','THIRD_PARTY_NOTICES.md')
name=f'LiveRecorder-{platform}-{arch}'
if platform=='darwin':
    app=DIST/'LiveRecorder.app'; executable=app/'Contents'/'MacOS'/'LiveRecorder'; resources=app/'Contents'/'Resources'
    if not app.is_dir() or not executable.is_file(): raise SystemExit('Missing standard LiveRecorder.app bundle')
    for filename in licenses: shutil.copy2(ROOT/filename,resources/filename)
    out=DIST/f'{name}.zip'
    subprocess.run(['ditto','-c','-k','--keepParent',str(app),str(out)],check=True)
else:
    bundle=DIST/'LiveRecorder'; executable=bundle/'LiveRecorder'
    if not executable.is_file(): raise SystemExit('Missing Linux LiveRecorder executable')
    executable.chmod(executable.stat().st_mode|0o111)
    for filename in licenses: shutil.copy2(ROOT/filename,bundle/filename)
    shutil.copy2(png,bundle/'LiveRecorder.png')
    installer=bundle/'install-desktop-entry.sh'
    installer.write_text("""#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
DATA_HOME="$HOME/.local/share"
ICON_DIR="$DATA_HOME/icons/hicolor/512x512/apps"
mkdir -p "$ICON_DIR" "$DATA_HOME/applications"
install -m 644 "$APP_DIR/LiveRecorder.png" "$ICON_DIR/LiveRecorder.png"
cat > "$DATA_HOME/applications/LiveRecorder.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Live Recorder
Comment=Live stream recording and management
Exec="$APP_DIR/LiveRecorder"
TryExec="$APP_DIR/LiveRecorder"
Icon=LiveRecorder
Terminal=false
Categories=AudioVideo;Recorder;
StartupNotify=true
EOF
chmod 644 "$DATA_HOME/applications/LiveRecorder.desktop"
""",encoding='utf-8')
    installer.chmod(0o755)
    out=DIST/f'{name}.tar.gz'
    with tarfile.open(out,'w:gz') as archive: archive.add(bundle,arcname='LiveRecorder')
print(out)
