#!/usr/bin/env python3
"""Where does Flycast's translated code spend its time? Lab only.

    translated.py SAMPLES BLOCKS [--from NS] [--to NS] [--blocks N]

SAMPLES is what sched.c wrote (may be .gz), BLOCKS the map from a core built with
tools/system/flycast-block-map.patch in the same run. Prints the share of samples by kind
of instruction, then the N hottest blocks with their SH4 and ARM64 code. The A53
runs in order, so a sample sits on the instruction that waited, not on the slow one.
"""
import argparse
import bisect
from collections import Counter
import gzip
import subprocess
import tempfile


def lines(path):
    with (gzip.open if path.endswith('.gz') else open)(path, 'rt', errors='replace') as f:
        yield from f


def read_blocks(path):
    blocks = []
    for line in lines(path):
        f = line.split()
        if len(f) == 9 and len(f[8]) == 2 * int(f[3]):  # the last line may be cut short
            blocks.append((int(f[1]), int(f[2], 16), bytes.fromhex(f[8]), int(f[4], 16), '' if f[7] == '-' else f[7], f[0]))
    return blocks


def place(samples, blocks):
    """Samples per (piece of code, offset): code is replaced while the game runs."""
    events = sorted([(b[0], 0, i) for i, b in enumerate(blocks)] + [(t, 1, ip) for t, ip in samples])
    starts, live, found, missed = [], [], Counter(), 0
    for _, kind, what in events:
        at = bisect.bisect_right(starts, blocks[what][1] if kind == 0 else what)
        if kind:
            block = live[at - 1] if at else None
            if block is not None and what < blocks[block][1] + len(blocks[block][2]):
                found[block, what - blocks[block][1]] += 1
            else:
                missed += 1
            continue
        low, code = blocks[what][1], blocks[what][2]
        if blocks[what][5] == 'R' and at and low + len(code) <= blocks[live[at - 1]][1] + len(blocks[live[at - 1]][2]):
            continue  # a new end inside a block we have
        first = at - 1 if at and blocks[live[at - 1]][1] + len(blocks[live[at - 1]][2]) > low else at
        last = first
        while last < len(starts) and starts[last] < low + len(code):
            last += 1
        starts[first:last], live[first:last] = [low], [what]
    return found, missed


def disassemble(tool, machine, code, base):
    with tempfile.NamedTemporaryFile() as f:
        f.write(code)
        f.flush()
        try:
            out = subprocess.run([tool, '-D', '-b', 'binary', *machine, f'--adjust-vma={base:#x}', f.name], capture_output=True, text=True).stdout
        except FileNotFoundError:
            return {}
    text = {}
    for line in out.splitlines():
        part = line.split('\t')
        if len(part) > 2:
            text[int(part[0].strip(' :'), 16) - base] = ' '.join(part[2:]).split('//')[0].strip()
    return text


def kind(text):
    name, _, rest = text.partition(' ')
    if name.startswith(('ld', 'st')):
        where = 'state' if '[x28' in rest else 'stack' if '[sp' in rest else 'game memory'
        return ('read ' if name.startswith('ld') else 'write ') + where
    if name.startswith(('b', 'cb', 'tb', 'ret')) and not name.startswith(('bf', 'bic')):
        return 'branch'
    if name.startswith('f') or rest.startswith(('v', 's')):
        return 'float'
    return 'integer'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('samples')
    p.add_argument('blocks')
    p.add_argument('--from', dest='low', type=int, default=0)
    p.add_argument('--to', type=int, default=1 << 63)
    p.add_argument('--blocks', dest='top', type=int, default=20)
    args = p.parse_args()
    blocks = read_blocks(args.blocks)
    low, high = min(b[1] for b in blocks), max(b[1] + len(b[2]) for b in blocks)
    samples = []
    for line in lines(args.samples):
        f = line.split()
        if f and f[0] == 'P' and len(f) == 5 and args.low <= int(f[1]) < args.to and low <= int(f[4], 16) < high:
            samples.append((int(f[1]), int(f[4], 16)))
    found, missed = place(samples, blocks)
    total = sum(found.values())
    print(f'{total} samples in translated code, {missed} near it that fit no block')
    if not total:
        return
    # The same SH4 code translated twice counts as one block
    per_block, at = Counter(), {}
    for (block, offset), n in found.items():
        key = (blocks[block][3], blocks[block][2])
        per_block[key] += n
        at.setdefault(key, (block, Counter()))[1][offset] += n
    text = {key: disassemble('aarch64-linux-gnu-objdump', ['-maarch64'], key[1], 0) for key in per_block}
    kinds = Counter()
    for key, (_, offsets) in at.items():
        for offset, n in offsets.items():
            kinds[kind(text[key].get(offset, '?'))] += n
    for name, n in kinds.most_common():
        print(f'{100 * n / total:5.1f}%  {name}')
    print(f'\n{len(per_block)} blocks hit. Share of the hottest: ' + ', '.join(
        f'{n} {100 * sum(c for _, c in per_block.most_common(n)) / total:.0f}%' for n in (10, 50, 200)))
    for key, n in per_block.most_common(args.top):
        block, offsets = at[key]
        print(f'\n{key[0]:08x}  {100 * n / total:.2f}%  {n} samples')
        if blocks[block][4]:
            sh4 = disassemble('sh4-linux-gnu-objdump', ['-msh4', '-EL'], bytes.fromhex(blocks[block][4]), key[0])
            print('    ' + '; '.join(' '.join(s.split()) for s in sh4.values()))
        for offset in sorted(text[key]):
            print(f'  {offset:4x} {offsets.get(offset, ""):>6} {text[key][offset]}')


if __name__ == '__main__':
    main()
