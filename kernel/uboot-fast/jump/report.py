#!/usr/bin/env python3
"""Summarize birdjump arms: per-boot U-Boot proper stage intervals from the
tick ABI (0002 + 0106 + 0107) and the Linux clock origin.

report.py OUT [ARM ...]   (OUT/ARM/boot.jsonl from run.py)
Intervals are ms between counter readings of the same boot. The harness
enters U-Boot proper from Linux, so 'entry' means board_init_f entry and
nothing before it (ROM, SPL, DRAM, BL31) is measured here.
"""
import json, struct, sys
from pathlib import Path
from statistics import median

SLOTS = ('init_f', 'init_f_done', 'init_r', 'main_loop', 'file0', 'file1', 'file2', 'file3',
         'file4', 'booti', 'decompressed', 'kernel_placed', 'fdt_fixup')
DETAIL = ['mmc_begin', 'mmc_end', 'decode_begin'] + [f'{k}{i}' for i in range(4) for k in
          ('file_begin', 'read_ticks', 'read_bytes', 'read_count')] + [
          'f_setup', 'f_dm_start', 'f_dm_end', 'f_env', 'f_serial', 'f_console', 'f_dram', 'f_reserve',
          'r_cache', 'r_heap', 'r_dm', 'r_lmb', 'r_devices', 'r_serial', 'r_env', 'r_console']

def cells(hexstr):
    # Early runs used od without -v, which folds repeated zero lines.
    raw = bytes.fromhex(hexstr.split('*')[0])
    return struct.unpack('>%dQ' % (len(raw) // 8), raw)

def literal(v):
    if isinstance(v, str):
        import ast
        return ast.literal_eval(v)
    return v

STREAM = ('active', 'state', 'dma_blocks', 'end_blocks', 'dma_ticks', 'end_ticks', 'avail_at_end',
          'size', 'out', 'crc_in', 'crc_out')

def boot(row, jump=None, stream=None, detail=None):
    u = row['uboot_ticks']
    t = cells(u['bird,boot-ticks'])
    freq, ticks = t[0], dict(zip(SLOTS, t[1:]))
    d = dict(zip(DETAIL, cells(u['bird,boot-detail']))) if u.get('bird,boot-detail') else {}
    ms = lambda a, b: (b - a) * 1000 / freq
    clock = literal(row['boot_clock'])
    linux0 = clock['counter_minus_boottime_min_ns'] / 1e6  # ms on the counter
    tk = {k: v * 1000 / freq for k, v in ticks.items() if v}
    m = {}
    m['init_f'] = ms(ticks['init_f'], ticks['init_f_done'])
    if d:
        m['  f_dm'] = ms(d['f_dm_start'], d['f_dm_end'])
        m['  f_env→serial'] = ms(d['f_env'], d['f_serial'])
        m['  f_serial→console'] = ms(d['f_serial'], d['f_console'])
        m['  f_console→dram'] = ms(d['f_console'], d['f_dram'])
    m['relocate'] = ms(ticks['init_f_done'], ticks['init_r'])
    m['init_r'] = ms(ticks['init_r'], ticks['main_loop'])
    if d:
        m['  r_dm'] = ms(d['r_heap'], d['r_dm'])
        m['  r_mmc'] = ms(d['mmc_begin'], d['mmc_end'])
    m['selector'] = ms(ticks['main_loop'], ticks['file0'])
    for i, name in enumerate(('kernel', 'initramfs', 'dtb')):
        m[name] = ms(ticks[f'file{i}'], ticks[f'file{i+1}'])
        if d:
            m[f'  {name}_reads'] = d[f'read_ticks{i+1}'] * 1000 / freq
    m['to_booti'] = ms(ticks['file3'], ticks['booti'])
    m['decode'] = ms(ticks['booti'], ticks['decompressed'])
    m['place'] = ms(ticks['decompressed'], ticks['kernel_placed'])
    m['to_fixup'] = ms(ticks['kernel_placed'], ticks['fdt_fixup'])
    if jump:
        j0, j1 = (v * 1000 / freq for v in cells(jump))
        if j0 and j1:
            m['fixup→jump_entry'] = j0 - tk['fdt_fixup']
            m['cleanup→handoff'] = j1 - j0
            m['handoff→linux'] = linux0 - j1
    if detail:
        jd = [v * 1000 / freq for v in cells(detail)]
        if jump and all(jd):
            j0 = cells(jump)[0] * 1000 / freq
            names = ('jd_bootstage', 'jd_quiesce', 'jd_print', 'jd_dm_remove', 'jd_cleanup', 'jd_psci_virt')
            prev = j0
            for n, v in zip(names, jd):
                m[n] = v - prev
                prev = v
    if stream:
        sv = dict(zip(STREAM, cells(stream)))
        m['stream_state'] = sv['state']
        m['stream_dma_blocks'] = sv['dma_blocks']
        m['stream_end_blocks'] = sv['end_blocks']
        m['stream_dma_ms'] = sv['dma_ticks'] * 1000 / freq
        m['stream_end_ms'] = sv['end_ticks'] * 1000 / freq
        m['stream_avail_kb'] = sv['avail_at_end'] / 1024
        if sv['crc_out']:
            m['crc_in'] = sv['crc_in']
            m['crc_out'] = sv['crc_out']
    m['fixup→linux'] = linux0 - tk['fdt_fixup']
    m['ENTRY→LINUX'] = linux0 - tk['init_f']
    metrics = literal(row['metrics'])
    m['linux→usable'] = metrics.get('usable', float('nan'))
    m['ENTRY→USABLE'] = m['ENTRY→LINUX'] + m['linux→usable']
    return m

def main():
    out = Path(sys.argv[1])
    arms = sys.argv[2:] or sorted(p.name for p in out.iterdir() if (p / 'boot.jsonl').exists())
    table = {}
    for arm in arms:
        rows = [json.loads(l) for l in (out / arm / 'boot.jsonl').open()]
        rows = [r for r in rows if r.get('valid') and (r.get('uboot_ticks') or {}).get('bird,boot-ticks')]
        trials = out / 'trials.jsonl'
        jumps = {}
        if trials.exists():
            for l in trials.open():
                t = json.loads(l)
                jumps[t['boot_id']] = (t.get('jump'), t.get('stream'), t.get('jump-detail'))
        table[arm] = [boot(r, *jumps.get(r.get('boot_id'), (None, None, None))) for r in rows]
    keys = []
    for ms in table.values():
        for b in ms:
            keys += [k for k in b if k not in keys]
    print('%-20s' % 'ms (median [min-max])' + ''.join('%28s' % f'{a} n={len(v)}' for a, v in table.items()))
    for k in keys:
        line = '%-20s' % k
        for arm, ms in table.items():
            vals = [b[k] for b in ms if k in b]
            line += '%28s' % (f'{median(vals):.2f} [{min(vals):.2f}-{max(vals):.2f}]' if vals else '-')
        print(line)

if __name__ == '__main__':
    main()
