#!/usr/bin/env python3
"""Bundle non-OS shared-library dependencies for standalone FFmpeg builds."""
from __future__ import annotations
import os, re, shutil, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
if len(sys.argv) != 2:
    raise SystemExit('Usage: bundle-runtime-deps.py <linux-x64|linux-arm64|macos-x64|macos-arm64>')
target = sys.argv[1]
stage = root / 'third_party' / 'ffmpeg' / target
bin_dir, lib_dir = stage / 'bin', stage / 'lib'
platform = 'macos' if target.startswith('macos-') else 'linux'


def run(args: list[str]) -> str:
    env = None
    if platform == 'linux':
        # Make staged libav*.so visible while ldd discovers transitive dependencies.
        env = os.environ.copy()
        existing = env.get('LD_LIBRARY_PATH', '')
        env['LD_LIBRARY_PATH'] = str(lib_dir) + (os.pathsep + existing if existing else '')
    p = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    if p.returncode:
        raise RuntimeError(f"command failed ({p.returncode}): {' '.join(args)}\n{p.stdout}")
    return p.stdout


def staged_files():
    return [p for p in [*bin_dir.iterdir(), *lib_dir.iterdir()] if p.is_file() and not p.is_symlink()]

if platform == 'linux':
    if not shutil.which('patchelf'):
        raise SystemExit('patchelf is required to make the Linux FFmpeg bundle relocatable')
    system_re = re.compile(r'^(libc\.so|libm\.so|libpthread\.so|libdl\.so|librt\.so|ld-linux|linux-vdso|libresolv\.so|libutil\.so)')
    scanned: set[str] = set()
    while True:
        before = len(list(lib_dir.glob('*')))
        for consumer in staged_files():
            if str(consumer) in scanned:
                continue
            scanned.add(str(consumer))
            output = run(['ldd', str(consumer)])
            for line in output.splitlines():
                m = re.search(r'=>\s+(/[^ ]+)', line)
                if not m:
                    m = re.match(r'\s*(/[^ ]+)\s+\(', line)
                if not m:
                    if 'not found' in line:
                        raise RuntimeError(f'Unresolved dependency for {consumer}: {line.strip()}')
                    continue
                src = Path(m.group(1))
                name = src.name
                if system_re.match(name) or name.startswith('ld-linux'):
                    continue
                dst = lib_dir / name
                if not dst.exists():
                    shutil.copy2(src.resolve(), dst)
        after = len(list(lib_dir.glob('*')))
        if after == before:
            break
    for f in staged_files():
        run(['patchelf', '--set-rpath', '$ORIGIN/../lib' if f.parent == bin_dir else '$ORIGIN', str(f)])
    for f in [bin_dir / 'ffmpeg', bin_dir / 'ffprobe']:
        out = run(['ldd', str(f)])
        if 'not found' in out:
            raise RuntimeError(f'Unresolved bundled dependency after relocation: {f}\n{out}')
else:
    if not shutil.which('otool') or not shutil.which('install_name_tool'):
        raise SystemExit('otool and install_name_tool are required on macOS')
    scanned: set[str] = set()
    system_prefixes = ('/usr/lib/', '/System/Library/', '/Library/Apple/System/Library/')

    def deps(consumer: Path):
        out = run(['otool', '-L', str(consumer)])
        rows = []
        own_id = None
        if consumer.suffix == '.dylib':
            id_output = run(['otool', '-D', str(consumer)])
            id_lines = [line.strip() for line in id_output.splitlines()[1:] if line.strip()]
            own_id = id_lines[0] if id_lines else None
        for line in out.splitlines()[1:]:
            item = line.strip()
            if item:
                dependency = item.split(' (compatibility version', 1)[0]
                # otool -L lists a dylib's own LC_ID_DYLIB as its first row.
                # It is an install name, not a dependency to copy or rewrite.
                if dependency == own_id:
                    continue
                rows.append(dependency)
        return rows

    def rpaths(consumer: Path):
        out = run(['otool', '-l', str(consumer)])
        rows, waiting = [], False
        for line in out.splitlines():
            item = line.strip()
            if item == 'cmd LC_RPATH':
                waiting = True
            elif waiting and item.startswith('path '):
                value = item[5:].split(' (offset', 1)[0]
                value = value.replace('@loader_path', str(consumer.parent))
                value = value.replace('@executable_path', str(bin_dir / 'ffmpeg'))
                rows.append(Path(value))
                waiting = False
        return rows

    def resolve_rpath_dependency(consumer: Path, dep: str):
        suffix = dep[len('@rpath/'): ]
        candidates = [base / suffix for base in rpaths(consumer)]
        candidates += [lib_dir / suffix, Path('/opt/homebrew/lib') / suffix, Path('/usr/local/lib') / suffix]
        for base in candidates:
            if base.exists():
                return base
        # Homebrew installs versioned formulae under opt/<formula>/lib.
        for prefix in (Path('/opt/homebrew/opt'), Path('/usr/local/opt')):
            if prefix.exists():
                for base in prefix.glob('*/lib/' + suffix):
                    if base.exists():
                        return base
        return None

    while True:
        before = len(list(lib_dir.glob('*')))
        for consumer in staged_files():
            if str(consumer) in scanned:
                continue
            scanned.add(str(consumer))
            for dep in deps(consumer):
                if dep.startswith(system_prefixes):
                    continue
                if dep.startswith('@loader_path/'):
                    candidate = (consumer.parent / dep[len('@loader_path/'):]).resolve()
                elif dep.startswith('@rpath/'):
                    candidate = resolve_rpath_dependency(consumer, dep)
                    if candidate is None:
                        raise RuntimeError(f'Cannot resolve @rpath dependency {dep} referenced by {consumer}')
                else:
                    candidate = Path(dep)
                if not candidate.exists():
                    raise RuntimeError(f'Cannot resolve macOS dependency {dep} referenced by {consumer}')
                dst = lib_dir / candidate.name
                if not dst.exists():
                    shutil.copy2(candidate.resolve(), dst)
        after = len(list(lib_dir.glob('*')))
        if after == before:
            break

    # Rewrite every non-system dependency to a path relative to its consumer.
    for consumer in staged_files():
        for dep in deps(consumer):
            if dep.startswith(system_prefixes):
                continue
            name = dep.rsplit('/', 1)[-1]
            if name.startswith('@rpath/'):
                name = name.split('/', 1)[1]
            new = f'@loader_path/../lib/{name}' if consumer.parent == bin_dir else f'@loader_path/{name}'
            if dep != new:
                run(['install_name_tool', '-change', dep, new, str(consumer)])
    for dylib in lib_dir.glob('*.dylib'):
        run(['install_name_tool', '-id', f'@rpath/{dylib.name}', str(dylib)])
    # Ensure no non-system absolute Homebrew/MacPorts references remain.
    for consumer in staged_files():
        for dep in deps(consumer):
            if dep.startswith(system_prefixes) or dep.startswith('@loader_path/'):
                continue
            raise RuntimeError(f'Non-relocatable macOS dependency remains: {dep} in {consumer}')

print(f'Bundled runtime dependencies for {target}: {lib_dir}')
