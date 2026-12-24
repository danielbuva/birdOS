#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline front-list generator. Both modes report candidates, never certify a split."""
import argparse
import csv
import re
import struct
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

from study import closure, inputs, tables

HERE = Path(__file__).resolve().parent
# Superset of 801d0bcc check-critical-closure.py GROUPS. Keep the directory
# protections of 040b936 classify.py even for symbols absent from the name list.
ROOTS = ('arch/', 'kernel/', 'mm/', 'lib/', 'init/', 'certs/', 'security/',
         'crypto/', 'drivers/irqchip/', 'drivers/clocksource/', 'drivers/base/',
         'drivers/watchdog/', 'drivers/power/reset/', 'drivers/firmware/',
         'drivers/mmc/host/sunxi-mmc.', 'drivers/mmc/host/bird-archive.')
# Reference map has no object provenance. These are overinclusive root families.
FAMILY = re.compile(
    r'^_*(?:pi_|primary_|secondary_|idmap|vectors|entry_|el[012]|arm64_|cpu_|smp_|'
    r'do_.*(?:fault|abort|irq)|fault_|bad_|handle_|irq|gic_|softirq|arch_timer|'
    r'timer|tick_|clock|hrtimer|sched|wake_|try_to_wake|ttwu|rcu_|preempt|'
    r'stop_|panic|die$|oops|printk|console|notifier|restart|reboot|psci|sunxi_wdt|'
    r'watchdog|machine_|emergency_|sunxi_mmc|bird_|zstd|fse_|huf_|xxh|sha256|'
    r'alternative|apply_.*alternative|alt_cb|jump_label|static_(?:call|key)|'
    r'patch_|aarch64_|cache|dcache|icache|tlb|flush_|pte|pmd|pgd|pud|map_|'
    r'memcpy|memset|memmove|memcmp|init_|start_kernel|setup_arch|'
    r'filename_init|dcache_init|vfs_caches)', re.I)


def base(name):
    return re.sub(r'(?:(?:\.(?:constprop|isra|part|cold|llvm)(?:\.[0-9a-f]+)?)+)$', '', name)


def ran():
    return {base(x) for x in (HERE/'ran.txt').read_text().splitlines() if x and not x.startswith('#')}


def write(out, name, lines):
    (out/name).write_text(''.join(x+'\n' for x in sorted(set(lines))))


def rows(path):
    with path.open() as f:
        yield from csv.DictReader(f, delimiter='\t')


def indirect(word):
    # Include pointer-authenticated variants in the review queue.
    if word & 0xfffffc1f in (0xd61f0000, 0xd63f0000):
        return 'BLR' if word & (1 << 21) else 'BR'
    if word & 0xfffffc00 in (0xd71f0800, 0xd71f0c00, 0xd73f0800, 0xd73f0c00,
                             0xd61f0800, 0xd61f0c00, 0xd63f0800, 0xd63f0c00):
        return 'BLRA' if word & (1 << 21) else 'BRA'
    return None


