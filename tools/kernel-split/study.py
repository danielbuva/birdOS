#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inventory for one linked Linux Image. See docs/KERNEL_SPLIT.md."""
from bisect import bisect_right
from collections import Counter, defaultdict, deque
import gzip
import hashlib
from pathlib import Path
import re
import struct
import sys

BASE = 0xffff800080000000
# Half-open Image offsets for cost experiments only. No ownership implied.
CUTS = {
    'dot': [(0x13b060, 0x1b6b00), (0x3914a0, 0x39d720), (0x3cd6a0, 0x3e86b0),
            (0x691b50, 0x6a2200), (0x715c90, 0x71e000), (0x8d6f80, 0x8eadf0),
            (0x986400, 0x9deda0)],
    'config': [(0xa4fe88, 0xa5918b)],
    'hid': [(0x76cf10, 0x777180)],
    'qrtr': [(0x9ec8d0, 0x9f01a0)],
    'diag': [(0x976ff0, 0x979930)],
    'ext4': [(0x3331a0, 0x3914a0), (0x39d720, 0x3a9840)],
    'squash': [(0x3a9840, 0x3b0b20)],
    'overlay': [(0x3e86b0, 0x3fe670)],
}


def inputs(folder):
    image, table, config = [(folder / name).read_bytes() for name in ('Image', 'System.map', 'config')]
    if (hashlib.sha256(image).hexdigest() != 'c011443be440194bd101b752277eed0d0284ddbf5bfed2bcbbc7e5517ff40e97'
            or hashlib.sha256(table).hexdigest() != 'c430ed224bbba6dac4676f6523d03e1e4f4f28185019be692221a144a2084712'):
        raise ValueError('requires kernel-rng Image and System.map')
    assert gzip.decompress(image[image.index(b'IKCFG_ST')+8:image.index(b'IKCFG_ED')]) == config
    symbols, aliases = {}, defaultdict(list)
    for line in table.decode().splitlines():
        addr, kind, name = line.split()
        off = int(addr, 16) - BASE
        if off >= 0 and kind != 'A':
            symbols[name] = off
            aliases[off].append(name)
    return image, symbols, aliases


def signed(n, bits):
    sign = 1 << (bits - 1)
    return ((n & (2*sign - 1)) ^ sign) - sign


def decode(image, start, end):
    """A64 immediate references, plus inferred uses of recent ADRP bases."""
    pages = {}
    for pc in range(start, end, 4):
        w, = struct.unpack_from('<I', image, pc)
        rd, rn = w & 31, w >> 5 & 31
        if w & 0x7c000000 == 0x14000000:
            yield pc, pc + signed(w, 26)*4, 'P.BL' if w >> 31 else 'P.B'
        elif w & 0xff000010 == 0x54000000 or w & 0x7e000000 == 0x34000000:
            yield pc, pc + signed(w >> 5, 19)*4, 'P.cond'
        elif w & 0x7e000000 == 0x36000000:
            yield pc, pc + signed(w >> 5, 14)*4, 'P.bit'
        elif w & 0x3b000000 == 0x18000000:
            yield pc, pc + signed(w >> 5, 19)*4, 'P.literal'
        elif w & 0x1f000000 == 0x10000000:
            imm = signed(((w >> 5) & 0x7ffff)*4 + (w >> 29 & 3), 21)
            if w >> 31:
                pages[rd] = (pc, (pc & -4096) + imm*4096)
            else:
                yield pc, pc + imm, 'P.ADR'
        elif w & 0xfffffc1f in (0xd61f0000, 0xd63f0000):
            yield pc, -1, 'A.indirect'
        elif rn in pages and pc - pages[rn][0] <= 48:
            offset = w >> 10 & 4095
            if w & 0xffc00000 == 0x91000000:
                yield pc, pages[rn][1] + offset, 'A.page+add'
            elif w & 0x3f000000 == 0x39000000:
                yield pc, pages[rn][1] + (offset << (w >> 30)), 'A.page+mem'


