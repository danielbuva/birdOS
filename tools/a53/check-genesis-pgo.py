#!/usr/bin/env python3
"""Disposable Genesis/Gambatte PGO feasibility; run when the build slot is free.

Supply a trusted clean source prepared by the selected pinned recipe and explicit
target compiler, observer and QEMU-user environment. Never run on user content.
No device or release. Optional marked observer reports guest dispatch counts
for two fixed normal held-out frame calls, never retired instructions.
"""
import argparse
import concurrent.futures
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
GAMBATTE_SHA = {
    'train-frame.gb': 'ba1735a475edadee71d14713a7544764930e3fbe3f1800b1e3b60ffc40955281',
    'train-save.gb': '3c2e5b37f8c943bb828be22c5e87b06398eb6b34f79b59d183e9654898d3f0c6',
    'held-color.gbc': '8a6bf8a14536048fa9a2ede1f4fb25e76781aef1dd4ee481bd4f504369e9f176',
    'held-pair.gb': '8c87995fb5ead22c194a2db2a375560c9382fa41369e76ac9d4b820e72ba23e8',
}
SPECS = {
    'genesis_plus_gx': {
        'train': TRAIN, 'held': HELD, 'hashes': ROM_SHA, 'workloads': {},
        'header': 'libretro/bird-options.h',
        'source_sha': 'be06709c4706f26d0a96c299e8553434daa5852d5f8fa3ec4eb4637eea8e1c9e',
    },
    'gambatte': {
        'train': ('train-frame.gb', 'train-save.gb'),
        'held': ('held-color.gbc', 'held-pair.gb'),
        'hashes': GAMBATTE_SHA,
        # Color is the Frame program at double speed in another console mode,
        # while Pair is a separately authored RAM-progress workload. Save and
        # Pair deliberately have no moving graphics or music.
        'workloads': {'train-frame.gb': 'av-pad', 'train-save.gb': 'battery',
                      'held-color.gbc': 'av-pad', 'held-pair.gb': 'pair'},
        'header': 'libgambatte/libretro/bird-options.h',
        'source_sha': None,  # require a reviewed prepared manifest for this core
    },
}


def core_make_args(core):
    if core == 'genesis_plus_gx':
        return []
    assert core == 'gambatte'
    # Match cores.sh: its root lock supplies the explicit version, not outer git.
    locks = [line.split() for line in (ROOT/'tools/system/cores.lock').read_text().splitlines()]
    versions = [row[5] for row in locks if len(row) == 6 and row[1] == core and row[3] == '.']
    assert len(versions) == 1 and re.fullmatch('[0-9a-f]{40}', versions[0])
    return ['platform=unix', f'GIT_VERSION=" {versions[0][:10]}"']


