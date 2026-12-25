#!/usr/bin/env python3
"""Kept code against the core without it, on random SH4 programs.

    check.py CORE.so FLYCAST_SOURCE --translator-check PATH/check-flycast-translator.py
        --qemu QEMU-WITH-PLUGINS --jumps jumps.so [--programs N] [--first SEED] [--all]
        [--forget-faults] [--loads N] [--runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"] [--libs DIR]

CORE.so is a Flycast with tools/system/flycast-kept.patch. The programs are the ones of
check-flycast-translator.py (loops, calls, floats, every kind of memory, a timer's interrupts,
code that is written over). For every program:

  1. it runs once with the record and the count of jumps (run of the "first session"),
  2. region.py makes kept code from that, prove.py proves it; what it refuses is left out,
  3. it runs without kept code and with it, each in a fresh process. Result line and saved
     state must be the same.

--all makes pieces also where the estimate expects no gain, to try more code.
--forget-faults makes them also from blocks with an access to a hardware register. Kept code
then does such an access the slow way and the piece is taken out: the path for an address the
first session never met.
--loads N loads a saved position back N times in the middle of every run (host-load.c): the
translated code is thrown away each time and the pieces have to be put in place again.
The last line says how many programs were the same, and how much kept code really ran.
"""
import argparse
import collections
from concurrent.futures import ProcessPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prove       # noqa: E402
import region      # noqa: E402


def load_translator(path):
    spec = importlib.util.spec_from_file_location('translator_check', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def play(runner, host, core, gdi, where, frames, env, loads=0):
    where.mkdir()
    state = where / 'state'
    more = [str(loads)] if loads else []
    result = subprocess.run([*runner, str(host), str(core), str(gdi), str(frames), str(state), *more], cwd=where,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=600, env={**os.environ, **env})
    if result.returncode:
        return f'stopped with {result.returncode}: {result.stderr.strip()[-200:]}', b''
    return result.stdout.splitlines()[-1], state.read_bytes()


def masked(translator, state):
    data = bytearray(state)
    for low, high in translator.OWN_ADDRESSES:
        data[low:high] = bytes(high - low)
    return bytes(data)


def count(path, letter):
    return sum(1 for line in open(path) if line.startswith(letter))


def check(seed, args, host):
    translator = load_translator(args.translator_check)
    libs = ['-E', f'LD_LIBRARY_PATH={args.libs}'] if args.libs else []
    plain = [*shlex.split(args.runner), *libs]
    counting = [args.qemu, '-plugin', None, *shlex.split(args.runner)[1:], *libs]
    out = collections.Counter()
    with tempfile.TemporaryDirectory(prefix='bird-kept-') as name:
        d = Path(name)
        gdi = translator.disc(d, seed, args.sh4_prefix, True)
        counting[2] = f'{args.jumps},out={d / "jumps"}'
        first, _ = play(counting, host, args.core, gdi, d / 'first', args.frames, {'BIRD_KEPT_RECORD': str(d / 'record')}, args.loads)
        if 'hash' not in first:
            return seed, f'first run: {first}', out
        pieces, covered, total, reasons = region.make(str(d / 'record'), '-', str(d / 'jumps'), everything=args.all, forget_faults=args.forget_faults)
        region.write_kept(str(d / 'all.kept'), pieces)
        proven = []
        for k, h in zip(prove.read_kept(str(d / 'all.kept')), json.loads(json.dumps(pieces))):
            try:
                prove.Piece(k, h, out).prove()
                proven.append(h)
            except prove.Refused as e:
                out['pieces refused by the prover'] += 1
                out[f'refused: {str(e).split(":")[-1].strip()[:50]}'] += 1
        region.write_kept(str(d / 'kept'), proven)
        out['pieces'] += len(proven)
        out['blocks in pieces'] += sum(len(p['members']) for p in proven)
        old, old_state = play(plain, host, args.core, gdi, d / 'old', args.frames, {}, args.loads)
        new, new_state = play(plain, host, args.core, gdi, d / 'new', args.frames,
                              {'BIRD_KEPT_USE': str(d / 'kept'), 'BIRD_KEPT_RECORD': str(d / 'record2')}, args.loads)
        if (d / 'record2').exists():
            out['times a piece was put in place'] += count(d / 'record2', 'I')
            out['times a piece was taken out'] += count(d / 'record2', 'K')
            out['accesses in kept code that went the slow way'] += count(d / 'record2', 'F')
            out['cache resets'] += count(d / 'record2', 'X')
        why = ''
        if 'hash' not in old or old != new:
            why = f'without: {old}, with kept code: {new}'
        else:
            a, b = masked(translator, old_state), masked(translator, new_state)
            if a != b:
                why = f'states differ at {next(i for i, (x, y) in enumerate(zip(a, b)) if x != y):#x}'
        if why and args.keep_failed:
            import shutil
            shutil.copytree(d, Path(args.keep_failed) / f'seed-{seed}', dirs_exist_ok=True)
    return seed, why, out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('core', type=Path)
    p.add_argument('flycast_source', type=Path)
    p.add_argument('--translator-check', type=Path, default=HERE.parent.parent / 'cloud' / 'check-flycast-translator.py')
    p.add_argument('--qemu', required=True, help='a qemu-aarch64 built with plugins')
    p.add_argument('--jumps', required=True, help='plugin/jumps.c, built')
    p.add_argument('--programs', type=int, default=40)
    p.add_argument('--first', type=int, default=1)
    p.add_argument('--frames', type=int, default=4)
    p.add_argument('--all', action='store_true')
    p.add_argument('--forget-faults', action='store_true',
                   help='make kept code also from blocks with an access that faulted, so that kept code meets hardware registers')
    p.add_argument('--loads', type=int, default=0,
                   help='load a saved position back this many times in the middle of every run (host-load.c)')
    p.add_argument('--sh4-prefix', default='sh4-linux-gnu-')
    p.add_argument('--cc', default='aarch64-linux-gnu-gcc')
    p.add_argument('--runner', default='qemu-aarch64 -L /usr/aarch64-linux-gnu')
    p.add_argument('--libs', help='folder with libraries the core needs besides the system\'s (an OpenGL ES stand-in)')
    p.add_argument('--keep-failed', help='folder that gets the files of programs that differ')
    p.add_argument('--jobs', type=int, default=os.cpu_count())
    args = p.parse_args()
    args.core = args.core.resolve()
    total = collections.Counter()
    with tempfile.TemporaryDirectory(prefix='bird-kept-host-') as name:
        host = Path(name) / 'host'
        source = HERE / 'host-load.c' if args.loads else args.translator_check.parent / 'flycast-translator-host.c'
        subprocess.run([args.cc, '-O2', '-I', str(args.flycast_source.resolve() / 'core/libretro-common/include'),
                        str(source), '-ldl', '-o', str(host)], check=True)
        # one process for each program: the solver's library can't be used from two threads
        seeds = range(args.first, args.first + args.programs)
        with ProcessPoolExecutor(args.jobs) as pool:
            results = list(pool.map(check, seeds, [args] * len(seeds), [host] * len(seeds)))
    bad = [r for r in results if r[1]]
    for seed, why, _ in bad:
        print(f'program {seed}: {why}')
    for _, _, out in results:
        total.update(out)
    for k, v in sorted(total.items()):
        print(f'  {v:8} {k}')
    print(f'{len(results) - len(bad)} of {len(results)} programs the same with kept code')
    raise SystemExit(bool(bad))


if __name__ == '__main__':
    main()
