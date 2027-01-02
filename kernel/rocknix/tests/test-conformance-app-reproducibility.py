#!/usr/bin/env python3
"""CF1: two independent package recipe builds for a bounded set of apps."""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time

APPS = ('calculator', 'picture', 'battery', 'shortcuts', 'clock', 'playtime', 'files', 'radio', 'tv', 'screen', 'games', 'file-transfer', 'warbler-deck', 'terminal', 'achievements')
ACHIEVEMENTS_LOCKS = {'upstream.tsv':'616e989fea125432d1398afc5da2e6233e49760620cccd2fbfc0a04ff215900f',
                      'patches/0001-trailing-offset.patch':'7aa81070f3cceddc607e3ee5d2d5fea7ee1e90403abc76182bf194fe3bd2a7cf'}
ACHIEVEMENTS_PINS = {'rcheevos':'accbe7ccacaa7ba5c9adbc1840b468034afaad07593685c7f05dda24c3cb4f3d',
                     'chdr':'7c77d918e018c0c1fe4ffd34b90586c50a8005b3bb37b49ac5be04e6cd0ac270'}
TERMINAL_PIN = '28a3d6e7752fb99b1c91f73aa46a6ef67ae7ab531e45df9e8f983b3be19c5e9a'


def inventory(folder):
    return {str(p.relative_to(folder)): (stat.S_IMODE(p.stat().st_mode), p.read_bytes())
            for p in sorted(folder.rglob('*')) if p.is_file()}


def terminal_files(folder):
    trees = [p for n in ('libvterm/src','libvterm/include') for p in (folder/n).rglob('*') if p.is_file()]
    return sorted(trees + [folder/n for n in ('libvterm/tbl2inc_c.pl','libvterm/LICENSE',
                  'spleen/spleen-8x16.bdf','spleen/spleen-12x24.bdf','spleen/LICENSE')],key=lambda p:p.relative_to(folder).as_posix())


