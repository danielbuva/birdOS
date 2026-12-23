#!/usr/bin/env python3
"""Review-only host check for the generated init's final no-op log cleanup.

Supply a generated early shell (not the upstream template) and BusyBox.
Runs only against temporary synthetic directories, never an actual root/card.
"""
import argparse
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time


def branches(shell):
    block = shell.split('# stop output redirection\n', 1)[1].split('\n# switch to new sysroot', 1)[0]
    old = block[block.index('if [ -s /sysroot/dev/init.log ]'):].replace('/sysroot/', 'sysroot/')
    anchor = 'else\n  rm -f sysroot/dev/init.log sysroot/storage/init.log\nfi'
    assert old.count(anchor) == 1, 'generated clean-log contract changed'
    new = old.replace(anchor, '''elif [ -z "${TEE_PID:-}" ] && [ -d sysroot/dev ] && [ ! -L sysroot/dev ] &&
     [ -r sysroot/dev ] && [ -x sysroot/dev ] &&
     [ -d sysroot/storage ] && [ ! -L sysroot/storage ] &&
     [ -r sysroot/storage ] && [ -x sysroot/storage ] &&
     [ ! -e sysroot/dev/init.log ] && [ ! -L sysroot/dev/init.log ] &&
     [ ! -e sysroot/storage/init.log ] && [ ! -L sysroot/storage/init.log ]; then
  :
''' + anchor)
    return old, new


CASES = ('absent', 'empty-source', 'old-destination', 'nonempty-source',
         'source-link', 'dest-link', 'both-links', 'missing-parent',
         'non-dir-parent', 'symlink-parent', 'tee-owned', 'both-empty',
         'nonempty-source-dest', 'dest-dir')


def prepare(p, case):
    d, s = p / 'sysroot/dev', p / 'sysroot/storage'
    d.mkdir(parents=True)
    s.mkdir()
    a, b = d / 'init.log', s / 'init.log'
    if case in ('empty-source', 'both-empty'):
        a.touch()
    if case in ('nonempty-source', 'nonempty-source-dest'):
        a.write_text('old diagnostic\n')
    if case in ('old-destination', 'nonempty-source-dest'):
        b.write_text('prior diagnostic\n')
    if case == 'both-empty':
        b.touch()
    if case in ('source-link', 'both-links'):
        a.symlink_to('missing')
    if case in ('dest-link', 'both-links'):
        b.symlink_to('missing')
    if case == 'missing-parent':
        s.rmdir()
    if case == 'non-dir-parent':
        s.rmdir()
        s.write_text('file\n')
    if case == 'symlink-parent':
        s.rmdir()
        (p / 'other').mkdir()
        (p / 'other/init.log').write_text('prior diagnostic\n')
        s.symlink_to('../other')
    if case == 'dest-dir':
        b.mkdir()


def inventory(p):
    out = {}
    for x in sorted((*((p / 'sysroot').rglob('*')), *((p / 'other').rglob('*')))):
        if x.is_symlink():
            value = ('link', os.readlink(x))
        elif x.is_dir():
            value = ('dir',)
        else:
            value = ('file', x.read_bytes())
        out[str(x.relative_to(p))] = value
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('shell', type=Path)
    parser.add_argument('busybox', type=Path)
    parser.add_argument('--measure', action='store_true', help='matched warm host intervals only')
    args = parser.parse_args()
    busybox = args.busybox.resolve()
    old, new = branches(args.shell.read_text())
    for case in CASES:
        outcomes = []
        for branch in (old, new):
            with tempfile.TemporaryDirectory(prefix='bird-clean-log-') as directory:
                p = Path(directory)
                prepare(p, case)
                script = ('rm() { echo rm >>calls; "$B" rm "$@"; }; '
                          'mv() { echo mv >>calls; "$B" mv "$@"; };\n' + branch)
                result = subprocess.run([busybox, 'ash', '-c', script], cwd=p,
                                        env={'B': str(busybox), 'TEE_PID': '999' if case == 'tee-owned' else ''},
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
                calls = (p / 'calls').read_text().splitlines() if (p / 'calls').exists() else []
                outcomes.append((result.returncode, result.stdout, result.stderr, inventory(p), calls))
        assert outcomes[0][:4] == outcomes[1][:4], case
        assert outcomes[1][-1] == ([] if case == 'absent' else outcomes[0][-1]), case
        print(case, outcomes[0][-1], outcomes[1][-1])
    if args.measure:
        with tempfile.TemporaryDirectory(prefix='bird-clean-log-time-') as directory:
            p = Path(directory)
            prepare(p, 'absent')
            (p / 'bin').mkdir()
            (p / 'bin/rm').symlink_to(busybox)
            env = {'PATH': str(p / 'bin') + ':/usr/bin:/bin', 'TEE_PID': ''}
            results = [[], []]
            for repeat in range(8):
                for idx in (repeat % 2, 1 - repeat % 2):
                    body = (old, new)[idx]
                    cmd = 'n=0; while [ "$n" -lt 300 ]; do\n' + body + '\nn=$((n+1)); done\n'
                    start = time.monotonic_ns()
                    subprocess.run([busybox, 'ash', '-c', cmd], cwd=p, env=env,
                                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    results[idx].append((time.monotonic_ns() - start) / 300 / 1000)
            for label, samples in zip(('old', 'candidate'), results):
                print(label, 'warm host us/iteration', [round(x, 1) for x in samples],
                      'median', round(statistics.median(samples), 1))


if __name__ == '__main__':
    main()
