#!/usr/bin/env python3
"""Where would a program lose cycles on our Cortex-A53? Reads what cycles.c wrote. Offline lab only.

    cycles.py build OUT.so [--headers DIR]       build the plugin (DIR holds qemu-plugin.h)
    cycles.py report OUT [--top N]               functions by predicted cycles, with their largest causes
    cycles.py show OUT FUNCTION [--least PCT]    one function's hot instructions, with what each one costs

A run between them, on any host:

    qemu-aarch64 -plugin cycles.so,out=OUT PROGRAM...

The numbers are estimates from the rules measured on handheld A. They rank causes and
candidates. A change counts once why.c has confirmed it on a unit.
"""
import argparse
import bisect
import json
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ADVICE = {
    'taken_branch': 'a taken branch: let the usual path fall through, or align the target to 8 bytes',
    'wrong_guess': 'the branch is hard to guess',
    'interlock': 'waits for a result: put other work between',
    'address': 'an address that was only just computed: compute it earlier',
    'simd': 'waits for a vector or float result',
    'load_miss': 'the data is not in the cache',
    'port': 'one load or store a cycle, ldp x,x takes two',
    'unit': 'no partner fits: only one such instruction a cycle',
    'icache': 'the code is not in the cache',
    '-': '',
}


def tool(name):
    return next((t for t in (f'aarch64-linux-gnu-{name}', name, f'llvm-{name}') if shutil.which(t)), name)


def files(out):
    """Executable parts of every file the run had mapped: (start, end, file offset, path)."""
    parts = []
    for line in Path(f'{out}.maps').read_text().splitlines():
        field = line.split(maxsplit=5)
        if len(field) == 6 and field[5].startswith('/'):
            low, high = (int(x, 16) for x in field[0].split('-'))
            parts.append((low, high, int(field[2], 16), field[5]))
    return sorted(parts)


def segments(path):
    """The loaded segments of an ELF file: (file offset, size, address)."""
    data = Path(path).read_bytes()
    if data[:5] != b'\x7fELF\x02':
        return []
    at, size, count = int.from_bytes(data[32:40], 'little'), int.from_bytes(data[54:56], 'little'), int.from_bytes(data[56:58], 'little')
    found = []
    for n in range(count):
        head = data[at + n * size:at + (n + 1) * size]
        if int.from_bytes(head[:4], 'little') == 1:
            found.append(tuple(int.from_bytes(head[k:k + 8], 'little') for k in (8, 32, 16)))
    return found


def functions(path):
    names = []
    for line in subprocess.run([tool('nm'), '-n', '-C', path], capture_output=True, text=True).stdout.splitlines():
        field = line.split(maxsplit=2)
        if len(field) == 3 and field[1] in 'tTwWiV' and not field[2].startswith('$'):
            names.append((int(field[0], 16), field[2]))
    return names


def read(out):
    """{path: {address in the file: (runs, cycles, lost, cause)}}"""
    parts, known, found = files(out), {}, defaultdict(dict)
    starts = [p[0] for p in parts]
    for line in Path(f'{out}.lines').read_text().splitlines():
        address, runs, cycles, lost, cause = line.split()
        address = int(address, 16)
        n = bisect.bisect(starts, address) - 1
        if n < 0 or address >= parts[n][1]:
            continue
        low, _, offset, path = parts[n]
        if path not in known:
            known[path] = segments(path)
        at = address - low + offset
        for where, size, virtual in known[path]:
            if where <= at < where + size:
                # Two lines for one address: an emulator wrote new code over old
                before = found[path].get(at - where + virtual, (0, 0, 0, cause))
                found[path][at - where + virtual] = (before[0] + int(runs), before[1] + int(cycles), before[2] + int(lost),
                                                     cause if int(lost) >= before[2] else before[3])
                break
    return found


def report(out, top):
    totals = json.loads(Path(f'{out}.json').read_text())
    cycles = totals['cycles']
    print(f"{cycles:,} cycles for {totals['instructions']:,} instructions (estimate)")
    rows = []
    for path, lines in read(out).items():
        names = functions(path)
        starts = [a for a, _ in names]
        spent, causes = Counter(), defaultdict(Counter)
        for address, (_, some, lost, cause) in lines.items():
            n = bisect.bisect(starts, address) - 1
            name = names[n][1] if n >= 0 else '?'
            spent[name] += some
            causes[name][cause] += lost
        rows += [(some, name, Path(path).name, causes[name]) for name, some in spent.items()]
    for some, name, path, cause in sorted(rows, key=lambda r: -r[0])[:top]:
        most = ', '.join(f'{c} {100 * n / some:.0f}%' for c, n in cause.most_common(3) if n > some / 50)
        print(f'{100 * some / cycles:5.1f}%  {name[:60]:60} {path}: {most or "busy"}')


def show(out, function, least):
    for path, lines in read(out).items():
        names = functions(path)
        for n, (start, name) in enumerate(names):
            if name != function and not name.startswith(function + '('):
                continue
            end = names[n + 1][0] if n + 1 < len(names) else max(lines, default=start) + 4
            inside = {a: v for a, v in lines.items() if start <= a < end}
            if not inside:
                continue
            total = sum(v[1] for v in inside.values()) or 1
            most = max(v[0] for v in inside.values())
            print(f'{name} in {Path(path).name}: {total:,} cycles (estimate)\n   runs  cycles each')
            text = subprocess.run([tool('objdump'), '-d', '--no-show-raw-insn', f'--start-address={start}', f'--stop-address={end}', path],
                                  capture_output=True, text=True).stdout
            hidden = False
            for line in text.splitlines():
                head, _, rest = line.partition(':')
                try:
                    address = int(head, 16)
                except ValueError:
                    continue
                runs, cycles, lost, cause = inside.get(address, (0, 0, 0, '-'))
                if not runs or 100 * runs < least * most:
                    if not hidden:
                        print('    ...')
                    hidden = True
                    continue
                hidden = False
                code = rest.split('//')[0].strip().replace('\t', ' ')
                note = f'  <- {ADVICE[cause]}' if lost > runs / 4 else ''
                print(f'{100 * runs / most:6.1f}% {cycles / runs:6.2f}  {address:x}: {code}{note}')
            return
    sys.exit(f'{function} did not run')


def build(out, headers):
    flags = subprocess.run(['pkg-config', '--cflags', '--libs', 'glib-2.0'], check=True, capture_output=True, text=True).stdout.split()
    subprocess.run([shutil.which('cc') or 'gcc', '-O3', '-Wall', '-Wextra', '-Werror', '-shared', '-fPIC', *(f'-I{h}' for h in headers),
                    str(Path(__file__).with_name('cycles.c')), '-o', out, *flags], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('build')
    one.add_argument('out')
    one.add_argument('--headers', action='append', default=[])
    one = commands.add_parser('report')
    one.add_argument('out')
    one.add_argument('--top', type=int, default=15)
    one = commands.add_parser('show')
    one.add_argument('out')
    one.add_argument('function')
    one.add_argument('--least', type=float, default=5)
    a = parser.parse_args()
    if a.command == 'build':
        build(a.out, a.headers)
    elif a.command == 'report':
        report(a.out, a.top)
    else:
        show(a.out, a.function, a.least)


if __name__ == '__main__':
    main()
