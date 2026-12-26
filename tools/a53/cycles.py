#!/usr/bin/env python3
"""Where would a program lose cycles on our Cortex-A53? Reads what cycles.c wrote. Offline lab only.

    cycles.py build OUT.so [--headers DIR]       build the plugin (DIR holds qemu-plugin.h)
    cycles.py report OUT [--top N]               functions by predicted cycles, with their largest causes
    cycles.py show OUT FUNCTION [--least PCT]    one function's hot instructions, with what each one costs

A run between them, on any host:

    qemu-aarch64 -plugin cycles.so,out=OUT PROGRAM...

The start of a whole system, up to the first instruction that leads into /init:

    cycles.py start OUT --plugin SO --qemu QEMU --dtb DTB --image IMAGE --map System.map
                    [--at FUNCTION...] [--steps N] [--top N] [--order FILE]

QEMU is the emulated RG34XX-SP of tools/cloud/README.md, built with --enable-plugins. One core
does everything, also what other cores do beside the start on a handheld, and nothing waits for
a device. --steps lists the initcalls that take longest, --at when each function first ran. With --order (names
of functions, one a line) it counts as if they lay in this order in front of all others.

The numbers are estimates from the rules measured on handheld A. They rank causes and
candidates. A change counts once why.c has confirmed it on a unit.
"""
import argparse
import bisect
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

MHZ = 1416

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


def symbols(path):
    """[(address, name)] of a System.map's code, sorted, and {name: address} of everything in it."""
    code, every = {}, {}
    for line in Path(path).read_text().splitlines():
        address, kind, name = line.split()
        every.setdefault(name, int(address, 16))
        # A section's name stands before the function that begins there.
        if kind in 'tTwW' and code.get(int(address, 16), '_text') in ('_text', '_stext', '_sinittext'):
            code[int(address, 16)] = name
    return sorted(code.items()), every


def initcalls(image, names):
    """Addresses of the initcalls in the order Linux runs them, from the table in the Image."""
    text = names['_text']
    data = Path(image).read_bytes()
    found = []
    for at in range(names['__initcall_start'], names['__initcall_end'], 4):
        found.append(at + int.from_bytes(data[at - text:at - text + 4], 'little', signed=True))
    return found


def in_order(code, names, wanted):
    """Lines for map=: the wanted functions first, each section's others behind them."""
    lines, sizes = [], {a: b - a for (a, _), (b, _) in zip(code, code[1:])}
    rank = {name: n for n, name in reversed(list(enumerate(wanted)))}
    for low, high in (('_stext', '_etext'), ('_sinittext', '_einittext')):
        low, high = names[low], names[high]
        part = [(a, n) for a, n in code if low <= a < high]
        place = low
        for address, name in sorted(part, key=lambda f: (rank.get(f[1], len(rank)), f[0])):
            size = min(sizes.get(address, high - address), high - address)
            lines.append((address, address + size, place))
            place += size
    return ''.join(f'{a:x} {b:x} {c:x}\n' for a, b, c in sorted(lines))


def smallest_archive():
    """Linux only starts /init if an archive has one. It never runs."""
    data = b''
    for name, mode, body in (('init', 0o100755, b'#'), ('TRAILER!!!', 0, b'')):
        head = '070701' + ''.join(f'{n:08x}' for n in (0, mode, 0, 0, 1, 0, len(body), 0, 0, 0, 0, len(name) + 1, 0))
        data += head.encode() + name.encode() + b'\0'
        data += b'\0' * (-len(data) % 4) + body
        data += b'\0' * (-len(data) % 4)
    return gzip.compress(data)


