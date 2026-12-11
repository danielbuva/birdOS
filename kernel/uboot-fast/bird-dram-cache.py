#!/usr/bin/env python3
"""Probe-once DRAM cache for the birdOS SPL (run on the device as root).

The RG34XX-SP ships in more than one DRAM configuration. A cache-enabled SPL
detects the DRAM geometry on every boot (four to six full controller and PHY
trainings) until this tool records the result in the SPL on the card. From
then on SPL trains once with the cached geometry if the record's SoC ID
matches and the memory verifies. Otherwise it runs full detection.

  bird-dram-cache.py status    show live geometry, SoC ID and the card's record
  bird-dram-cache.py record    write the live geometry into the card's SPL
  bird-dram-cache.py clear     remove the record (next boot detects again)

"record" is safe to run on every boot: it writes nothing when the record is
already right. It reads the live geometry from the DRAM controller (which
holds whatever SPL configured this boot) and the SoC ID from the SID block,
both through /dev/mem, read-only.

Write safety: the record carries a balance word chosen so the sum of its
words, and so the SPL's eGON checksum, never changes. Recording rewrites one
512-byte sector and nothing else, then reads it back. If power is lost in the
middle of that one write and the card tears the sector, the boot ROM rejects
the SPL; recover from the Mac with firmware/bird-uboot-flash.sh restore.
"""

import argparse
import mmap
import os
import struct
import sys

CTL_BASE = 0x047FB000          # SUNXI_DRAM_CTL0_BASE (H616/H700)
SID_BASE = 0x03006200          # SUNXI_SID_BASE
SECTOR = 512
PRIMARY = 8192                 # boot ROM's first SPL location
SPL_SLOT = 40960               # FIT offset in the verified one-copy image
SPL_MAX = 48 * 1024
MAGIC = b"BIRDDRAM"
RECORD = struct.Struct("<8sI4I4BII")  # 40 bytes, see optional/0102 patch
CHECK = 0xB1D0D4A3
EGON_STAMP = 0x5F0A6C39


# --- live hardware -----------------------------------------------------------

def read_words(base, count):
    fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
    try:
        with mmap.mmap(fd, 0x1000, mmap.MAP_SHARED, mmap.PROT_READ, offset=base & ~0xFFF) as page:
            with memoryview(page).cast("I") as words:
                start = (base & 0xFFF) // 4
                return [words[start + i] for i in range(count)]
    finally:
        os.close(fd)


def addrmap(cols, rows, ranks, full):
    """Mirror of mctl_set_addrmap() in arch/arm/mach-sunxi/dram_sun50i_h616.c."""
    if not full:
        cols -= 1
    m = [0] * 9
    m[0] = rows + cols - 3 if ranks == 2 else 0x1F
    m[1] = (cols - 2) | (cols - 2) << 8 | (cols - 2) << 16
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


def decode(mstr, live):
    active_ranks = (mstr >> 24) & 3
    width = (mstr >> 12) & 3
    if (mstr & 0x3F) != (1 << 5) or active_ranks not in (1, 3) or width not in (0, 1):
        return []
    ranks = 2 if active_ranks == 3 else 1
    full = int(width == 0)
    return [(cols, rows, ranks, full)
            for cols in range(8, 12) for rows in range(13, 19)
            if addrmap(cols, rows, ranks, full)[:8] == live[:8]]


def size_mib(cols, rows, ranks, full):
    return ((1 << (cols + rows + 3)) * (4 if full else 2) * ranks) >> 20


