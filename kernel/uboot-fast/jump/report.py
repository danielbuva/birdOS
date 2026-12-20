#!/usr/bin/env python3
"""Summarize birdjump arms: per-boot U-Boot proper stage intervals from the
tick ABI (0002 + 0106 + 0107) and the Linux clock origin.

report.py OUT [ARM ...]   (OUT/ARM/boot.jsonl from run.py)
report.py OUT --archive-pairs CONTROL:CANDIDATE [CONTROL2:CANDIDATE2 ...]
Intervals are ms between counter readings of the same boot. The harness
enters U-Boot proper from Linux, so 'entry' means board_init_f entry and
nothing before it (ROM, SPL, DRAM, BL31) is measured here.
"""
from functools import lru_cache
import json, runpy, struct, sys
from pathlib import Path
from statistics import median

SLOTS = ('init_f', 'init_f_done', 'init_r', 'main_loop', 'file0', 'file1', 'file2', 'file3',
         'file4', 'booti', 'decompressed', 'kernel_placed', 'fdt_fixup')
FILES = ('selector', 'kernel', 'initramfs', 'dtb')

@lru_cache(maxsize=1)
def benchmark():
    return runpy.run_path(str(Path(__file__).resolve().parents[3] / "bird-bench.py"))

def nested(raw, freq):
    """Use the recorder's bounds. Some old fault trials retried a whole file
    and charged earlier reads to a later call. Keep only outer times there.
    """
    if not raw.get('bird,boot-detail'):
        return {}
    bench = benchmark()
    stages = bench['parse_uboot_ticks'](raw)
    try:
        return bench['parse_uboot_detail'](raw, stages, frequency=freq)
    except (KeyError, ValueError):
        return {}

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
    d = nested(u, freq)
    ms = lambda a, b: (b - a) * 1000 / freq
    clock = literal(row['boot_clock'])
    linux0 = clock['counter_minus_boottime_min_ns'] / 1e6  # ms on the counter
    tk = {k: v * 1000 / freq for k, v in ticks.items() if v}
    m = {}
    m['init_f'] = ms(ticks['init_f'], ticks['init_f_done'])
    if 'f_dm' in d:
        m['  f_dm'] = d['f_dm']
        m['  f_env→serial'] = d['f_serial']
        m['  f_serial→console'] = d['f_console']
        m['  f_console→dram'] = d['f_to_dram']
    m['relocate'] = ms(ticks['init_f_done'], ticks['init_r'])
    m['init_r'] = ms(ticks['init_r'], ticks['main_loop'])
    if 'r_to_dm' in d:
        m['  r_dm'] = d['r_to_dm']
    if d:
        m['  r_mmc'] = d['initr_mmc']
    m['selector'] = ms(ticks['main_loop'], ticks['file0'])
    if d and d['selector_commands']:
        m['  before_getfile'] = m['selector'] - d['selector_getfile']
        m['  selector_reads'] = d['selector_mmc']
        m['  getfile_other'] = d['selector_getfile'] - d['selector_mmc']
    for i, name in enumerate(FILES[1:]):
        m[name] = ms(ticks[f'file{i}'], ticks[f'file{i+1}'])
        if d:
            m[f'  {name}_reads'] = d[name + '_mmc']
    m['to_booti'] = ms(ticks['file3'], ticks['booti'])
    m['decode'] = ms(ticks['booti'], ticks['decompressed'])
    m['place'] = ms(ticks['decompressed'], ticks['kernel_placed'])
    m['to_fixup'] = ms(ticks['kernel_placed'], ticks['fdt_fixup'])
    if jump:
        stamps = cells(jump)
        if (len(stamps) == 2 and ticks['fdt_fixup'] <= stamps[0] <= stamps[1]
                and stamps[1] * 1000 / freq <= linux0):
            j0, j1 = (v * 1000 / freq for v in stamps)
            m['fixup→jump_entry'] = j0 - tk['fdt_fixup']
            m['cleanup→handoff'] = j1 - j0
            m['handoff→linux'] = linux0 - j1
            m['ENTRY→HANDOFF'] = ms(ticks['init_f'], stamps[1])
            if d and all(d[name + '_commands'] for name in FILES) and not ticks['file4']:
                # Includes stop and overlapping decode. Subtract once per
                # boot, before any medians, and never include kernel time.
                reads = sum(d[name + '_mmc'] for name in FILES)
                m['  four_file_reads'] = reads
                m['  outside_reads'] = m['ENTRY→HANDOFF'] - reads
    if detail:
        jd = [v * 1000 / freq for v in cells(detail)]
        if 'ENTRY→HANDOFF' in m and all(jd):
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