def start(a):
    code, names = symbols(a.map)
    calls = initcalls(a.image, names) if a.steps else []
    at = [names[f] for f in a.at] + calls
    out = Path(a.out).resolve()
    options = [f'{Path(a.plugin).resolve()}', f'out={out}', f"stop={names['run_init_process']:x}"]
    if at:
        options.append('at=' + '+'.join(f'{x:x}' for x in dict.fromkeys(at)))
    for old in (f'{out}.json', f'{out}.lines'):
        Path(old).unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / 'archive').write_bytes(smallest_archive())
        with open(folder / 'card', 'wb') as card:
            card.truncate(64 << 20)
        if a.order:
            (folder / 'map').write_text(in_order(code, names, Path(a.order).read_text().split()))
            options.append(f"map={folder / 'map'}")
        run = subprocess.Popen([a.qemu, '-M', 'h700', '-m', '2G', '-icount', 'shift=0,sleep=off', '-display', 'none', '-monitor', 'none',
                                '-serial', 'null', '-plugin', ','.join(options),
                                '-drive', f"if=sd,index=0,format=raw,file={folder / 'card'}", '-kernel', a.image, '-dtb', a.dtb,
                                '-initrd', folder / 'archive', '-append', f'{a.append} maxcpus=1'], stdin=subprocess.DEVNULL)
        try:
            until = time.monotonic() + a.seconds
            while not Path(f'{out}.json').exists() or not Path(f'{out}.lines').exists():
                if run.poll() is not None or time.monotonic() > until:
                    sys.exit('Linux did not get as far as /init')
                time.sleep(0.1)
            time.sleep(1)
        finally:
            run.kill()
            run.wait()
    told(out, a.map, calls, a.top, a.steps)


def told(out, system_map, calls, top, most):
    """The report of a start: totals, functions, the slowest initcalls and when each of --at ran."""
    code, _ = symbols(system_map)
    where, name = [a for a, _ in code], dict(code)
    totals = json.loads(Path(f'{out}.json').read_text())
    ms = MHZ * 1000
    print(f"{totals['cycles'] / ms:.2f} ms for {totals['instructions'] / 1e6:.1f} million instructions on one core at {MHZ} MHz (estimate)")
    print(f"lines from memory: code {totals['code_far']:,} and {totals['code_next']:,} beside another, "
          f"data {totals['data_far']:,} and {totals['data_next']:,}")
    spent, runs, causes = Counter(), Counter(), defaultdict(Counter)
    low, high = where[0], where[-1]
    for line in Path(f'{out}.lines').read_text().splitlines():
        address, times, cycles, lost, cause = line.split()
        address = int(address, 16)
        function = name[where[bisect.bisect(where, address) - 1]] if low <= address <= high else 'before the kernel is mapped'
        spent[function] += int(cycles)
        runs[function] += int(times)
        causes[function][cause] += int(lost)
    for function, some in spent.most_common(top):
        largest = ', '.join(f'{c} {100 * n / some:.0f}%' for c, n in causes[function].most_common(3) if n > some / 50)
        print(f'{some / ms:7.2f} ms {runs[function] / 1000:7.0f}k  {function[:46]:46} {largest or "busy"}')
    ran = {address: cycle for address, cycle, _ in totals['steps'] if cycle}
    asked = sorted((cycle, address) for address, cycle in ran.items() if address not in set(calls))
    for cycle, address in asked:
        print(f'{cycle / ms:7.2f} ms  {name.get(address, hex(address))} first ran')
    order = [address for address in calls if address in ran]
    took = [(ran[b] - ran[a], a) for a, b in zip(order, order[1:])]
    for cycles, address in sorted(took, reverse=True)[:most]:
        print(f'{cycles / ms:7.2f} ms  initcall {name.get(address, hex(address))}, at {ran[address] / ms:.2f}')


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
    one = commands.add_parser('start')
    one.add_argument('out')
    for name in ('plugin', 'qemu', 'dtb', 'image', 'map'):
        one.add_argument(f'--{name}', required=True)
    one.add_argument('--at', nargs='*', default=[])
    one.add_argument('--steps', type=int, default=0)
    one.add_argument('--top', type=int, default=40)
    one.add_argument('--order')
    one.add_argument('--seconds', type=int, default=170)
    one.add_argument('--append', default='quiet fbcon=map:1 vt.global_cursor_default=0 pty.legacy_count=0 8250.nr_uarts=2')
    a = parser.parse_args()
    if a.command == 'build':
        build(a.out, a.headers)
    elif a.command == 'report':
        report(a.out, a.top)
    elif a.command == 'start':
        start(a)
    else:
        show(a.out, a.function, a.least)


if __name__ == '__main__':
    main()