def tables(image, sym):
    # arm64 PREL32 is relative to each field, including the second.
    for name, lo, hi, stride, fields in [
        ('init', '__initcall_start', '__con_initcall_end', 4, ['slot']),
        ('alt', '__alt_instructions', '__alt_instructions_end', 12, ['patch', 'replacement']),
        ('ex', '__start___ex_table', '__stop___ex_table', 12, ['fault', 'fixup']),
        ('jump', '__start___jump_table', '__stop___jump_table', 16, ['site', 'branch', 'key']),
        ('bug', '__start___bug_table', '__stop___bug_table', 12, ['trap', 'file']),
        ('export', '__start___ksymtab', '__stop___ksymtab_gpl', 12, ['symbol', 'name', 'namespace'])
    ]:
        assert (sym[hi] - sym[lo]) % stride == 0
        for p in range(sym[lo], sym[hi], stride):
            for j, field in enumerate(fields):
                addr = p + j*4
                key = field == 'key'
                delta, = struct.unpack_from('<q' if key else '<i', image, addr)
                dest = addr + (delta & ~3 if key else delta)
                assert 0 <= dest < sym['_end'], (field, hex(addr), hex(dest))
                yield addr, dest, 'P.' + name + '.' + field


def closure(edges, seeds):
    parents = {s: None for s in seeds}
    queue = deque(seeds)
    while queue:
        node = queue.popleft()
        for other in sorted(edges.get(node, ())):
            if other not in parents:
                parents[other] = node
                queue.append(other)
    return parents