def generator(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/f'tools/system/check-{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture_bytes(core):
    continuity = generator('continuity')
    if core == 'genesis_plus_gx':
        return {'train-md.md': frame_roms.rom('md'), 'train-sms.sms': frame_roms.rom('sms'),
                'held-sms.sms': continuity.sega(False), 'held-gg.gg': continuity.sega(True)}
    assert core == 'gambatte'
    return {'train-frame.gb': frame_roms.rom('gb'), 'train-save.gb': generator('saves').cartridge(),
            'held-color.gbc': continuity.color(), 'held-pair.gb': generator('pairs').cartridge()}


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
    args.extend(core_make_args(CORE_NAME))
    if clean: args.append('clean')
    command(args, SRC, env, OUT/f'{name}.log', 900)
    if clean:
        check_source()
    else:
        assert CORE.is_file()
        print(name, 'elf bytes', CORE.stat().st_size, 'sha256', digest(CORE), flush=True)
        if name != 'generate':
            shutil.copyfile(CORE, OUT/f'{name}.so')


def semantics(log, count, workload='av'):
    lines = log.read_text(errors='replace').splitlines()
    frames = [line for line in lines if line.startswith('bird-frame ')]
    loaded = [line for line in lines if line.startswith('bird-loaded ')]
    assert lines.count('bird-closed') == 1 and len(loaded) == 1 and len(frames) == count, log
    rows = [line.split() for line in frames]
    assert all(len(row) == 14 for row in rows), log
    assert all(int(row[1]) == 120+i for i,row in enumerate(rows)), log
    if workload in ('battery', 'pair'):
        # Witnesses are four sampled bytes at offset zero, not whole-RAM
        # hashes. Do not accept a constant/absent counter as meaningful play.
        for index in (13, 12) if workload == 'pair' else (13,):
            values = [row[index] for row in rows]
            assert all(re.fullmatch('[0-9a-f]{8}', value) for value in values), 'no RAM witness'
            assert len(set(values)) >= 2, 'no changing RAM witness'
    else:
        assert workload in ('av', 'av-pad')
        assert any(int(row[4]) for row in rows), 'no picture'
        assert len({row[5] for row in rows}) >= 2, 'no changing picture'
        assert any(int(row[7]) for row in rows), 'no nonzero audio'
        if workload == 'av-pad':
            assert any(int(row[3]) for row in rows), 'no pressed input witness'
    return loaded + frames


def observe(arm, name, mode, count, state=None, core=None):
    assert name in SPEC['hashes']
    # Instrumented builds train only on the explicitly enumerated pair.
    if arm == 'generate': assert name in SPEC['train'] and mode == 'play' and count == 600
    cwd = OUT/'work'/arm/name/mode
    cwd.mkdir(parents=True)
    env = build_env()
    env.update(HOME=str(cwd), BIRD_CORE_PAD='1', BIRD_CORE_PRIME='0',
               BIRD_CORE_RAM='0', BIRD_CORE_SAVE='0')
    args = [QEMU, '-L', SYSROOT, '-E', f'LD_LIBRARY_PATH={LIBRARY_PATH}',
            OBSERVE, core or CORE, FIX/name, mode, '120', str(count), 'pulse']
    if state: args.append(state)
    log = cwd/'observe.log'
    command(args, cwd, env, log, 180)
    return semantics(log, count, SPEC['workloads'].get(name, 'av'))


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
    for name in SPEC['train'] + SPEC['held']:
        rows[(name,'play')] = observe(arm, name, 'play', 240)
        if name in SPEC['held']:
            state = OUT/'work'/arm/name/'check.state'
            rows[(name,'write')] = observe(arm, name, 'write', 240, state)
            assert state.is_file() and state.stat().st_size > 0
            rows[(name,'read')] = observe(arm, name, 'read', 240, state)
            rows[(name,'reset')] = observe(arm, name, 'reset', 240)
            assert rows[(name,'write')][1:] == rows[(name,'read')][1:], 'fresh restore differs'
    return rows


def compare(arm, baseline, candidate):
    assert baseline.keys() == candidate.keys()
    for key in baseline:
        assert baseline[key] == candidate[key], ('normal callback mismatch', arm, key)
    if CORE_NAME == 'gambatte':
        for name in SPEC['held']:
            reference = OUT/'work'/'baseline'/name/'check.state'
            other = OUT/'work'/arm/name/'check.state'
            # Gambatte initializes both cartridge clocks from wall time even
            # for these ordinary non-RTC fixtures. Different start seconds
            # cannot establish a raw-state mismatch between compiler flags.
            # Compare new, untouched outputs using a whole-second bracket;
            # no clock override, state normalization or acceptance on a miss.
            print('unbracketed states', arm, name, 'exact', digest(reference) == digest(other), flush=True)
            clock_matched_state(arm, name, baseline[(name, 'write')])


def clock_matched_state(arm, name, reference):
    for attempt in range(3):
        epoch = int(time.time()) + 1
        time.sleep(max(0, epoch - time.time() + 0.03))

        def capture(which):
            label = f'clock-{arm}-{attempt}-{which}'
            state = OUT/'work'/label/name/'write'/'state'
            rows = observe(label, name, 'write', 240, state, OUT/f'{which}.so')
            assert rows == reference, ('clock-pair callback mismatch', arm, name, which)
            return int(time.time()), digest(state), state.stat().st_size

        started = int(time.time())
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as workers:
            left, right = workers.map(capture, ('baseline', arm))
        if started != epoch or left[0] != epoch or right[0] != epoch:
            print('clock bracket missed', arm, name, attempt + 1, flush=True)
            continue
        assert left[1:] == right[1:], ('matched-clock genuine state mismatch', arm, name)
        print('matched-clock states exact', arm, name, left[2], 'bytes', flush=True)
        return
    raise AssertionError(('no complete matching clock bracket; state comparison inconclusive', arm, name))


def dispatch_tools():
    spec = importlib.util.spec_from_file_location(
        'launcher_actions', ROOT/'tools/cloud/check-launcher-actions.py')
    actions = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(actions)
    return actions


def dispatch_fixture_checks(arms, reference):
    """Measure only the same authored held-out play rows already validated."""
    actions = dispatch_tools()
    marks = actions.marker_addresses(NM, MARKED_OBSERVE)
    options = (f'{DISPATCH_PLUGIN},begin={marks["measure_begin"]:#x},'
               f'end={marks["measure_end"]:#x}')
    results = {}
    for arm in arms:
        assert arm in ('baseline', 'use', 'lto')
        for name in SPEC['held']:
            fixture = FIX/name
            assert digest(fixture) == SPEC['hashes'][name]
            ordinary = reference[(name, 'play')]
            assert len(ordinary) == 241
            for index in (120, 135):
                cwd = OUT/'dispatch'/arm/name/str(index)
                cwd.mkdir(parents=True)
                env = build_env()
                env.update(HOME=str(cwd), BIRD_CORE_PAD='1', BIRD_CORE_PRIME='0',
                           BIRD_CORE_RAM='0', BIRD_CORE_SAVE='0')
                args = [QEMU, '-L', SYSROOT, '-E', f'LD_LIBRARY_PATH={LIBRARY_PATH}',
                        '-plugin', options, MARKED_OBSERVE, OUT/f'{arm}.so',
                        fixture, 'play', str(index), '1', 'pulse']
                (count, barrier), output = actions.stream_trace(
                    args, marks, parser=actions.dispatch_count,
                    max_bytes=actions.MAX_STDOUT_BYTES, max_records=32,
                    cwd=cwd, env=env)
                assert barrier is None
                assert 0 < count < actions.MAX_TRACE_RECORDS
                lines = output.decode().splitlines()
                selected = [line for line in lines if line.startswith('bird-loaded ') or
                            line.startswith('bird-frame ')]
                assert lines.count('bird-closed') == 1 and lines[-1] == 'bird-closed', (arm, name, index)
                assert selected == [ordinary[0], ordinary[1+index-120]], (
                    'marked frame differs from validated ordinary replay', arm, name, index)
                results[(arm, name, index)] = count
                print('GUEST-user dispatch', arm, name, index, count,
                      'ordinary row matched', flush=True)
    for name in SPEC['held']:
        for index in (120, 135):
            print('GUEST-user matched ordinary rows', name, index,
                  ' '.join(f'{arm}={results[(arm, name, index)]}' for arm in arms),
                  flush=True)
    print('GUEST-user matched dispatch cases', len(results), flush=True)
    return results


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
    for number,name in enumerate(SPEC['train'], 1):
        observe('generate', name, 'play', 600)
        current = profiles_after(number)
        if first is not None: assert first.keys() == current.keys(), 'profile file set changed'
        first = current
    assert len(list((OUT/'work/generate').iterdir())) == len(SPEC['train'])
    make('clean-generate', clean=True)
    use = f'-fprofile-use={P}'
    make('use', use + ' -Werror=missing-profile -Werror=coverage-mismatch', use)
    profile_use = validate('use')
    compare('use', baseline, profile_use)
    assert {f.relative_to(P).as_posix():digest(f) for f in P.rglob('*.gcda')} == first
    arms = ['baseline', 'use']
    if COMPARE_LTO:
        make('clean-use', clean=True)
        make('lto', '-flto', '-flto')
        compare('lto', baseline, validate('lto'))
        assert {f.relative_to(P).as_posix():digest(f) for f in P.rglob('*.gcda')} == first
        arms.append('lto')
    for tool,args in ((READELF, ['-d']), (NM, ['-D','--defined-only'])):
        outputs = []
        for arm in arms:
            file = OUT/f'{arm}.so'
            p = subprocess.run([str(tool),*args,str(file)], cwd=OUT, env=build_env(),
                               capture_output=True,text=True,check=True,timeout=15)
            (OUT/f'{arm}-{tool.name}.txt').write_text(p.stdout)
            if args == ['-d']:
                outputs.append(sorted(re.findall(r'\(NEEDED\).*\[(.*?)\]', p.stdout)))
            else:
                outputs.append(sorted(line.split()[-1] for line in p.stdout.splitlines() if line.split() and line.split()[-1].startswith('retro_')))
        assert outputs[0] and all(outputs[0] == output for output in outputs[1:]), ('ABI/dependency mismatch', tool.name)
    if MARKED_OBSERVE is not None:
        dispatch_fixture_checks(arms, baseline)
    print('HOST/GUEST-user feasibility: profile-use consumed, exact matching normal callbacks', len(baseline), 'pairs; elapsed lab seconds', round(time.monotonic()-started,1), flush=True)
    if COMPARE_LTO: print('LTO also exact across the same normal callback pairs and ABI/dependencies.', flush=True)
    if MARKED_OBSERVE is None:
        print('No exact instruction counts, physical latency, or hardware power result.', flush=True)
    else:
        print('No hardware-retired instruction, physical latency, or hardware power result.', flush=True)


def cli():
    global W, SRC, P, OUT, FIX, CORE, QEMU, OBSERVE, DUMP, CC, CXX, AR, RANLIB, READELF, NM, SYSROOT, LIBRARY_PATH
    global CORE_NAME, SPEC, COMPARE_LTO, MARKED_OBSERVE, DISPATCH_PLUGIN
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core', choices=SPECS, default='genesis_plus_gx')
    parser.add_argument('--compare-lto', action='store_true', help='also build and validate a separate +LTO arm')
    parser.add_argument('--prepared', type=Path, required=True, help='trusted, clean source from selected locked recipe')
    parser.add_argument('--work', type=Path, required=True, help='new disposable directory; must not exist')
    for name in ('cc', 'cxx', 'ar', 'ranlib', 'gcov-dump', 'readelf', 'nm', 'qemu', 'observer', 'sysroot'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--library-path', required=True, help='explicit target libraries for QEMU')
    parser.add_argument('--source-sha256', help='expected prepared source manifest digest (required for Gambatte; reviewed default for Genesis)')
    parser.add_argument('--marked-observer', type=Path,
                        help='separate non-PIE core-observe built with BIRD_CORE_FRAME_DISPATCH')
    parser.add_argument('--dispatch-plugin', type=Path,
                        help='matching local launcher-action-dispatch QEMU plugin')
    a = parser.parse_args()
    if bool(a.marked_observer) != bool(a.dispatch_plugin):
        parser.error('--marked-observer and --dispatch-plugin must be supplied together')
    MARKED_OBSERVE = a.marked_observer.resolve() if a.marked_observer else None
    DISPATCH_PLUGIN = a.dispatch_plugin.resolve() if a.dispatch_plugin else None
    if MARKED_OBSERVE is not None:
        if not MARKED_OBSERVE.is_file() or not DISPATCH_PLUGIN.is_file() or ',' in str(DISPATCH_PLUGIN):
            parser.error('marked observer/plugin must exist; plugin path cannot contain commas')
        if MARKED_OBSERVE == a.observer.resolve():
            parser.error('marked observer must be separate from ordinary observer')
    CORE_NAME, SPEC, COMPARE_LTO = a.core, SPECS[a.core], a.compare_lto
    expected = a.source_sha256 or SPEC['source_sha']
    if not expected or not re.fullmatch('[0-9a-f]{64}', expected):
        parser.error('a reviewed --source-sha256 is required for the selected core')
    W, prepared = a.work.resolve(), a.prepared.resolve()
    assert not W.exists() and prepared.is_dir() and not W.is_relative_to(prepared)
    assert (prepared/'Makefile.libretro').is_file() and (prepared/SPEC['header']).is_file()
    assert not list(prepared.rglob('*.o')) and not list(prepared.rglob('*.so'))
    QEMU, OBSERVE, DUMP = a.qemu.resolve(), a.observer.resolve(), a.gcov_dump.resolve()
    CC, CXX, AR, RANLIB = a.cc.resolve(), a.cxx.resolve(), a.ar.resolve(), a.ranlib.resolve()
    READELF, NM, SYSROOT = a.readelf.resolve(), a.nm.resolve(), a.sysroot.resolve()
    LIBRARY_PATH = a.library_path
    assert all(p.is_file() for p in (QEMU, OBSERVE, DUMP, CC, CXX, AR, RANLIB, READELF, NM))
    assert SYSROOT.is_dir()
    assert all(Path(part).is_absolute() and Path(part).is_dir() for part in LIBRARY_PATH.split(':'))
    manifest = source_manifest(prepared)
    assert hashlib.sha256(manifest).hexdigest() == expected, 'prepared source manifest differs'
    SRC, P, OUT, FIX = (W/name for name in ('src','profiles','run','fixtures'))
    CORE = SRC/f'{CORE_NAME}_libretro.so'
    W.mkdir(); FIX.mkdir()
    shutil.copytree(prepared, SRC, symlinks=True)
    assert manifest == source_manifest(SRC)
    (W/'source.sha256').write_bytes(manifest)
    tools = (QEMU, OBSERVE, DUMP, CC, CXX, AR, RANLIB, READELF, NM)
    if MARKED_OBSERVE is not None:
        tools += (MARKED_OBSERVE, DISPATCH_PLUGIN)
    (W/'tools.sha256').write_text(''.join(f'{digest(p)} {p.name}\n' for p in tools))
    # Existing original generators. No arbitrary content accepted.
    fixtures = fixture_bytes(CORE_NAME)
    assert fixtures.keys() == SPEC['hashes'].keys()
    for name, body in fixtures.items():
        (FIX/name).write_bytes(body)
    assert all(digest(FIX/name) == value for name,value in SPEC['hashes'].items()), 'fixture changed; review before training'
    main()


if __name__ == '__main__':
    if not __debug__: raise SystemExit('do not disable rehearsal assertions')
    cli()