def archive_pairs(out, positions):
    """Adjacent control:candidate trials. Only the archive may vary in size."""
    bench = benchmark()
    arms = {}
    samples = {}
    for i, position in enumerate(positions):
        if position.count(":") != 1:
            raise ValueError("use CONTROL:CANDIDATE for each position")
        for side, arm in enumerate(position.split(":")):
            if not arm or Path(arm).name != arm or arm == ".." or arm in arms:
                raise ValueError(f"invalid or duplicate arm {arm!r}")
            arms[arm] = (i, side)
            for line in (out / arm / "boot.jsonl").read_text().splitlines():
                row = json.loads(line)
                identity = row["boot_id"]
                if identity in samples:
                    raise ValueError("duplicate boot sample")
                samples[identity] = arm, row

    trials = [json.loads(line) for line in (out / "trials.jsonl").read_text().splitlines()]
    if len(trials) != len(samples) or len(trials) % 2:
        raise ValueError("need one sample per trial and complete pairs")
    bench["validate_boot_samples"]([row for _, row in samples.values()])
    required = set(bench["UBOOT_TICK_SLOTS"]) - {"uboot_file4"}
    previous = trials[0]["previous"]
    if not previous or previous in samples:
        raise ValueError("invalid first predecessor")
    common, sizes = set(), [set(), set()]
    pairs = []
    for index, trial in enumerate(trials):
        current = trial["boot_id"]
        if current not in samples or trial["previous"] != previous:
            raise ValueError("duplicate, missing or reordered restart")
        arm, row = samples.pop(current)
        if arm != trial["label"]:
            raise ValueError(f"trial label mismatch for {current}")
        previous = current
        position, side = arms[arm]
        raw = row["uboot_ticks"]
        # sysboot_sizes describes the installed /flash. Lab FAT is a separate
        # file and only U-Boot knows the four lengths it actually retrieved.
        lengths = cells(raw["bird,boot-file-bytes"])
        stages = bench["parse_uboot_ticks"](raw, lengths[:4])
        if ("uboot_initramfs_load" not in stages or
                not required <= stages.keys() or
                cells(raw["bird,boot-ticks"])[0] != 24000000 or row["boot_clock"]["cntfrq_hz"] != 24000000):
            raise ValueError(f"incomplete sysboot timing for {current}")
        detail = bench["parse_uboot_detail"](raw, stages)
        stream = cells(trial["stream"])
        cpu = struct.unpack(">4I", bytes.fromhex(trial["cpu"][:32]))
        jumps = cells(trial["jump"])
        linux = row["metrics"]["counter_minus_boottime"]
        if (not detail or trial["safe"] != "0000000000000001" or int(trial["safe_word"], 0) or
                trial.get("fail") or not trial["kernel_phys"] or cpu[0] or
                len(stream) < 9 or stream[:2] != (0, 2) or stream[7] != lengths[1] or not stream[8] or
                len(jumps) != 2 or not stages["uboot_fdt_fixup"] <= jumps[0]/24000 <= jumps[1]/24000 <= linux):
            raise ValueError(f"unsafe, fallback or mismatched handoff for {current}")
        common.add((cpu, trial["kernel_phys"], stream[8], lengths[0], lengths[1], lengths[3]))
        sizes[side].add(lengths[2])
        pre = linux - stages["uboot_init_f"]
        usable = row["metrics"]["usable"]
        values = dict(kernel=stages["uboot_kernel_load"], archive=stages["uboot_initramfs_load"],
                      archive_mmc=detail["initramfs_mmc"], entry_to_linux=pre,
                      linux_to_usable=usable, entry_to_usable=pre + usable)
        if index % 2 == 0:
            pairs.append((position, side, {side: values}))
        else:
            pos, first, pair = pairs[-1]
            if pos != position or first == side:
                raise ValueError("adjacent trials must have opposite arms at the same position")
            pair[side] = values
    if len(common) != 1 or any(len(s) != 1 for s in sizes):
        raise ValueError("mixed clock, kernel, selector, archive, DTB or placement")
    for i in range(len(positions)):
        orders = [first for pos, first, _ in pairs if pos == i]
        if len(orders) < 2 or abs(orders.count(0) - orders.count(1)) > 1:
            raise ValueError("repeat each position in both orders")
    return [s.pop() for s in sizes], pairs


def paired_report(out, positions):
    sizes, pairs = archive_pairs(out, positions)
    def span(values):
        return f"{median(values):.2f} [{min(values):.2f}, {max(values):.2f}]"
    print(f"Archive bytes {sizes[0]} / {sizes[1]}, n={len(pairs)} adjacent pairs. Entry excludes ROM, SPL and BL31.")
    print(f"{'ms':<18} {'control':>26} {'candidate':>26} {'paired saving':>26}")
    for key in pairs[0][2][0]:
        a, b = zip(*((p[0][key], p[1][key]) for _, _, p in pairs))
        savings = [x - y for x, y in zip(a, b)]
        print(f"{key:<18} {span(a):>26} {span(b):>26} {span(savings):>26}")
    for i, position in enumerate(positions):
        deltas = [p[0]["entry_to_usable"] - p[1]["entry_to_usable"] for pos, _, p in pairs if pos == i]
        print(f"{position} n={len(deltas)} entry to usable saving {span(deltas)} ms")


def main():
    if sys.argv[2:3] == ["--archive-pairs"]:
        try:
            paired_report(Path(sys.argv[1]), sys.argv[3:])
        except (KeyError, ValueError, OSError, TypeError, struct.error) as err:
            raise SystemExit(f"Archive comparison refused: {err}") from err
        return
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
            counts = f' n={len(vals)}' if len(vals) < len(ms) else ''
            line += '%28s' % (f'{median(vals):.2f} [{min(vals):.2f}-{max(vals):.2f}]{counts}' if vals else '-')
        print(line)

if __name__ == '__main__':
    main()
