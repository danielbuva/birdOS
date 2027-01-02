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

APPS = ('calculator', 'picture', 'battery', 'shortcuts', 'clock', 'playtime', 'files', 'radio', 'tv')


def inventory(folder):
    return {str(p.relative_to(folder)): (stat.S_IMODE(p.stat().st_mode), p.read_bytes())
            for p in sorted(folder.rglob('*')) if p.is_file()}


def build(repo, parent, app, compiler, stamp):
    source = parent / 'source'
    (source / 'apps').mkdir(parents=True)
    shutil.copy2(repo / 'LICENSE', source / 'LICENSE')
    for name in (app, 'kit'):
        shutil.copytree(repo / 'apps' / name, source / 'apps' / name)
    if app == 'playtime':
        (source / 'apps' / 'scraper').mkdir()
        shutil.copy2(repo / 'apps' / 'scraper' / 'bird-art.h', source / 'apps' / 'scraper' / 'bird-art.h')
    if app in ('files','radio','tv'):
        (source / 'tools/phone').mkdir(parents=True)
        for name in ('bird-files.h','bird-online.h','bird-wifi-ask.h'):
            shutil.copy2(repo/'tools/phone'/name,source/'tools/phone'/name)
    if app in ('radio','tv'):
        (source/'tools/system').mkdir(parents=True)
        shutil.copy2(repo/'tools/system/bird-music.h',source/'tools/system/bird-music.h')
    if app == 'tv':
        shutil.copytree(repo/'apps/radio',source/'apps/radio')
    if app == 'files':
        (source/'apps/file-transfer').mkdir();(source/'site').mkdir()
        for path in ('apps/file-transfer/make-page.py','site/catalog.json','bird-library-index.py','generate-launcher-catalog.py'):
            shutil.copy2(repo/path,source/path)
    (source / 'launcher').mkdir()
    for header in ('bird-device-contract', 'bird-dpad-mode', 'bird-hint', 'bird-label', 'bird-menu-dim', 'bird-page-out', 'bird-words', 'bird-layout', 'bird-page-radio'):
        shutil.copy2(repo / 'launcher' / (header + '.h'), source / 'launcher' / (header + '.h'))
    for path in source.rglob('*'):
        if path.is_file():
            os.utime(path, (stamp, stamp))
    out = parent / 'package'
    env = dict(os.environ, CC=compiler, CC_STATIC=compiler, CPU='-mcpu=cortex-a53', LC_ALL='C', TZ='UTC', SOURCE_DATE_EPOCH=str(stamp))
    subprocess.run(['bash', str(source / 'apps' / app / 'build.sh'), str(out)],
                   check=True, env=env, cwd=source, timeout=180)
    return inventory(out)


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
    args = parser.parse_args()
    compiler = shutil.which(args.compiler)
    if not compiler:
        print('SKIP: AArch64 compiler unavailable')
        return 77
    compiler = str(Path(compiler).absolute())
    target = subprocess.check_output([compiler, '-dumpmachine'], text=True).strip()
    if not target.startswith('aarch64'):
        raise SystemExit(f'expected AArch64 compiler, got {target}')
    print('COMPILER', subprocess.check_output([compiler, '--version'], text=True).splitlines()[0])
    for app in args.app or APPS:
        with tempfile.TemporaryDirectory(prefix='bird-repro-a-') as a, tempfile.TemporaryDirectory(prefix='bird-repro-other-b-') as b:
            start = time.time_ns()
            left = build(args.repo.resolve(), Path(a), app, compiler, 946684800)
            second = time.time_ns()
            right = build(args.repo.resolve(), Path(b), app, compiler, 1577836800)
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
