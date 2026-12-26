#!/usr/bin/env python3
"""gpu_reads.py counts reads of the graphics chip's memory and nothing else. With QEMU's plugin
header, an AArch64 compiler and an emulator, gpu-reads.c counts those of a real program.

QEMU_PLUGIN_HEADERS names the folder with qemu-plugin.h, QEMU_AARCH64 the emulator."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools/a53'))
import gpu_reads  # noqa: E402

# A buffer as the stand-in makes it, 1000 words written, 250 read back, and as many reads of the stack.
PROGRAM = """
#define _GNU_SOURCE
#include <sys/mman.h>
#include <unistd.h>
int main(void) {
    int f = memfd_create("shim", 0);
    if (ftruncate(f, 65536)) return 1;
    volatile unsigned *gpu = mmap(0, 65536, 3, MAP_SHARED, f, 0), here = 0;
    for (int i = 0; i < 1000; i++) gpu[i * 16] = i;
    for (int i = 0; i < 250; i++) here += gpu[i * 16];
    return 0;
}
"""


def report(*arguments):
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        gpu_reads.report(*arguments)
    return text.getvalue().splitlines()


def main():
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / 'run'
        maps = ('10000-20000 r-xp 00001000 00:00 1 /nowhere/driver.so\n50000-60000 rw-p 00000000 00:00 0 [stack]\n'
                '80000-90000 rw-s 00000000 00:01 7 /memfd:shim (deleted)\n')
        for name, text in (('run', '10010 80 40\n10010 50 900\n10020 81 8\n99999 80 2\n10020 70 5\n'), ('start', '10010 80 10\n')):
            (Path(folder) / name).write_text(text)
            (Path(folder) / f'{name}.maps').write_text(maps)
        assert gpu_reads.reads(str(out)) == {('/nowhere/driver.so', 0x1010): 40, ('/nowhere/driver.so', 0x1020): 8, ('?', 0x99999): 2}
        said = report(str(out), str(Path(folder) / 'start'), 10, 5)
        assert said[0] == '4.00 reads of graphics memory a draw', said
        assert said[1].split() == ['3.00', 'driver.so', '0x1010'], said
        print('ok - only reads of the chip\'s memory count, by instruction')

        # The prices against every driver change that was measured on a handheld ("fitted": the prices were made from it).
        rows = [json.loads(line) for line in (ROOT / 'tools/a53/predictions.jsonl').read_text().splitlines()]
        rows = [row for row in rows if row.get('model') == 'draw']
        for row in rows:
            before, after = (gpu_reads.price(row['driver'], *row[when]) for when in ('before', 'after'))
            assert abs(100 * (after / before - 1) - row['predicted']) < 0.06, row
        done = [row for row in rows if 'measured' in row]
        fitted = [abs(row['measured'] - row['predicted']) for row in done if row.get('fitted')]
        foretold = [abs(row['measured'] - row['predicted']) for row in done if not row.get('fitted') and not row.get('missed')]
        assert len(fitted) >= 8 and max(fitted) < 3, fitted
        assert max(foretold) < 6 and all(row['measured'] * row['predicted'] > 0 for row in done), foretold
        assert all(len(row['missed']) > 20 for row in done if 'missed' in row)   # a miss stays in the list, with what was not priced
        print(f'ok - driver changes on a handheld: {len(fitted)} the prices were made from, at most {max(fitted):.1f} points off, '
              f'{len(foretold)} foretold, at most {max(foretold):.1f}')

        compiler = shutil.which('aarch64-linux-gnu-gcc')
        emulator = os.environ.get('QEMU_AARCH64') or shutil.which('qemu-aarch64')
        headers = os.environ.get('QEMU_PLUGIN_HEADERS')
        if not (compiler and emulator and headers):
            print('skip - the plugin itself: needs QEMU_PLUGIN_HEADERS, aarch64-linux-gnu-gcc and qemu-aarch64')
            return
        (Path(folder) / 'p.c').write_text(PROGRAM)
        subprocess.run([compiler, '-O2', '-static', f'{folder}/p.c', '-o', f'{folder}/p'], check=True)
        gpu_reads.build(f'{folder}/plugin.so', headers.split(':'))
        subprocess.run([emulator, '-plugin', f'{folder}/plugin.so,out={folder}/real', f'{folder}/p'], check=True)
        said = report(f'{folder}/real', None, 1, 5)
        assert said[0] == '250.00 reads of graphics memory', said
        assert 'main+' in said[1], said
        print('ok - a program\'s reads of such a buffer are all found')


if __name__ == '__main__':
    main()