def live_geometry():
    regs = read_words(CTL_BASE, 0x240 // 4)
    mstr, live = regs[0], regs[0x200 // 4:0x200 // 4 + 9]
    matches = decode(mstr, live)
    if len(matches) != 1:
        raise SystemExit(f"bird-dram-cache: {len(matches)} geometries match MSTR=0x{mstr:08x}; "
                         "refusing to record")
    return matches[0]


def live_sid():
    return read_words(SID_BASE, 4)


def check_memory_size(geometry):
    # The one-copy bootloader supplies one memory bank with 64-bit address and
    # size cells. The kernel's MemTotal excludes reserved memory.
    with open("/proc/device-tree/memory/reg", "rb") as node:
        region = node.read()
    if len(region) != 16 or struct.unpack(">QQ", region) != (0x40000000, size_mib(*geometry) << 20):
        raise SystemExit("bird-dram-cache: controller and boot memory sizes differ; refusing to record")


# --- card image ---------------------------------------------------------------

def card_device():
    with open("/proc/mounts") as mounts:
        for line in mounts:
            fields = line.split()
            if fields[1] == "/flash" and fields[0].startswith("/dev/mmcblk"):
                return fields[0].rsplit("p", 1)[0]
    raise SystemExit("bird-dram-cache: /flash is not on an mmcblk card; pass --device")


def read_at(device, offset, length):
    with open(device, "rb", buffering=0) as disk:
        disk.seek(offset)
        return disk.read(length)


def egon_valid(spl):
    if len(spl) < 32 or spl[4:12] != b"eGON.BT0":
        return False
    stored, length = struct.unpack_from("<II", spl, 12)
    if length % 4 or not 32 <= length <= len(spl):
        return False
    body = bytearray(spl[:length])
    struct.pack_into("<I", body, 12, EGON_STAMP)
    return sum(struct.unpack_from(f"<{length // 4}I", body)) & 0xFFFFFFFF == stored


def find_record(spl):
    length = struct.unpack_from("<I", spl, 16)[0]
    offset = spl.find(MAGIC, 0, length)
    if offset < 0:
        return None
    if spl.find(MAGIC, offset + 1, length) >= 0 or offset % 64 or offset + RECORD.size > length:
        raise SystemExit("bird-dram-cache: ambiguous DRAM record in SPL; refusing")
    return offset


def word_sum(raw):
    return sum(struct.unpack(f"<{len(raw) // 4}I", raw)) & 0xFFFFFFFF


def pack_record(sid, geometry, old):
    """Build a record whose words sum to the same value as `old`'s."""
    if sid is None:
        head = MAGIC + struct.pack("<I", 1) + bytes(20)
        check = 0
    else:
        cols, rows, ranks, full = geometry
        head = struct.pack("<8sI4I4B", MAGIC, 1, *sid, cols, rows, ranks, full)
        check = (word_sum(head) ^ CHECK) & 0xFFFFFFFF
    body = head + struct.pack("<I", check)
    balance = (word_sum(old) - word_sum(body)) & 0xFFFFFFFF
    return body + struct.pack("<I", balance)


def parse_record(raw):
    magic, version, *rest = RECORD.unpack(raw)
    sid, geometry, check = rest[:4], tuple(rest[4:8]), rest[8]
    valid = (magic == MAGIC and version == 1 and
             (sum(struct.unpack("<8I", raw[:32])) ^ CHECK) & 0xFFFFFFFF == check)
    return dict(valid=valid, sid=sid, geometry=geometry)


def assemble(base, control_spl, cache_spl):
    """Keep the verified FIT and require an exact unpatched SPL rebuild."""
    if len(base) <= SPL_SLOT or base[SPL_SLOT:SPL_SLOT + 4] != b"\xd0\x0d\xfe\xed":
        raise ValueError("missing FIT at the accepted SPL boundary")
    if len(control_spl) > SPL_SLOT or control_spl.ljust(SPL_SLOT, b"\0") != base[:SPL_SLOT]:
        raise ValueError("unpatched SPL rebuild differs from the verified SPL")
    if len(cache_spl) > SPL_SLOT or not egon_valid(cache_spl):
        raise ValueError("DRAM-cache SPL exceeds its slot or has an invalid checksum")
    offset = find_record(cache_spl)
    if offset is None or cache_spl[offset:offset + RECORD.size] != MAGIC + struct.pack("<I", 1) + bytes(28):
        raise ValueError("rebuilt SPL lacks an empty DRAM cache record")
    return cache_spl.ljust(SPL_SLOT, b"\0") + base[SPL_SLOT:]


def write_sector(device, offset, data):
    with open(device, "r+b", buffering=0) as disk:
        disk.seek(offset)
        disk.write(data)
        os.fsync(disk.fileno())


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("status", "record", "clear"))
    parser.add_argument("--device", help="whole card device (default: disk holding /flash)")
    args = parser.parse_args()

    device = args.device or card_device()
    spl = bytearray(read_at(device, PRIMARY, SPL_MAX))
    if not egon_valid(spl):
        raise SystemExit(f"bird-dram-cache: no valid SPL at {device} byte {PRIMARY}")
    offset = find_record(spl)
    geometry = live_geometry()
    sid = live_sid()
    record = parse_record(bytes(spl[offset:offset + RECORD.size])) if offset is not None else None

    print(f"live geometry: cols={geometry[0]} rows={geometry[1]} ranks={geometry[2]} "
          f"full_width={geometry[3]} ({size_mib(*geometry)} MiB)")
    print("soc id: " + " ".join(f"{word:08x}" for word in sid))
    if record is None:
        print("card SPL has no DRAM cache support")
        return 0 if args.action == "status" else 1
    state = ("empty" if not record["valid"] else
             "current" if record["sid"] == sid and record["geometry"] == geometry else "stale")
    print(f"card record: {state}" + (f" {record['geometry']}" if record["valid"] else ""))

    if args.action == "status":
        return 0
    if args.action == "record" and state == "current":
        print("nothing to write")
        return 0
    if args.action == "record":
        check_memory_size(geometry)
        if not any(sid) or all(word == 0xFFFFFFFF for word in sid):
            raise SystemExit("bird-dram-cache: invalid hardware ID; refusing to record")
    if args.action == "clear" and state == "empty":
        print("nothing to clear")
        return 0
    sector = offset // SECTOR * SECTOR
    if (offset + RECORD.size - 1) // SECTOR * SECTOR != sector:
        raise SystemExit("bird-dram-cache: record straddles a sector; refusing")
    old = bytes(spl[offset:offset + RECORD.size])
    new = bytearray(spl)
    new[offset:offset + RECORD.size] = pack_record(
        sid if args.action == "record" else None, geometry, old)
    if not egon_valid(new):
        raise SystemExit("bird-dram-cache: internal: checksum would change; refusing")
    write_sector(device, PRIMARY + sector, bytes(new[sector:sector + SECTOR]))
    try:
        with open("/proc/sys/vm/drop_caches", "w") as drop:
            drop.write("3")
    except OSError:
        pass
    if read_at(device, PRIMARY, SPL_MAX) != bytes(new):
        raise SystemExit("bird-dram-cache: readback mismatch; check the card before rebooting")
    print("recorded" if args.action == "record" else "cleared")
    return 0


if __name__ == "__main__":
    sys.exit(main())
