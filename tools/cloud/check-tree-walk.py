#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Does Linux unpack a device tree as before with tools/system/tree-once.patch?

check-tree-walk.py KERNEL_TREE TREE.dtb... [--rounds=3000]

KERNEL_TREE is Linux's source with the patch. Both versions are built for this computer and unpack each tree as it is, with
nodes and properties taken out, and damaged, once more under a sanitizer. The unpacked trees must be the same to the last
pointer, and a tree that was refused must be refused."""
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATCH = HERE.parent / 'system/tree-once.patch'


def part(source, name):
    first, end = source.index('static void *unflatten_dt_alloc('), source.index('/**\n * __unflatten_device_tree')
    return (f'#include "tree-walk.h"\n{source[first:end]}\nint {name}_nodes(const void *blob, void *mem, '
            'struct device_node *dad, struct device_node **out)\n{\n\treturn unflatten_dt_nodes(blob, mem, dad, out);\n}\n')


def main():
    rounds = next((a.split('=')[1] for a in sys.argv if a.startswith('--rounds=')), '3000')
    tree, *trees = [a for a in sys.argv[1:] if not a.startswith('--')]
    tree = Path(tree).resolve()
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        (work / 'drivers/of').mkdir(parents=True)
        fdt = work / 'drivers/of/fdt.c'
        fdt.write_text((tree / 'drivers/of/fdt.c').read_text())
        (work / 'new.c').write_text(part(fdt.read_text(), 'new'))
        subprocess.run(['patch', '-s', '-R', '-p1', '--fuzz=0', '-i', PATCH], cwd=work, check=True)
        (work / 'old.c').write_text(part(fdt.read_text(), 'old'))
        lib = tree / 'scripts/dtc/libfdt'
        sources = [HERE / 'tree-walk.c', work / 'old.c', work / 'new.c', *(lib / f'fdt{n}.c' for n in ('', '_ro', '_wip'))]
        runs = []
        for name, flags, times in (('plain', [], rounds), ('checked', ['-fsanitize=address'], str(int(rounds) // 5 + 1))):
            subprocess.run(['cc', '-O1', '-g', '-w', *flags, '-include', 'stdint.h', f'-I{HERE}', f'-I{lib}', '-o', work / name, *sources], check=True)
            runs.append([work / name, times, '1', *trees])
        with ThreadPoolExecutor(2) as pool:
            done = list(pool.map(lambda run: subprocess.run(run, capture_output=True, text=True), runs))
    for run in done:
        print(run.stdout + run.stderr[-3000:], end='')
    sys.exit(any(run.returncode for run in done))


if __name__ == '__main__':
    main()