def reference(folder, report, out):
    image, sym, _ = inputs(folder)
    inv = {int(r['start'], 16): r for r in rows(report/'inventory.tsv')}
    starts = sorted(inv)

    def owner(pc):
        i = bisect_right(starts, pc) - 1
        if i < 0 or pc >= int(inv[starts[i]]['end'], 16):
            raise ValueError(hex(pc))
        return starts[i]

    def names(a):
        return set(inv[a]['names'].split('|'))

    graph = defaultdict(set)
    sites = defaultdict(set)
    seeds = {0}
    exposed = set()
    for a, r in inv.items():
        if r['kind'] == 'text' and (any(map(FAMILY.match, names(a))) or
                                   not sym['_stext'] <= a < sym['_etext']):
            seeds.add(a)
    for r in rows(report/'edges.tsv'):
        if r['from'] in ('ROOT', '*'):
            continue
        a, typ = int(r['from'], 16), r['evidence']
        if typ == 'A.indirect':
            sites[int(r['site'], 16)]
            continue
        b = int(r['to'], 16)
        if typ == 'T.dispatch':
            sites[int(r['site'], 16)].add(inv[b]['names'])
        if typ.startswith('T.') and typ != 'T.dispatch':
            continue  # do not treat observed returns as calls
        graph[a].add(b)
        if inv[b]['kind'] == 'text' and typ not in ('P.BL','P.B','P.bit','P.cond'):
            exposed.add(b)
    mandatory = set()
    fixups = []
    for field, dest, typ in tables(image, sym):
        if typ in ('P.init.slot','P.ex.fault','P.ex.fixup','P.alt.patch',
                   'P.alt.replacement','P.jump.site','P.jump.branch'):
            mandatory.add(owner(dest))
        if typ == 'P.alt.patch':
            cap, size = struct.unpack_from('<HB', image, field+8)
            cb = field+4+struct.unpack_from('<i', image, field+4)[0]
            detail = 'cb:'+inv[owner(cb)]['names'] if cap & 0x8000 else 'alt'
            mandatory.update(owner(p) for p in range(dest, dest+size, 4))
            fixups.append(f'{field:x}\t{dest:x}\t{detail}\t{inv[owner(dest)]["names"]}')
        elif typ == 'P.jump.site':
            fixups.append(f'{field:x}\t{dest:x}\tjump\t{inv[owner(dest)]["names"]}')
    for name, start in sym.items():
        if not name.startswith('__start_runtime_'):
            continue
        table = name[8:]
        for p in range(start, sym['__stop_'+table], 4):
            dst = p + struct.unpack_from('<i', image, p)[0]
            width = 16 if table.startswith('runtime_ptr_') else 4
            mandatory.update(owner(i) for i in range(dst, dst+width, 4))
            fixups.append(f'{p:x}\t{dst:x}\t{table}\t{inv[owner(dst)]["names"]}')
    write(out, 'fixups.tsv', fixups)
    parents = closure(graph, sorted(seeds | exposed | mandatory))
    keep = {a for a in parents if inv[a]['kind'] == 'text'}
    seen = ran()
    extra = {base(n) for a in keep for n in names(a)
             if re.fullmatch(r'[a-zA-Z0-9_.$]+', n)} - seen
    write(out, 'front.txt', extra)
    write(out, 'paths.tsv', (f"{a:x}\t{inv[a]['names']}\t" +
          (f'{b:x}' if b is not None else 'root') for a, b in parents.items()))
    def calls():
        for pc, witnesses in sites.items():
            a = owner(pc)
            op = indirect(struct.unpack_from('<I', image, pc)[0])
            if not op:
                raise ValueError(hex(pc))
            yield f"{pc:x}\t{inv[a]['names']}+0x{pc-a:x}\t{op}\t" + (
                'front' if a in keep else 'other')+'\t'+(','.join(sorted(witnesses)) or '-')
    write(out, 'indirect.tsv', calls())
    print('reference only: roots, exposed, mandatory, text reached, extra names, all sites, front sites',
          len(seeds), len(exposed), len(mandatory), len(keep), len(extra), len(sites),
          sum(owner(p) in keep for p in sites))


def cost(folder, report, out):
    # Same filter, markers and compressor as fine.py. Never emit a kernel.
    from fine import change, packed, without_names
    image, sym, _ = inputs(folder)
    blob = change(without_names(image, sym), 1)
    print('full proxy', packed(blob))
    extra = set((out/'front.txt').read_text().splitlines())
    for label, front in [('profile', ran()), ('conservative', ran() | extra)]:
        data, count, size = bytearray(blob), 0, 0
        for row in rows(report/'inventory.tsv'):
            start, end = (int(row[k], 16) for k in ('start', 'end'))
            if not sym['_stext'] + 0x800 < start < sym['_etext'] or 'I' in row['hit']:
                continue
            if not front.intersection(base(x) for x in row['names'].split('|')):
                count += 1
                size += end - start
                data[start:end] = bytes(end - start)
        print(label, 'masked intervals, bytes, packed front', count, size, packed(data))


