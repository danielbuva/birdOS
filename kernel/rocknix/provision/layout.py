"""Local RG34XX-SP layout trials. All offsets are in 512-byte sectors."""
from dataclasses import dataclass
import struct

MIB = 2048
BOOT_MIB = 128
TRIAL_BOOT_MIB = 192
STORAGE = "Bird/runtime/storage.ext4"
LEGACY_STORAGE = "MUOS/runtime/ROCKNIX-STORAGE"


@dataclass(frozen=True)
class Partition:
    index: int
    start: int
    length: int
    kind: int

    def entry(self, base=0):
        # LBA addressing. Saturate the legacy CHS fields.
        return struct.pack("<B3sB3sII", 128 if self.index == 1 else 0,
                           b"\xfe\xff\xff", self.kind, b"\xfe\xff\xff",
                           self.start-base, self.length)


def geometry(layout, sectors, *, boot_mib=BOOT_MIB):
    if not 0 < sectors < 2**32:
        raise ValueError("outside MBR range")
    if type(boot_mib) is not int or (boot_mib != BOOT_MIB and
                                    (layout != "A" or boot_mib != TRIAL_BOOT_MIB)):
        raise ValueError("unsupported BIRD size for layout")
    boot = Partition(1, 16*MIB, boot_mib*MIB, 0x0c)
    parts = {"BIRD": boot}
    cursor = boot.start + boot.length
    number = 2
    if layout in ("B", "C"):
        parts["SYSTEM"] = Partition(2, cursor, 512*MIB, 0x83)
        cursor += 512*MIB
        number = 3
        if layout == "C":
            parts["inactive"] = Partition(3, cursor, 512*MIB, 0x83)
            cursor += 513*MIB  # first EBR
            number = 5
        length = (1024 if layout == "C" else 256)*MIB
        parts["STORAGE"] = Partition(number, cursor, length, 0x83)
        cursor += length + (MIB if layout == "C" else 0)
        number += 1
    elif layout == "control":
        # Reserve the previous p5 span without importing a vendor filesystem.
        parts["ROOTFS"] = Partition(5, 156*MIB, 8192*MIB, 0x83)
        cursor, number = 8348*MIB, 6
    elif layout != "A":
        raise ValueError("unknown layout")
    # Two full SYSTEMs, pack staging, extraction and data. Round down the tail.
    if sectors-cursor < (2048 if layout in ("A", "control") else 1024)*MIB:
        raise ValueError("insufficient staging space")
    parts["DATA"] = Partition(number, cursor, sectors-cursor, 7)
    return parts


def tables(parts):
    primary = {p.index: p.entry() for p in parts.values() if p.index < 5}
    records = {0: primary}
    if "inactive" in parts or "ROOTFS" in parts:
        data = parts["DATA"]
        if "ROOTFS" in parts:
            # Both EBRs must precede the contiguous p5 and p6 extents.
            storage = parts["ROOTFS"]
            start, next_ebr = 144*MIB, 145*MIB
        else:
            storage = parts["STORAGE"]
            start, next_ebr = storage.start-MIB, data.start-MIB
        end = data.start+data.length
        primary[4] = Partition(4, start, end-start, 15).entry()
        records[start] = {1: storage.entry(start),
                          2: Partition(2, next_ebr, end-next_ebr, 15).entry(start)}
        records[next_ebr] = {1: data.entry(next_ebr)}
    for sector, entries in records.items():
        block = bytearray(512)
        block[510:] = b"\x55\xaa"
        for slot, value in entries.items():
            block[446+16*(slot-1):446+16*slot] = value
        yield sector, block
