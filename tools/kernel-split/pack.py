#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host sensitivity test. No output Image. See docs/KERNEL_SPLIT.md."""
import csv
import gzip
import runpy
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from study import inputs, CUTS

branch = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'kernel/bird-boot/branch.py'))


def nameless(data, sym, modules):
    """Model the tables, without pretending to recompile BUG sites or relink."""
    from elftools.elf.elffile import ELFFile
    keep = {'module_layout'}
    files = sorted(modules.rglob('*.ko'))
    assert len(files) == 95, 'expected build 16 modules'
    for path in files:
        if path.name in ('sun8i-ce.ko', 'crypto_engine.ko'):
            continue
        with path.open('rb') as f:
            keep.update(s.name for s in ELFFile(f).get_section_by_name('.symtab').iter_symbols()
                        if s['st_shndx'] == 'SHN_UNDEF')
    start = sym['kallsyms_num_syms']
    n, = struct.unpack_from('<I', data, start)
    end = sym['kallsyms_seqs_of_names'] + 3 * n
    data[start:end] = bytes(end - start)
    # Retain used names (including shared suffixes) and namespaces.
    names = sym['__stop___kcrctab_gpl']
    strings = bytearray(sym['__start___param'] - names)
    total = kept = 0
    for suffix in ('', '_gpl'):
        k = sym['__start___kcrctab' + suffix]
        for p in range(sym['__start___ksymtab' + suffix], sym['__stop___ksymtab' + suffix], 12):
            total += 1
            a, b = (q + struct.unpack_from('<i', data, q)[0] for q in (p+4, p+8))
            if data[a:data.index(0, a)].decode() in keep:
                kept += 1
                for off in (a, b):
                    stop = data.index(0, off)
                    assert names <= off <= stop < names + len(strings)
                    strings[off-names:stop-names] = data[off:stop]
            else:
                data[p:p+12] = bytes(12)
                data[k:k+4] = bytes(4)
            k += 4
        assert k == sym['__stop___kcrctab' + suffix]
    data[names:names+len(strings)] = strings
    lo, hi = sym['__start___bug_table'], sym['__stop___bug_table']
    flags = b''.join(data[p:p+4] + data[p+10:p+12] + bytes(2) for p in range(lo, hi, 12))
    data[lo:hi] = flags.ljust(hi-lo, b'\0')
    print('exports retained', kept, 'of', total, flush=True)


def measure(folder, modules, report):
    image, sym, _ = inputs(folder)
    with TemporaryDirectory() as tmp:
        def packed(blob):
            path = Path(tmp) / 'input'
            path.write_bytes(blob)
            frame = subprocess.check_output(['zstd', '-q', '-19', '-T1', '--check', '-c', path])
            return len(frame)
        assert packed(image) == 5946283
        mark = len(branch['MARK'])
        real = branch['change'](image, 1)
        assert branch['change'](real, -1) == image
        print('original marked', mark + packed(real), flush=True)
        proxy = bytearray(image)
        nameless(proxy, sym, modules)
        base = branch['change'](proxy, 1)
        print('case early-marked removed-raw separate-marked', flush=True)

        def trial(name, groups, pages=False):
            early = bytearray(base)
            late = bytearray()
            for group in groups:
                for a, b in CUTS[group]:
                    if pages and group in fs:
                        a, b = (a+4095) & -4096, b & -4096
                    late.extend(base[a:b])
                    early[a:b] = bytes(b-a)
            print(name, mark + packed(early), len(late), mark + packed(late) if late else 0, flush=True)
        trial('base', [])
        dot = ['dot']
        extra = ['config', 'hid', 'qrtr', 'diag']
        fs = ['ext4', 'squash', 'overlay']
        trial('dot', dot)
        for group in extra + fs:
            trial(group, dot + [group])
        trial('modules', dot + extra)
        trial('stream', dot + fs)
        trial('mapping', dot + fs, pages=True)
        pages = b''.join(base[(a+4095) & -4096:b & -4096] for key in fs for a, b in CUTS[key])
        print('fs pages', len(pages), mark + packed(pages))
        for group in (extra, fs):
            raw = b''.join(base[a:b] for key in group for a, b in CUTS[key])
            print('+'.join(group), len(raw), mark + packed(raw))
        # A transport comparison only. This is not the size of relocatable modules.
        print('fs gzip', len(gzip.compress(b''.join(image[a:b] for key in fs for a, b in CUTS[key]),
                                           compresslevel=9, mtime=0)))
        with (report / 'inventory.tsv').open() as f:
            rows = list(csv.DictReader(f, delimiter='\t'))
        for label in ('observed', 'closure'):
            early = bytearray(base)
            for row in rows:
                mask = row['hit'] == '-' if label == 'observed' else row['root_or_parent'] == 'A.unresolved'
                if mask:
                    a, b = int(row['start'], 16), min(len(image), int(row['end'], 16))
                    if a < b:
                        early[a:b] = bytes(b-a)
            print(label, mark + packed(early), flush=True)
        # Check sensitivity to the nameless model.
        base = real
        trial('named-dot', dot)
        trial('named-modules', dot + extra)
        trial('named-stream', dot + fs)
        trial('named-fs-only', fs)


if __name__ == '__main__':
    measure(*map(Path, sys.argv[1:]))