def exact(tree, late, out):
    """Regenerate from the actual partial link. Section indices are identities."""
    from elftools.elf.elffile import ELFFile
    from elftools.elf.relocation import RelocationSection
    from elftools.elf.enums import ENUM_RELOC_TYPE_AARCH64 as types
    alloc, execute = 2, 4
    roots = set()
    for obj in tree.rglob('*.o'):
        if obj.relative_to(tree).as_posix().startswith(ROOTS):
            with obj.open('rb') as f:
                roots.update(s.name for s in ELFFile(f).iter_sections()
                             if s['sh_flags'] & execute and s['sh_size'])
    if not roots:
        raise ValueError('missing original objects')
    candidates = set(late.read_text().splitlines())
    if not candidates:
        raise ValueError('missing classifier sections')
    calls = {types['R_AARCH64_CALL26'], types['R_AARCH64_JUMP26']}
    with (tree/'vmlinux.o').open('rb') as f:
        elf = ELFFile(f)
        if elf['e_machine'] != 'EM_AARCH64' or not elf.little_endian or elf['e_type'] != 'ET_REL':
            raise ValueError('requires little-endian arm64 vmlinux.o')
        sec = list(elf.iter_sections())
        code = {i for i,s in enumerate(sec) if s['sh_flags'] & execute and s['sh_flags'] & alloc}
        if not candidates <= {sec[i].name for i in code}:
            raise ValueError('stale classifier list')
        funcs = defaultdict(list)
        for s in elf.get_section_by_name('.symtab').iter_symbols():
            if s['st_info']['type'] == 'STT_FUNC' and s['st_shndx'] in code:
                funcs[s['st_shndx']].append((s['st_value'],s['st_size'],s.name))
        seeds = {i for i in code if sec[i].name in roots}
        if not seeds:
            raise ValueError('no matching root sections')
        graph, missing = defaultdict(set), defaultdict(set)
        for r in sec:
            if not isinstance(r, RelocationSection):
                continue
            a = r['sh_info']
            if not sec[a]['sh_flags'] & alloc:
                continue
            st = elf.get_section(r['sh_link'])
            for rel in r.iter_relocations():
                sym = st.get_symbol(rel['r_info_sym'])
                b = sym['st_shndx']
                if isinstance(b, int) and sec[b]['sh_flags'] & alloc:
                    graph[a].add(b)
                    # No type-based pruning. Include every address taken,
                    # all patch metadata and linker tables, even from cold sources.
                    if b in code and (a not in code or rel['r_info_type'] not in calls):
                        seeds.add(b)
                elif b != 'SHN_ABS':
                    missing[a].add(sym.name or '<unnamed>')
        parents = closure(graph, sorted(seeds))
        keep = code.intersection(parents)
        take = {i for i in keep if sec[i].name in candidates}
        write(out,'front.txt',(base(n) for i in take for _,_,n in funcs[i]))
        write(out,'promote.txt',(sec[i].name for i in take))
        write(out,'paths.tsv',(f"{i}\t{sec[i].name}\t{p if p is not None else 'root'}"
                               for i,p in parents.items()))
        write(out,'unresolved.tsv',(f'{i}\t{sec[i].name}\t{n}' for i in parents for n in missing[i]))
        def sites():
            for i in code:
                data = sec[i].data()
                spans = sorted(funcs[i])
                offsets = [x[0] for x in spans]
                for p in range(0,len(data)-3,4):
                    op = indirect(struct.unpack_from('<I',data,p)[0])
                    if op:
                        j = bisect_right(offsets,p)-1
                        name = spans[j][2] if j >= 0 and p < sum(spans[j][:2]) else '?'
                        yield f"{i}\t{sec[i].name}+0x{p:x}\t{name}\t{op}\t" + (
                            'front' if i in keep else 'other')
        write(out,'indirect.tsv',sites())
        print('partial link: promoted sections, bytes, unresolved names',
              len(take),sum(sec[i]['sh_size'] for i in take),len(set().union(*(missing[i] for i in parents))))
        print('REVIEW ONLY. Verify final ELF, linker definitions and every indirect site.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('reference','exact'))
    p.add_argument('kernel',type=Path)
    p.add_argument('report_or_late',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--cost',action='store_true',help='repack the reference sensitivity masks')
    a = p.parse_args()
    if a.cost and a.mode != 'reference':
        p.error('--cost requires reference')
    a.out.mkdir(parents=True,exist_ok=False)
    (exact if a.mode == 'exact' else reference)(a.kernel,a.report_or_late,a.out)
    if a.cost:
        cost(a.kernel, a.report_or_late, a.out)


if __name__ == '__main__':
    main()