def analyse(folder, out, traces):
    image, sym, names = inputs(folder)
    out.mkdir(exist_ok=True)
    limit = sym['_end']
    # The string pool after kallsyms has no intervening map labels.
    names[sym['kallsyms_seqs_of_names'] + 3 * struct.unpack_from('<I', image, sym['kallsyms_num_syms'])[0]].append('[pool]')
    points = sorted(a for a in names if a < limit)
    stop = dict(zip(points, points[1:] + [limit]))
    owner = lambda a: points[bisect_right(points, a) - 1]
    code = [(0, 8), (sym['_stext'], sym['_etext']), (sym['__idmap_text_start'], sym['__idmap_text_end']),
            (sym['_sinittext'], sym['__exittext_end'])]
    def kind(a):
        if any(lo <= a < hi for lo, hi in code):
            return 'text'
        return 'data' if a < len(image) else 'zero'
    def group(a):
        return next((key for key, spans in CUTS.items() if any(lo <= a < hi for lo, hi in spans)), '-')

    # One witness per interval pair and edge kind. Report all indirect sites separately.
    graph = defaultdict(set)
    edges, indirect, hits = {}, {}, defaultdict(set)
    def link(src, dst, label):
        if dst == -1:
            indirect[src] = set()
        if not 0 <= dst < limit:
            return
        a, b = owner(src), owner(dst)
        if a != b or label.startswith(('P.init', 'P.alt', 'P.jump', 'P.ex', 'P.bug', 'T.dispatch')):
            # Preserve individual records even where the whole table has just one label.
            record = src if label.startswith(('P.init', 'P.alt', 'P.jump', 'P.ex', 'P.bug')) else 0
            edges.setdefault((a, b, label, record), (src, dst))
            graph[a].add(b)

    for lo, hi in code:
        for row in decode(image, lo, hi):
            link(*row)
    for row in tables(image, sym):
        link(*row)
    for off in range(0, len(image)-7, 8):
        addr, = struct.unpack_from('<Q', image, off)
        if BASE <= addr < BASE+limit:
            link(off, addr-BASE, 'A.pointer')
    print('static', len(edges), 'indirect sites', len(indirect), flush=True)
    insns, pages = set(), set()
    for trace in traces:
        local = set()
        with trace.open() as stream:
            for line in stream:
                event, x, y = line.split()
                src, dst = int(x, 16), int(y, 16)
                assert 0 <= src < limit and 0 <= dst < limit
                if event == 'I':
                    local.add(src)
                else:
                    if event == 'X' and src in indirect:
                        indirect[src].add(dst)
                        event = 'dispatch'
                    if event in ('R', 'W'):
                        hits[owner(dst)].add(event)
                        pages.add(dst // 4096)
                    link(src, dst, 'T.' + event)
        assert {0, 4, sym['start_kernel'], sym['gamepad_probe']} <= local
        insns.update(local)
        print(trace.name, len(local), len(set(map(owner, local))), flush=True)
    print('page counts I, RW, union', len({pc//4096 for pc in insns}), len(pages),
          len(pages | {pc//4096 for pc in insns}))
    for pc in insns:
        hits[owner(pc)].add('I')

    # Root assumptions for paths that sampling cannot exclude.
    guard = re.compile(r'irq|exception|fault|panic|oops|watchdog|wdt|restart|psci|^__SCK__|pstore|'
                       r'axp|sunxi|sun4i|sun8i|panel|backlight|drm|panfrost|hdmi|regulator|'
                       r'gpio|pinctrl|i2c|mmc|evdev|input|joydev|gamepad|musb|usb|gadget|'
                       r'configfs|mass_storage|fsg_|^ncm_|^snd_|^clk_|^dma_|^gic_|^el[01]|^vectors')
    required = [('__initcall_start', '__con_initcall_end'), ('__per_cpu_start', '__per_cpu_end'),
                ('__alt_instructions', '__alt_instructions_end'), ('__start___jump_table', '__stop___jump_table'),
                ('__start___ex_table', '__stop___ex_table'), ('__start___bug_table', '__stop___bug_table'),
                ('__setup_start', '__setup_end'), ('__init_begin', '__init_end')]
    roots = {0: 'P.entry'}
    for a in points:
        if any(sym[lo] <= a < sym[hi] for lo, hi in required) or any(guard.search(n) for n in names[a]):
            roots.setdefault(a, 'A.keep')
        if hits[a]:
            roots.setdefault(a, 'T.touch')
    parents = closure(graph, sorted(roots))
    # Any unresolved dispatch or calculated data address is allowed to reach
    # the rest. Use a single wildcard instead of a quadratic adjacency matrix.
    with (out/'edges.tsv').open('w') as f:
        print('from\tto\tevidence\tsite\ttarget', file=f)
        for (a, b, why, _), (src, dst) in sorted(edges.items()):
            print(f'{a:x}\t{b:x}\t{why}\t{src:x}\t{dst:x}', file=f)
        for a, why in sorted(roots.items()):
            print(f'ROOT\t{a:x}\t{why}\t-\t-', file=f)
        for a in points:
            if a not in parents:
                print(f'*\t{a:x}\tA.unresolved\t-\t-', file=f)
        print('ROOT\t*\tA.unknown-address\t-\t-', file=f)
        for pc in sorted(indirect):
            print(f'{owner(pc):x}\t*\tA.indirect\t{pc:x}\t-', file=f)
    with (out/'inventory.tsv').open('w') as f:
        print('start\tend\tkind\thit\troot_or_parent\tmask\tnames', file=f)
        for a in points:
            reason = roots.get(a) or (f'{parents[a]:x}' if a in parents else 'A.unresolved')
            print(f'{a:x}\t{stop[a]:x}\t{kind(a)}\t{"".join(sorted(hits[a])) or "-"}\t{reason}\t'
                  f'{group(a)}\t{"|".join(names[a])}', file=f)
    print('address intervals hit', Counter(kind(a) for a in points if hits[a]))
    print('map names', sum(len(names[a]) for a in points))
    print('counts', Counter(why for _, _, why, _ in edges))
    print('roots, reached, total', len(roots), len(parents), len(points))
    print('indirect sites observed', sum(bool(v) for v in indirect.values()))
    print('executed words', len(insns), 'bytes', 4*len(insns))
    for tag in ['all', *CUTS]:
        subset = [a for a in points if tag == 'all' or group(a) == tag]
        observed = [a for a in subset if hits[a]]
        print(tag, 'intervals', len(subset), 'hit', len(observed), 'I/R/W',
              *(sum(flag in hits[a] for a in observed) for flag in 'IRW'), 'I spans',
              sum(stop[a]-a for a in observed if 'I' in hits[a]))
    print('initcall slots observed targets',
          sum(dst in insns for src, dst, why in tables(image, sym) if why == 'P.init.slot'))


if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit('study.py KERNEL_DIRECTORY REPORT_DIRECTORY TRACE ...')
    kernel, report, *traces = map(Path, sys.argv[1:])
    analyse(kernel, report, traces)
