#!/usr/bin/env python3
"""Disposable Genesis PGO feasibility only; run when the build slot is free.

Supply a trusted clean source prepared by the pinned Genesis recipe and explicit
target compiler, observer and QEMU-user environment. Never run on user content.
No device, release, or exact instruction counts.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools/a53'))
import frame_roms

BASE = '-mcpu=cortex-a53 -O2'
TRAIN = ('train-md.md', 'train-sms.sms')
HELD = ('held-sms.sms', 'held-gg.gg')
ROM_SHA = {
    'train-md.md': 'b9e45c42d41d94ee4e838a3f6dc201f4cc37050998b46f4bea475555679ab5a5',
    'train-sms.sms': '47371673287415d6670cd8d665e0f89b210281b30e51368bad9e5684f0c4e5fa',
    'held-sms.sms': '6ef4fff802a4c07ab8a0568781064e7ed54a39a7df5985fed7dbd55bcf518ba9',
    'held-gg.gg': '62eabefe0649008a7416eb6804acb2def0ce7781b69bf79718ee4c9e2facc1c4',
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_manifest(root):
    rows = []
    for p in sorted(root.rglob('*')):
        n = p.relative_to(root).as_posix()
        if p.is_symlink(): rows.append(f'link {p.readlink()} {n}\n')
        elif p.is_file(): rows.append(f'sha256 {digest(p)} {n}\n')
        elif p.is_dir(): rows.append(f'dir  {n}\n')
    return ''.join(rows).encode()


def check_source():
    assert source_manifest(SRC) == (W/'source.sha256').read_bytes(), 'source differs or stale build outputs'


def command(args, cwd, env, log, timeout):
    with log.open('xb') as stream:
        process = subprocess.Popen([str(a) for a in args], cwd=cwd, env=env,
                                   stdout=stream, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            status = process.wait(timeout=timeout)
        except BaseException:
            # Only the process group created for this disposable command.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            raise
    assert status == 0, (status, str(log))


def build_env(extra='', link_extra=''):
    env = dict(os.environ)
    for key in ('GCOV_PREFIX', 'GCOV_PREFIX_STRIP', 'MAKEFLAGS', 'MFLAGS', 'CFLAGS',
                'CXXFLAGS', 'CPPFLAGS', 'LDFLAGS', 'GIT_DIR', 'GIT_WORK_TREE', 'GIT_VERSION',
                'BIRD_CORE_RAM', 'BIRD_CORE_SAVE', 'GIT_CONFIG_COUNT'):
        env.pop(key, None)
    env.update(SOURCE_DATE_EPOCH='1794939800', LC_ALL='C', TZ='UTC',
               GIT_CEILING_DIRECTORIES=str(W), GIT_DISCOVERY_ACROSS_FILESYSTEM='0',
               HOME=str(OUT/'home'), TMPDIR=str(OUT/'tmp'),
               CFLAGS=f'{BASE} {extra}'.strip(), CXXFLAGS=f'{BASE} {extra}'.strip(),
               LDFLAGS=link_extra)
    return env


def make(name, extra='', link_extra='', clean=False):
    env = build_env(extra, link_extra)
    args = ['make', '-f', 'Makefile.libretro', '-j4', f'CC={CC}', f'CXX={CXX}',
            f'AR={AR}', f'RANLIB={RANLIB}']
    if clean: args.append('clean')
    command(args, SRC, env, OUT/f'{name}.log', 900)
    if clean:
        check_source()
    else:
        assert CORE.is_file()
        print(name, 'elf bytes', CORE.stat().st_size, 'sha256', digest(CORE), flush=True)
        if name != 'generate':
            shutil.copyfile(CORE, OUT/f'{name}.so')


def semantics(log, count):
    lines = log.read_text(errors='replace').splitlines()
    frames = [line for line in lines if line.startswith('bird-frame ')]
    loaded = [line for line in lines if line.startswith('bird-loaded ')]
    assert lines.count('bird-closed') == 1 and len(loaded) == 1 and len(frames) == count, log
    rows = [line.split() for line in frames]
    assert all(len(row) == 14 for row in rows), log
    assert all(int(row[1]) == 120+i for i,row in enumerate(rows)), log
    assert any(int(row[4]) for row in rows), 'no picture'
    assert len({row[5] for row in rows}) >= 2, 'no changing picture'
    assert any(int(row[7]) for row in rows), 'no nonzero audio'
    return loaded + frames


def observe(arm, name, mode, count, state=None):
    assert name in ROM_SHA
    # Instrumented builds train only on the explicitly enumerated pair.
    if arm == 'generate': assert name in TRAIN and mode == 'play' and count == 600
    cwd = OUT/'work'/arm/name/mode
    cwd.mkdir(parents=True)
    env = build_env()
    env.update(HOME=str(cwd), BIRD_CORE_PAD='1', BIRD_CORE_PRIME='0',
               BIRD_CORE_RAM='0', BIRD_CORE_SAVE='0')
    args = [QEMU, '-L', SYSROOT, '-E', f'LD_LIBRARY_PATH={LIBRARY_PATH}',
            OBSERVE, CORE, FIX/name, mode, '120', str(count), 'pulse']
    if state: args.append(state)
    log = cwd/'observe.log'
    command(args, cwd, env, log, 180)
    return semantics(log, count)


def profiles_after(run):
    files = sorted(P.rglob('*.gcda'))
    assert files, 'no instrumented profile files written on exit'
    manifest = {}
    for f in files:
        done = subprocess.run([str(DUMP), '-l', str(f)], env=build_env(), cwd=SRC,
                              capture_output=True, text=True, timeout=15, check=True)
        counts = re.findall(r'OBJECT_SUMMARY[^\n]*\bruns=(\d+)', done.stdout)
        assert counts == [str(run)], (str(f), counts, 'expected one cumulative run count')
        manifest[f.relative_to(P).as_posix()] = digest(f)
    (OUT/f'profiles-{run}.json').write_text(json.dumps(manifest, sort_keys=True, indent=2)+'\n')
    print('profile count', len(manifest), 'verified cumulative runs', run, flush=True)
    return manifest


def validate(arm):
    rows = {}
    for name in TRAIN + HELD:
        rows[(name,'play')] = observe(arm, name, 'play', 240)
        if name in HELD:
            state = OUT/'work'/arm/name/'check.state'
            rows[(name,'write')] = observe(arm, name, 'write', 240, state)
            assert state.is_file() and state.stat().st_size > 0
            rows[(name,'read')] = observe(arm, name, 'read', 240, state)
            rows[(name,'reset')] = observe(arm, name, 'reset', 240)
            assert rows[(name,'write')][1:] == rows[(name,'read')][1:], 'fresh restore differs'
    return rows


def main():
    # Do not reuse a partially completed run or clobber existing profiles.
    assert not OUT.exists() and not P.exists()
    check_source()
    OUT.mkdir(); P.mkdir()
    (OUT/'home').mkdir(); (OUT/'tmp').mkdir()
    started = time.monotonic()
    make('baseline')
    baseline = validate('baseline')
    assert not list(P.rglob('*.gcda'))
    make('clean-baseline', clean=True)
    generate = f'-fprofile-generate={P}'
    make('generate', generate, generate)
    first = None
    for number,name in enumerate(TRAIN, 1):
        observe('generate', name, 'play', 600)
        current = profiles_after(number)
        if first is not None: assert first.keys() == current.keys(), 'profile file set changed'
        first = current
    assert len(list((OUT/'work/generate').iterdir())) == len(TRAIN)
    make('clean-generate', clean=True)
    use = f'-fprofile-use={P}'
    make('use', use + ' -Werror=missing-profile -Werror=coverage-mismatch', use)
    profile_use = validate('use')
    assert baseline.keys() == profile_use.keys()
    for key in baseline:
        assert baseline[key] == profile_use[key], ('normal callback mismatch', key)
    assert {f.relative_to(P).as_posix():digest(f) for f in P.rglob('*.gcda')} == first
    for tool,args in ((READELF, ['-d']), (NM, ['-D','--defined-only'])):
        outputs = []
        for arm in ('baseline','use'):
            file = OUT/f'{arm}.so'
            p = subprocess.run([str(tool),*args,str(file)], cwd=OUT, env=build_env(),
                               capture_output=True,text=True,check=True,timeout=15)
            (OUT/f'{arm}-{tool.name}.txt').write_text(p.stdout)
            if args == ['-d']:
                outputs.append(sorted(re.findall(r'\(NEEDED\).*\[(.*?)\]', p.stdout)))
            else:
                outputs.append(sorted(line.split()[-1] for line in p.stdout.splitlines() if line.split() and line.split()[-1].startswith('retro_')))
        assert outputs[0] and outputs[0] == outputs[1], ('ABI/dependency mismatch', tool.name)
    print('HOST/GUEST-user feasibility: profile-use consumed, exact matching normal callbacks', len(baseline), 'pairs; elapsed lab seconds', round(time.monotonic()-started,1), flush=True)
    print('No exact instruction counts, physical latency, or hardware power result.', flush=True)


def cli():
    global W, SRC, P, OUT, FIX, CORE, QEMU, OBSERVE, DUMP, CC, CXX, AR, RANLIB, READELF, NM, SYSROOT, LIBRARY_PATH
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared', type=Path, required=True, help='trusted, clean source from locked Genesis recipe')
    parser.add_argument('--work', type=Path, required=True, help='new disposable directory; must not exist')
    for name in ('cc', 'cxx', 'ar', 'ranlib', 'gcov-dump', 'readelf', 'nm', 'qemu', 'observer', 'sysroot'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--library-path', required=True, help='explicit target libraries for QEMU')
    parser.add_argument('--source-sha256', default='be06709c4706f26d0a96c299e8553434daa5852d5f8fa3ec4eb4637eea8e1c9e',
                        help='expected prepared source manifest digest (review if recipe changes)')
    a = parser.parse_args()
    W, prepared = a.work.resolve(), a.prepared.resolve()
    assert not W.exists() and prepared.is_dir() and not W.is_relative_to(prepared)
    assert (prepared/'Makefile.libretro').is_file() and (prepared/'libretro/bird-options.h').is_file()
    assert not list(prepared.rglob('*.o')) and not list(prepared.rglob('*.so'))
    QEMU, OBSERVE, DUMP = a.qemu.resolve(), a.observer.resolve(), a.gcov_dump.resolve()
    CC, CXX, AR, RANLIB = a.cc.resolve(), a.cxx.resolve(), a.ar.resolve(), a.ranlib.resolve()
    READELF, NM, SYSROOT = a.readelf.resolve(), a.nm.resolve(), a.sysroot.resolve()
    LIBRARY_PATH = a.library_path
    assert all(p.is_file() for p in (QEMU, OBSERVE, DUMP, CC, CXX, AR, RANLIB, READELF, NM))
    assert SYSROOT.is_dir()
    assert all(Path(part).is_absolute() and Path(part).is_dir() for part in LIBRARY_PATH.split(':'))
    manifest = source_manifest(prepared)
    assert hashlib.sha256(manifest).hexdigest() == a.source_sha256, 'prepared source manifest differs'
    SRC, P, OUT, FIX = (W/name for name in ('src','profiles','run','fixtures'))
    CORE = SRC/'genesis_plus_gx_libretro.so'
    W.mkdir(); FIX.mkdir()
    shutil.copytree(prepared, SRC, symlinks=True)
    assert manifest == source_manifest(SRC)
    (W/'source.sha256').write_bytes(manifest)
    (W/'tools.sha256').write_text(''.join(f'{digest(p)} {p.name}\n' for p in (QEMU, OBSERVE, DUMP, CC, CXX, AR, RANLIB, READELF, NM)))
    # Existing original generators. No arbitrary content accepted.
    spec = importlib.util.spec_from_file_location('continuity', ROOT/'tools/system/check-continuity.py')
    continuity = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(continuity)
    for name, body in {'train-md.md':frame_roms.rom('md'), 'train-sms.sms':frame_roms.rom('sms'),
                       'held-sms.sms':continuity.sega(False), 'held-gg.gg':continuity.sega(True)}.items():
        (FIX/name).write_bytes(body)
    assert all(digest(FIX/name) == value for name,value in ROM_SHA.items()), 'fixture changed; review before training'
    main()


if __name__ == '__main__':
    if not __debug__: raise SystemExit('do not disable rehearsal assertions')
    cli()
