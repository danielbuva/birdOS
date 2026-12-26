#!/usr/bin/env python3
"""Host-only layout witnesses for the current alternate-core routes.

Original invented data; not an import utility, not emulator execution, and not
proof that a game's save transfers. Re-audit the pinned sources when a lock or
route changes. Save states and core-owned files are separate from SAVE_RAM.
"""
import re
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCKS = {
    "gambatte": "6924c76ba03dadddc6e97fa3660f3d3bc08faa94",
    "mgba": "0756cfb071bf1031b60777cfa02efa360a015c32",
    "gearsystem": "4819f8a7f2d3ba5c6d4562055bc5de0cdc612cbd",
    "genesis_plus_gx": "e48a37173350b5aec2a6431add7c1a625d1f28bf",
    "picodrive": "c4332d608c1005a46ce51236ade9894e0d32e52b",
    "fbneo": "09e45081253540b11199d44aa1f9b419e621c13c",
    "mame2003_plus": "5373e38e1091eb28f075513ecdc2575bafc8a5e3",
}
EXPECTED = {
    "GB": ("gambatte", {"mgba"}), "GBC": ("gambatte", {"mgba"}),
    "MD": ("genesis_plus_gx", {"picodrive"}),
    "SEGACD": ("genesis_plus_gx", {"picodrive"}),
    "MS": ("gearsystem", {"genesis_plus_gx", "picodrive"}),
    "GG": ("gearsystem", {"genesis_plus_gx"}),
    "CPS1": ("fbneo", {"mame2003_plus"}),
    "CPS2": ("fbneo", {"mame2003_plus"}),
    "FBNEO": ("fbneo", {"mame2003_plus"}),
    "NEOGEO": ("fbneo", {"mame2003_plus"}),
    "MAME": ("mame2003_plus", {"fbneo"}),
}


def routes(*args):
    out = subprocess.check_output(
        ["bash", "tools/system/content-tuples.sh",
         "kernel/rocknix/stock-root/run-content.sh", *args],
        cwd=ROOT, text=True)
    return [re.findall(r'"([^"]*)"', line) for line in out.splitlines()]


def check_routes():
    locks = {}
    for line in (ROOT / "tools/system/cores.lock").read_text().splitlines():
        fields = line.split()
        if len(fields) == 6 and fields[3] == ".":
            locks[fields[1]] = fields[5]
    assert all(locks.get(core) == rev for core, rev in LOCKS.items())
    primary = {row[0]: row for row in routes()}
    alt = {}
    for folder, _, core, frontend, save, state in routes("others"):
        assert frontend == "retroarch"
        assert save == core + "_p2" and state == core + "_p2_s1"
        assert primary[folder][4] != save
        alt.setdefault(folder, set()).add(core)
    assert {folder: (primary[folder][2], cores)
            for folder, cores in alt.items()} == EXPECTED


def marker(n):
    # Nonconstant asymmetric bytes, including the boundaries, for comparisons.
    return bytes((i * 17 + i // 251 + 3) % 256 for i in range(n))


def check_gameboy():
    # Gambatte cartridge.cpp:552-608 (banks of 8192); mGBA mbc.c:307-406.
    gambatte_sizes = [0, 8192, 8192, 32768, 131072, 131072]
    mgba_sizes = [0, 8192, 8192, 32768, 131072, 65536]
    for left, right in zip(gambatte_sizes, mgba_sizes):
        a, b = marker(left), marker(right)
        assert (a == b) == (left == right)
    # MBC2: full mapped bank vs mGBA's 512 nibbles in 256 bytes
    # (mgba src/gb/mbc/mbc.c:123-174); retain originals, do not convert.
    full_bank = marker(8192)
    packed_bank = bytes([0xB2]) + marker(255)
    assert (len(full_bank), len(packed_bank)) == (8192, 256)
    assert packed_bank[0] & 15 == 2 and packed_bank[0] >> 4 == 11
    # Different RTC representation: native uint64 baseTime vs 10 LE32
    # fields and LE64 timestamp. Even on LE hardware not interchangeable.
    epoch = 0x1122334455667788
    old_rtc = struct.pack("<Q", epoch)
    new_rtc = struct.pack("<10IQ", 2, 3, 4, 5, 0, 6, 7, 8, 9, 0, epoch)
    assert len(old_rtc) == 8 and len(new_rtc) == 48
    assert new_rtc[40:] == old_rtc and old_rtc != new_rtc


def check_sega():
    # Sega 32K mapper: same bank order across three providers. That does
    # not settle battery flags, unused tails or EEPROM/flash variants.
    banks = bytearray(marker(32768))
    banks[0], banks[16384], banks[-1] = 83, 71, 19
    for bank in (0, 1):
        for offset in (0, 1, 8191, 16383):
            gpgx = banks[(bank << 14) | offset]
            pico = banks[16384 * bank + offset]
            gear = banks[offset + (0x4000 if bank else 0)]
            assert gpgx == pico == gear
    # GPGX reports trimmed FF tail after run; Pico exposes allocation.
    # Different erased values, lengths and MD address origins are not a
    # single interchangeable raw format (MD RA header determines mapping).
    prefix = marker(1025) + b"\x12\x34"
    gpgx = prefix + b"\xff" * (65536 - len(prefix))
    pico = prefix + bytes(8192 - len(prefix))
    assert gpgx.rstrip(b"\xff") == prefix
    assert len(pico) == 8192 and gpgx != pico
    assert struct.pack("<H", 0x1234) != struct.pack(">H", 0x1234)
    # CD: internal BRAM and cart data have distinct ownership; the
    # PicoDrive libretro combined buffer is not a proven full CD export.
    internal, cart = marker(8192), marker(65536)
    assert len(internal + cart) == 0x12000
    assert internal != cart
    # Gearsystem's 93C46 EEPROM and Iratahack flash are not Sega SRAM.
    assert len({0x80, 0x8000, 0x80000}) == 3


def check_arcade():
    # CPS matching 6 address-bit x 16-bit EEPROM; FBNeo eeprom.cpp:219-225,
    # MAME machine/eeprom.c:225-229. Big-endian words match bytewise.
    words = [0x1234 + i * 37 for i in range(64)]
    fbneo = bytes(b for v in words for b in (v >> 8, v & 255))
    mame = struct.pack(">64H", *words)
    assert len(fbneo) == len(mame) == 128 and fbneo == mame
    assert fbneo != struct.pack("<64H", *words)
    # NeoGeo: driver-owned .fs vs .nv, plus separate memory cards.
    assert len(marker(0x10000)) != len(marker(0x2000))
    raw_card = marker(0x800)
    # Illustrative headered vs raw container, not a valid FC1 file.
    assert len(bytes(32) + raw_card) != len(raw_card)
    # Same file length alone cannot prove driver range order.
    a, b = marker(13), marker(19)
    assert len(a + b) == len(b + a) and a + b != b + a


if __name__ == "__main__":
    check_routes()
    check_gameboy()
    check_sega()
    check_arcade()
    print("host: 11 systems, 12 alternate routes, 7 locked cores; "
          "invented GB, Sega and arcade layout witnesses pass")
