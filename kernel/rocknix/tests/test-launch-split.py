#!/usr/bin/env python3
"""Synthetic steps.c and firsts.py output. No handheld data."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

reader = Path(__file__).resolve().parents[3] / 'tools/a53/gaming-trial/opening/split.py'
start = """0.00 12 retroarch execve "/usr/bin/retroarch" = 0 took 0.23 | costs
1.00 12 retroarch openat "/roms/missing" = -2 took 0.05
2.00 12 retroarch ioctl 9 d 0xb0 = 0 took 0.03
3.00 12 retroarch openat "/roms/test" = 4 took 0.20
4.00 12 retroarch ioctl 9 d 0xa2 = 0 took 0.05
5.00 12 retroarch ioctl 9 d 0xbc = 0 took 0.05 | costs
6.00 12 retroarch ioctl 9 d 0xb0 = -16 took 0.02 | costs
7.00 21 retroarch ioctl 9 d 0xb0 = 0 took 0.30
8.00 12 retroarch pread64 0x4 123 456 = 456 took 1.00
3.00 18 other thread read 0x3 123 456 = 456 took 6.20
"""
end = """10.00 12 retroarch ioctl 9 d 0xb0 = 0 took 0.05 | costs
11.00 12 retroarch connect "/pipewire-0" = 0 took 0.05
"""
def run(folder, trace):
    (folder / 'steps-test.txt').write_text(trace)
    return subprocess.check_output([sys.executable, '-B', str(reader), str(folder)], text=True)

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    out = run(folder, start + end)
    assert 'accepted flip request at 10.00 ms' in out, out
    span = next(x for x in out.splitlines() if 'first open under roms' in x)
    assert span.split()[4:] == ['7', 'ms', 'in', 'read', 'calls', '1'], span
    assert 'socket connected' not in out
    assert 'no confirmed' in run(folder, start)
    assert 'no confirmed' in run(folder, (start + end).replace('= 0 took 0.23', '= -2 took 0.23'))
    assert 'no confirmed' in run(folder, start + '9.50 12 other execve "/other" = 0 took 0.1\n' + end)

    def trial(**kw):
        return dict(way='cold', trace=False, **kw)
    rows = [{}, trial(asleep='state: RUNNING', picture=12, sound=3),
            trial(asleep='closed', picture=18, sound=21), trial(asleep='', sound=8),
            trial(error='timeout')]
    (folder / 'split-test.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in rows))
    out = run(folder, start + end)
    assert 'picture 15 (2/3)' in out and 'PCM 21 (1/1)' in out and 'errors=1' in out, out
print('ok - launch split, thread, flip result, missing events and PCM baseline')
