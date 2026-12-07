from pathlib import Path
import os, shutil, subprocess, sys, tarfile, zipfile
ROOT=Path(__file__).resolve().parents[1]
DIST=ROOT/'dist'; DIST.mkdir(exist_ok=True)
exe_suffix='.exe' if os.name=='nt' else ''
platform=sys.platform
arch=os.uname().machine if hasattr(os,'uname') else 'x86_64'
target=('macos-' if platform=='darwin' else 'linux-') + ('arm64' if arch in ('arm64','aarch64') else 'x64')
ffroot=ROOT/'third_party'/'ffmpeg'/target
suffix='.exe' if os.name=='nt' else ''
ffmpeg=str(ffroot/'bin'/f'ffmpeg{suffix}'); ffprobe=str(ffroot/'bin'/f'ffprobe{suffix}')
if not Path(ffmpeg).is_file() or not Path(ffprobe).is_file(): raise SystemExit(f'Missing staged project-built LGPL FFmpeg for {target}; do not use PATH binaries in release builds')
subprocess.run([sys.executable,str(ROOT/'tools'/'ffmpeg'/'verify.py'),target],check=True)
for p in (ROOT/'build',ROOT/'dist'/'LiveRecorder'): shutil.rmtree(p,ignore_errors=True)
args=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--name','LiveRecorder','--paths',str(ROOT),'--add-data',f'{ROOT / "app"}{os.pathsep}app','--add-data',f'{ROOT / "frontend" / "dist"}{os.pathsep}frontend/dist','--add-data',f'{ffroot}{os.pathsep}vendor/ffmpeg','--collect-all','uvicorn','--collect-all','fastapi','--collect-all','starlette','--collect-all','pydantic','--collect-all','pydantic_core','--collect-all','cryptography','--hidden-import','python_multipart','--hidden-import','multipart','--hidden-import','uvicorn.logging','--hidden-import','uvicorn.loops.auto','--hidden-import','uvicorn.protocols.http.auto','--hidden-import','uvicorn.lifespan.on',str(ROOT/'windows'/'launcher.py')]
subprocess.run(args,cwd=ROOT,check=True)
bundle=ROOT/'dist'/'LiveRecorder'
for name in ('VERSION','LICENSE','COPYING.LESSER','COPYING','THIRD_PARTY_NOTICES.md'):
    shutil.copy2(ROOT/name,bundle/name)

name=f'LiveRecorder-{platform}-{arch}'
if platform=='darwin':
    out=DIST/f'{name}.zip'
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for f in bundle.rglob('*'):
            if f.is_file(): z.write(f,f.relative_to(DIST))
else:
    out=DIST/f'{name}.tar.gz'
    with tarfile.open(out,'w:gz') as t: t.add(bundle,arcname='LiveRecorder')
print(out)