def terminal_digest(folder):
    digest = hashlib.sha256()
    for path in terminal_files(folder):
        digest.update(path.relative_to(folder).as_posix().encode()+b'\0'+hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def source_tree_digest(folder):
    digest=hashlib.sha256()
    for path in sorted(folder.rglob('*')):
        assert not path.is_symlink(),path
        if path.is_file():digest.update(path.relative_to(folder).as_posix().encode()+b'\0'+hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()

def build(repo, parent, app, compiler, stamp, terminal_inputs=None, achievements_inputs=None):
    source = parent / 'source'
    (source / 'apps').mkdir(parents=True)
    shutil.copy2(repo / 'LICENSE', source / 'LICENSE')
    for name in (app, 'kit'):
        if name=='achievements':
            target=source/'apps'/name;target.mkdir()
            # Actual standalone app sources only, no emulator integration.
            for item in (repo/'apps'/name).iterdir():
                if item.is_file():shutil.copy2(item,target/item.name)
        else:
            shutil.copytree(repo / 'apps' / name, source / 'apps' / name)
    if app == 'playtime':
        (source / 'apps' / 'scraper').mkdir()
        shutil.copy2(repo / 'apps' / 'scraper' / 'bird-art.h', source / 'apps' / 'scraper' / 'bird-art.h')
    if app in ('files','radio','tv','games','file-transfer','achievements'):
        (source / 'tools/phone').mkdir(parents=True)
        for name in ('bird-files.h','bird-online.h','bird-wifi-ask.h'):
            shutil.copy2(repo/'tools/phone'/name,source/'tools/phone'/name)
    if app in ('radio','tv'):
        (source/'tools/system').mkdir(parents=True)
        shutil.copy2(repo/'tools/system/bird-music.h',source/'tools/system/bird-music.h')
    if app == 'tv':
        shutil.copytree(repo/'apps/radio',source/'apps/radio')
    if app == 'warbler-deck':
        (source/'apps/radio').mkdir()
        shutil.copy2(repo/'apps/radio/player-start.h',source/'apps/radio/player-start.h')
    if app in ('files','file-transfer'):
        (source/'apps/file-transfer').mkdir(exist_ok=True);(source/'site').mkdir()
        for path in ('apps/file-transfer/make-page.py','site/catalog.json','bird-library-index.py','generate-launcher-catalog.py'):
            shutil.copy2(repo/path,source/path)
    if app == 'file-transfer':
        for name in ('bird-http.h','bird-seal.h','page-seal.js'):
            shutil.copy2(repo/'tools/phone'/name,source/'tools/phone'/name)
    (source / 'launcher').mkdir()
    for header in ('bird-device-contract', 'bird-dpad-mode', 'bird-hint', 'bird-label', 'bird-menu-dim', 'bird-page-out', 'bird-words', 'bird-layout', 'bird-page-radio'):
        shutil.copy2(repo / 'launcher' / (header + '.h'), source / 'launcher' / (header + '.h'))
    cwd=source
    if app=='terminal':
        cwd=parent/'build';cwd.mkdir()
        for path in terminal_files(terminal_inputs):
            dest=cwd/path.relative_to(terminal_inputs);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
    if app=='achievements':
        cwd=parent/'build';cwd.mkdir()
        for name in ACHIEVEMENTS_PINS:shutil.copytree(achievements_inputs/name,cwd/name)
    for path in parent.rglob('*'):
        if path.is_file():
            os.utime(path, (stamp, stamp))
    out = parent / 'package'
    env = dict(os.environ, CC=compiler, CC_STATIC=compiler, CPU='-mcpu=cortex-a53', LC_ALL='C', TZ='UTC', SOURCE_DATE_EPOCH=str(stamp))
    subprocess.run(['bash', str(source / 'apps' / app / 'build.sh'), str(out)],
                   check=True, env=env, cwd=cwd, timeout=180)
    result=inventory(out)
    if app=='terminal':
        font=subprocess.check_output([sys.executable,'-B',str(source/'apps/terminal/font.py'),str(cwd/'spleen')],env=env,timeout=30)
        result['@generated/font.h']=(0o644,font)
    if app=='games':
        header=subprocess.check_output([sys.executable,'-B',str(source/'apps/games/pack.py'),str(source/'apps/games/catalog.tsv')],env=env,timeout=30)
        result['@generated/games-catalog.h']=(0o644,header)
    if app=='file-transfer':
        header=parent/'page.generated.h'
        subprocess.run([sys.executable,'-B',str(source/'apps/file-transfer/make-page.py'),str(header)],env=env,check=True,timeout=30)
        result['@generated/page.generated.h']=(stat.S_IMODE(header.stat().st_mode),header.read_bytes())
    return result


def first_difference(left, right):
    for offset, (a, b) in enumerate(zip(left, right)):
        if a != b:
            return offset
    return min(len(left), len(right)) if len(left) != len(right) else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument('--compiler', default=os.environ.get('BIRD_REPRO_CC', 'aarch64-linux-gnu-gcc'))
    parser.add_argument('--app', choices=APPS, action='append')
    parser.add_argument('--terminal-inputs',type=Path,help='explicit pinned extracted libvterm and Spleen source directory')
    parser.add_argument('--terminal-inputs-sha256',default=TERMINAL_PIN)
    parser.add_argument('--achievements-inputs',type=Path,help='explicit pinned extracted rcheevos (patched) and libchdr trees')
    args = parser.parse_args()
    chosen=args.app or APPS[:-2]
    if 'achievements' in chosen:
        if args.achievements_inputs is None or not args.achievements_inputs.is_dir():
            print('SKIP: achievements requires separately available pinned sources');return 77
        for name,expected in ACHIEVEMENTS_LOCKS.items():
            path=args.repo/'apps/achievements'/name
            assert hashlib.sha256(path.read_bytes()).hexdigest()==expected,('re-lock achievement sources',name)
        for name,expected in ACHIEVEMENTS_PINS.items():
            folder=args.achievements_inputs/name
            if not folder.is_dir() or source_tree_digest(folder)!=expected:
                print('SKIP: achievements source tree absent or differs from explicit pin:',name);return 77
    if 'terminal' in chosen:
        if args.terminal_inputs is None or not args.terminal_inputs.is_dir():
            print('SKIP: terminal requires separately available pinned sources');return 77
        if terminal_digest(args.terminal_inputs)!=args.terminal_inputs_sha256:
            print('SKIP: terminal source bytes differ from explicit pin');return 77
    compiler = shutil.which(args.compiler)
    if not compiler:
        print('SKIP: AArch64 compiler unavailable')
        return 77
    compiler = str(Path(compiler).absolute())
    target = subprocess.check_output([compiler, '-dumpmachine'], text=True).strip()
    if not target.startswith('aarch64'):
        raise SystemExit(f'expected AArch64 compiler, got {target}')
    print('COMPILER', subprocess.check_output([compiler, '--version'], text=True).splitlines()[0])
    for app in chosen:
        with tempfile.TemporaryDirectory(prefix='bird-repro-a-') as a, tempfile.TemporaryDirectory(prefix='bird-repro-other-b-') as b:
            start = time.time_ns()
            left = build(args.repo.resolve(), Path(a), app, compiler, 946684800, args.terminal_inputs, args.achievements_inputs)
            second = time.time_ns()
            right = build(args.repo.resolve(), Path(b), app, compiler, 1577836800, args.terminal_inputs, args.achievements_inputs)
            assert left and left.keys() == right.keys(), (app, left.keys(), right.keys())
            for name, (mode, data) in left.items():
                other_mode, other_data = right[name]
                offset = first_difference(data, other_data)
                assert mode == other_mode and offset is None, (app, name, mode, other_mode, offset)
                print(f'{app}/{name}: {len(data)} bytes mode={mode:o} sha256={hashlib.sha256(data).hexdigest()}')
            print(f'PASS {app}: {len(left)} files, {sum(len(x[1]) for x in left.values())} bytes; separate folders, epochs and build start times {start} {second}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
