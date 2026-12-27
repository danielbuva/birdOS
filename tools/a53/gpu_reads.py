#!/usr/bin/env python3
"""Where does a graphics driver read back from the graphics chip's memory? Offline lab only.

    gpu_reads.py build OUT.so [--headers DIR]                     build the plugin (DIR holds qemu-plugin.h)
    gpu_reads.py report OUT [--less OUT0] [--per N] [--top N]     the reads by instruction, per draw with --per DRAWS
    gpu_reads.py price gl|vk INSTRUCTIONS READS [INSTRUCTIONS READS]    a draw's processor time, and what a change does to it

Runs, on any host, with Mesa's stand-in for the chip (libpanfrost_noop_drm_shim.so):

    qemu-aarch64 -plugin gpu-reads.so,out=OUT -E LD_PRELOAD=SHIM PROGRAM...

--less takes away a run that only starts and stops. Memory that is mapped uncached costs a trip to
RAM for each read, however few instructions it takes: nothing else here sees it.

LOOK AT THE DRIVER'S FLAGS FIRST. Mesa 24.0.9 maps everything uncached. Newer Mesa on our kernel caches
its own buffers (PAN_KMOD_BO_FLAG_WB_MMAP), but not with the stand-in, which claims an older kernel.
Reads of such buffers are listed and cost nothing: give 0 for them.
"""
import argparse
import bisect
from collections import Counter
from pathlib import Path
import shutil
import subprocess

from cycles import functions, segments, tool

BUFFERS = '/memfd:shim'   # what the stand-in calls the chip's memory
# Measured on B at 1416 MHz, small draws: ns for an instruction of the whole program, with its ordinary waits,
# in Mesa 24.0.9's OpenGL ES and in the Vulkan driver of 26.3.3, and for an uncached read of up to 16 bytes.
INSTRUCTION, READ = {'gl': 1.5, 'vk': 1.1}, 250


def mapped(out):
    """Every named range of the run: (start, end, file offset, name)."""
    parts = []
    for line in Path(f'{out}.maps').read_text().splitlines():
        field = line.split(maxsplit=5)
        if len(field) == 6:
            low, high = (int(x, 16) for x in field[0].split('-'))
            parts.append((low, high, int(field[2], 16), field[5]))
    return sorted(parts)


def reads(out):
    """Reads of the chip's memory by (file, address in it)."""
    parts = mapped(out)
    starts = [p[0] for p in parts]
    inside, count = {}, Counter()

    def part(address):
        i = bisect.bisect_right(starts, address) - 1
        return parts[i] if i >= 0 and address < parts[i][1] else None

    for line in Path(out).read_text().splitlines():
        at, page, n = line.split()
        buffer = part(int(page, 16) << 12)
        if not buffer or not buffer[3].startswith(BUFFERS):
            continue
        address, code = int(at, 16), part(int(at, 16))
        if not code or not code[3].startswith('/'):
            count['?', address] += int(n)
            continue
        offset = address - code[0] + code[2]
        if code[3] not in inside:
            inside[code[3]] = segments(code[3]) if Path(code[3]).is_file() else []
        found = next((o for o in inside[code[3]] if o[0] <= offset < o[0] + o[1]), None)
        count[code[3], offset - found[0] + found[2] if found else offset] += int(n)
    return count


def report(out, less, per, top):
    count = reads(out)
    if less:
        count.subtract(reads(less))
    unit = ' a draw' if per != 1 else ''
    print(f'{sum(count.values()) / per:.2f} reads of graphics memory{unit}')
    names = {}
    for (path, address), n in count.most_common(top):
        if n <= 0:
            break
        if path not in names:
            names[path] = functions(path) if path != '?' else []
        i = bisect.bisect_right([a for a, _ in names[path]], address) - 1
        where = f'{names[path][i][1]}+{address - names[path][i][0]:#x}' if i >= 0 else f'{address:#x}'
        line = ''
        if path != '?' and shutil.which(tool('addr2line')):
            said = subprocess.run([tool('addr2line'), '-e', path, hex(address)], capture_output=True, text=True).stdout.split()
            line = said[0] if said and not said[0].startswith('??') else ''
        print(f'{n / per:9.2f}  {Path(path).name}  {where}  {line}'.rstrip())


def price(driver, instructions, reads_):
    """Microseconds of processor time for a draw."""
    return (INSTRUCTION[driver] * instructions + READ * reads_) / 1000


def build(out, headers):
    flags = subprocess.run(['pkg-config', '--cflags', '--libs', 'glib-2.0'], check=True, capture_output=True, text=True).stdout.split()
    subprocess.run([shutil.which('cc') or 'gcc', '-O2', '-Wall', '-Wextra', '-Werror', '-shared', '-fPIC', *(f'-I{h}' for h in headers),
                    str(Path(__file__).with_name('gpu-reads.c')), '-o', out, *flags], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('build')
    one.add_argument('out')
    one.add_argument('--headers', action='append', default=[])
    one = commands.add_parser('report')
    one.add_argument('out')
    one.add_argument('--less')
    one.add_argument('--per', type=float, default=1)
    one.add_argument('--top', type=int, default=15)
    one = commands.add_parser('price')
    one.add_argument('driver', choices=INSTRUCTION)
    one.add_argument('counts', type=float, nargs='+', metavar='INSTRUCTIONS READS')
    a = parser.parse_args()
    if a.command == 'build':
        build(a.out, a.headers)
    elif a.command == 'price':
        if len(a.counts) not in (2, 4):
            parser.error('one or two pairs of INSTRUCTIONS READS')
        cost = [price(a.driver, *a.counts[i:i + 2]) for i in range(0, len(a.counts), 2)]
        print(' to '.join(f'{c:.2f} us' for c in cost) + ' a draw' + (f', {100 * (cost[1] / cost[0] - 1):+.1f}%' if cost[1:] else ''))
    else:
        report(a.out, a.less, a.per, a.top)


if __name__ == '__main__':
    main()
