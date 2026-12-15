#!/usr/bin/env python3
"""Print the DRAM training results the running SPL left in the H616 PHY.

Read-only. Run as root on the device. It reads exactly the registers that
arch/arm/mach-sunxi/dram_sun50i_h616.c itself checks, through /dev/mem, with
the 16 s hardware watchdog armed so that a stuck read resets the device.

The live SPL only enables read calibration (TPR10 bit 21). 'gate' is its
result. 'level' and 'eyes' hold reset values until an SPL enables write
leveling (bit 20) and read and write training (bits 22 and 23). 'delay'
shows the per-lane delays in use, today the build-time presets.

Geometry (ranks, width, columns, rows) and timing (the trained delays below)
are different facts. Only geometry may ever be cached by birdOS. SPL trains
the delays on every boot, and this tool never stores or restores them.
"""
import importlib.util
import json
import mmap
import os
import struct
import sys

PHY = 0x04800000
# name: (high edges, low edges) for nine lanes; the driver needs high-low > 6
EYES = {
    'read0': (0x898, 0x850), 'read1': (0x8bc, 0x874),
    'read2': (0xa98, 0xa50), 'read3': (0xabc, 0xa74),
    'write0': (0x938, 0x8f0), 'write1': (0x95c, 0x914),
    'write2': (0xb38, 0xaf0), 'write3': (0xb5c, 0xb14),
}
LEVEL = (0x258, 0x25c, 0x318, 0x31c)   # write leveling, 0 and 0x3f are failures
GATE = (0x26c, 0x274, 0x32c, 0x334)    # read calibration
# Per-bit delays the driver writes from CONFIG presets (TPR11, TPR12, ODT_EN).
DELAY = {'dx1_lane0': 0x484, 'dx1_lane1': 0x4d8, 'dx1_lane2': 0x604, 'dx1_lane3': 0x658,
         'dx0_lane0': 0x480, 'dx0_lane1': 0x4d4, 'dx0_lane2': 0x600, 'dx0_lane3': 0x654}
STATUS = (0x184, 0x188, 0x840, 0xa40, 0x8e0, 0xae0)


def main():
    wd = os.open('/dev/watchdog0', os.O_WRONLY)
    try:
        fd = os.open('/dev/mem', os.O_RDONLY | os.O_SYNC)
        with mmap.mmap(fd, 0x1000, mmap.MAP_SHARED, mmap.PROT_READ, offset=PHY) as page:
            view = memoryview(page).cast('I')
            r = lambda off: view[off // 4]
            out = {'level': [r(x) for x in LEVEL], 'gate': [r(x) & 7 for x in GATE],
                   'status': {hex(x): r(x) for x in STATUS}, 'eyes': {}}
            for name, (hi, lo) in EYES.items():
                out['eyes'][name] = [[r(lo + 4 * i), r(hi + 4 * i)] for i in range(9)]
            out['delay'] = {k: [r(b + 8 * i) for i in range(9)] for k, b in DELAY.items()}
            view.release()
        os.close(fd)
    finally:
        os.write(wd, b'V')      # magic close: stop the watchdog
        os.close(wd)
    widths = {k: [h - l for l, h in v] for k, v in out['eyes'].items()}
    out['min_width'] = {k: min(v) for k, v in widths.items()}
    here = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), 'bird-dram-cache.py')
    if os.path.exists(here):
        spec = importlib.util.spec_from_file_location('cache', here)
        cache = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cache)
        cols, rows, ranks, full = cache.live_geometry()
        out['geometry'] = dict(cols=cols, rows=rows, ranks=ranks, full_width=full)
    print(json.dumps(out))


if __name__ == '__main__':
    main()
