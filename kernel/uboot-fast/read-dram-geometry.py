#!/usr/bin/env python3
"""Read the DRAM geometry the H616/H700 SPL auto-detected, from the running device.

Run on the device as root (read-only: it only loads controller registers
through /dev/mem). It prints the values for build.sh's DRAM_GEOMETRY, for
example "DRAM_GEOMETRY=10,16,1,1" (columns, rows, ranks, full bus width).

The decoder replays U-Boot's mctl_set_addrmap() for every geometry the SPL
can choose and requires exactly one match with the live ADDRMAP and MSTR
registers. Without /dev/mem access it says so and exits nonzero.
"""

import mmap
import os
import sys

CTL_BASE = 0x04820000      # SUNXI_DRAM_CTL0_BASE on H616/H700
MSTR = 0x000
ADDRMAP = 0x200


def addrmap(cols, rows, ranks, full):
    """Mirror of mctl_set_addrmap() in arch/arm/mach-sunxi/dram_sun50i_h616.c."""
    if not full:
        cols -= 1
    m = [0] * 9
    m[0] = rows + cols - 3 if ranks == 2 else 0x1F
    m[1] = (cols - 2) | (cols - 2) << 8 | (cols - 2) << 16
    m[2] = 0
    m[3], m[4] = {7: (0x1F1F1F00, 0x1F1F), 8: (0x1F1F0000, 0x1F1F), 9: (0x1F000000, 0x1F1F),
                  10: (0, 0x1F1F), 11: (0, 0x1F00), 12: (0, 0)}[cols]
    c = cols - 3
    m[5] = c | c << 8 | c << 16 | c << 24
    m[6], m[7] = {13: (c | 0x0F0F0F00, 0x0F0F), 14: (c | c << 8 | 0x0F0F0000, 0x0F0F),
                  15: (c | c << 8 | c << 16 | 0x0F000000, 0x0F0F),
                  16: (c | c << 8 | c << 16 | c << 24, 0x0F0F),
                  17: (c | c << 8 | c << 16 | c << 24, c | 0x0F00),
                  18: (c | c << 8 | c << 16 | c << 24, c | c << 8)}[rows]
    m[8] = 0x3F3F
    return m


def candidates():
    for full in (1, 0):
        for ranks in (1, 2):
            for cols in range(8, 12):
                for rows in range(13, 19):
                    try:
                        yield (cols, rows, ranks, full), addrmap(cols, rows, ranks, full)
                    except KeyError:
                        pass


def decode(mstr, live):
    ranks = 2 if (mstr >> 24) & 3 == 3 else 1
    full = 1 if (mstr >> 12) & 3 == 0 else 0
    matches = [g for g, m in candidates() if g[2] == ranks and g[3] == full and m[:8] == live[:8]]
    return matches


def read_registers():
    fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
    try:
        page = mmap.mmap(fd, 0x1000, mmap.MAP_SHARED, mmap.PROT_READ, offset=CTL_BASE)
    finally:
        os.close(fd)
    # memoryview.cast("I") indexing performs aligned 32-bit loads.
    words = memoryview(page).cast("I")
    mstr = words[MSTR // 4]
    live = [words[ADDRMAP // 4 + i] for i in range(9)]
    return mstr, live


def main():
    try:
        mstr, live = read_registers()
    except (OSError, ValueError) as error:
        print(f"read-dram-geometry: cannot read the DRAM controller: {error}", file=sys.stderr)
        return 1
    print(f"MSTR=0x{mstr:08x} ADDRMAP=" + ",".join(f"0x{v:08x}" for v in live))
    matches = decode(mstr, live)
    if len(matches) != 1:
        print(f"read-dram-geometry: {len(matches)} geometries match; not fixing DRAM", file=sys.stderr)
        return 1
    cols, rows, ranks, full = matches[0]
    size_mib = (1 << (cols + rows + 3)) * ranks * (2 if full else 1) >> 20
    print(f"cols={cols} rows={rows} ranks={ranks} full_width={full} size={size_mib} MiB")
    print(f"DRAM_GEOMETRY={cols},{rows},{ranks},{full}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
