#!/usr/bin/env python3
"""A save goes from one emulator to the other and back, with the real cores
(docs/SAVE_CARRY.md).

    check.py CORES [WORD]    CORES holds CORE_libretro.so for this computer

Made-up cartridges fill their whole save memory with a pattern that names its
generation, and check it at the next start. Each case starts the cores A, A, B, B, A,
and bird-carry works in between as it does before a game. Every start must find
the generation of the one before it. Needs z80asm, binutils-m68k-linux-gnu,
binutils and a C compiler. The cores come from cores.sh's prepared sources, built
natively without the A53 disc code."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CORES = Path(sys.argv[1]).resolve()
WORD = sys.argv[2] if len(sys.argv) > 2 else ""
GB, MD, MS, GG, CD = (("gambatte", "mgba"), ("genesis_plus_gx", "picodrive"),
                      ("gearsystem", "genesis_plus_gx", "picodrive"), ("gearsystem", "genesis_plus_gx"),
                      ("genesis_plus_gx", "picodrive"))
LOGO = bytes.fromhex("CEED6666CC0D000B03730083000C000D0008111F8889000EDCCC6EE6DDDDD999"
                     "BBBB67636E0EECCCDDDC999FBBB9333E")


def game_boy(code, kind, ram, banks, size=0x20, mask=0xFF, mode=0, clock=0, color=0):
    rom = bytearray(code)
    rom[0x104:0x134], rom[0x134:0x13C], rom[0x143] = LOGO, b"BIRDCARY", color
    rom[0x147], rom[0x148], rom[0x149] = kind, 0, ram
    rom[0x150:0x155] = bytes([banks, size, mask, mode, clock])
    rom[0x14D] = (-sum(rom[0x134:0x14D]) - 25) & 255
    return rom


def mega_drive(code, start=0x200001, end=0x203FFF, flag=0xF8, kind=0x20, step=2, register=1,
               product=b"GM 00000000-00", title=b"BIRDCARY", header=True, chip=None, size=0x20000):
    rom, head = bytearray(code[:0x20000].ljust(size, b"\xff")), bytearray(b" " * 0x100)
    head[0:16], head[0x10:0x20] = b"SEGA MEGA DRIVE ", b"(C)BIRD 2026.DEC"
    head[0x20:0x50], head[0x50:0x80] = b"BIRDCARY".ljust(48), title.ljust(48)
    head[0x80:0x8E], head[0x90:0xA0] = product.ljust(14)[:14], b"J".ljust(16)
    head[0xA0:0xB0] = struct.pack(">4I", 0, size - 1, 0xFF0000, 0xFFFFFF)
    if header:
        head[0xB0:0xBC] = b"RA" + bytes([flag, kind]) + struct.pack(">2I", start, end)
    head[0xF0:0x100], rom[0x100:0x200] = b"JUE".ljust(16), head
    rom[0x200:0x20C] = struct.pack(">2I2H", start, end + (1 if step == 1 else 2), step, register)
    if chip:
        rom[0x210:0x224] = struct.pack(">2H2I3H", *chip) + b"\0\0"
    rom[0x18E:0x190] = struct.pack(">H", sum(struct.unpack(f">{(size - 512) // 2}H", rom[512:])) & 0xFFFF)
    return rom


def chip(product, title, mode, size, clock, data_in, data_out, rom=0x100000):
    return dict(product=product, title=title, chip=(mode, size, 0x200000, 0x200000, clock, data_in, data_out),
                register=0, size=rom, start=0x200001, end=0x200001, flag=0xE8, kind=0x40)


def forged(data, at, want):
    """Four bytes at `at` that give the whole file this CRC-32: the cores know five games by it."""
    data = bytearray(data)
    data[at:at+4] = bytes(4)
    clean, rows, x = zlib.crc32(data), {}, 0
    for i in range(32):
        one = bytearray(data)
        one[at + i // 8] ^= 1 << i % 8
        value, mark = zlib.crc32(one) ^ clean, 1 << i
        while value and value.bit_length() in rows:
            value, mark = value ^ rows[value.bit_length()][0], mark ^ rows[value.bit_length()][1]
        if value:
            rows[value.bit_length()] = value, mark
    left = want ^ clean
    while left:
        value, mark = rows[left.bit_length()]
        left, x = left ^ value, x ^ mark
    data[at:at+4] = x.to_bytes(4, "little")
    return data


def sega_8(code, small, banks, size, base=0x80, mode=0, crc=None):
    rom = bytearray(code.ljust(0x40000, b"\0"))
    rom[0x100:0x104] = bytes([banks, size, base, mode])
    rom[0x7FF0:0x8000] = b"TMR SEGA  " + bytes([0, 0, 0, 0, 0, 0x7C if small else 0x4C])
    return forged(rom, 0x3FFF0, crc) if crc else rom


def disc(region):
    data = bytearray(2048 * 400)
    data[0:16], data[0x100:0x110] = b"SEGADISCSYSTEM  ", b"SEGA MEGA DRIVE "
    data[0x120:0x150] = data[0x150:0x180] = b"BIRDCARY".ljust(48)
    data[0x180:0x18E], data[0x1F0:0x200] = b"GM 00000000-00", region.encode().ljust(16)
    data[0x20B] = {"J": 0xA1, "E": 0x64, "U": 0x7A}[region]
    return data


def cases(gb, md, sms):
    for name, args in (("mbc1-8k", (3, 2, 1)), ("mbc1-32k", (3, 3, 4, 0x20, 0xFF, 1)), ("mbc1-2k", (3, 1, 1, 8)),
                       ("mbc2", (6, 0, 1, 2, 0x0F)), ("mbc3-32k", (0x13, 3, 4)), ("mbc3-clock", (0x10, 3, 4, 0x20, 0xFF, 0, 1)),
                       ("mbc5-8k", (0x1B, 2, 1)), ("mbc5-32k", (0x1B, 3, 4)), ("mbc5-64k", (0x1B, 5, 8)),
                       ("mbc5-128k", (0x1B, 4, 16)), ("mbc5-rumble", (0x1E, 3, 4)), ("huc1", (0xFF, 3, 4, 0x20, 0xFF, 1))):
        yield "GB", name, "gb", game_boy(gb, *args), GB
    yield "GBC", "color-mbc5", "gbc", game_boy(gb, 0x1B, 3, 4, 0x20, 0xFF, 0, 0, 0x80), GB
    yield "GBC", "color-clock", "gbc", game_boy(gb, 0x10, 3, 4, 0x20, 0xFF, 0, 1, 0xC0), GB
    for name, args in (
            ("odd16k", {}), ("odd512", dict(end=0x2003FF)), ("odd64k", dict(end=0x20FFFF)),
            ("even", dict(start=0x200000, end=0x203FFE, flag=0xF0)),
            ("word64k", dict(start=0x200000, end=0x20FFFF, flag=0xE0, step=1)),
            ("word32k", dict(start=0x200000, end=0x207FFF, flag=0xE0, step=1)),
            ("no-header", dict(header=False)), ("large", dict(size=0x280000)),
            ("high", dict(start=0x3F0000, end=0x3FFFFF, step=1, flag=0xE0, register=0)),
            ("at-300000", dict(start=0x300001, end=0x303FFF)),
            ("lock-on", dict(header=False, size=0x400000, title=b"SONIC & KNUCKLES", product=b"GM MK-1563 -00")),
            ("chip-ea-1", chip(b"GM T-50396 -00", b"NHLPA Hockey '93", 7, 128, 6, 7, 7)),
            ("chip-ea-2", chip(b"GM T-50176 -00", b"RINGS OF POWER", 7, 128, 6, 7, 7)),
            ("chip-sega-1", chip(b"GM MK-1228 -00", b"GREATEST HEAVYWEIGHTS", 7, 128, 1, 0, 0)),
            ("chip-sega-2", chip(b"GM 00001211-00", b"MLBPA SPORTS TALK BASEBALL", 7, 128, 1, 0, 0)),
            ("chip-sega-3", chip(b"GM G-4060  -00", b"WONDERBOY IN MONSTERWORLD", 7, 128, 1, 0, 0)),
            ("chip-sega-4", chip(b"GM T-12046 -00", b"MEGAMAN THE WILY WARS", 7, 128, 1, 0, 0)),
            ("chip-jam", chip(b"GM T-081326-00", b"NBA JAM         ", 8, 256, 1, 0, 1, 0x200000))):
        yield "MD", name, "md", mega_drive(md, **args), MD
    for name, args in (("8k", (1, 0x20)), ("16k", (1, 0x40)), ("32k", (2, 0x40))):
        yield "MS", name, "sms", sega_8(sms, False, *args), MS
        yield "GG", name, "gg", sega_8(sms, True, *args), GG
    for crc in (0x36EBCD6D, 0x2DA8E943, 0x3D8D0DD6, 0xBB38CFD7, 0x578A8A38):
        yield "GG", f"chip-{crc:08x}", "gg", sega_8(sms, True, 1, 0, 0xC1, 1, crc), GG
    for region in "UEJ":
        yield "SEGACD", f"region-{region}", "iso", disc(region), CD


def assemble(tmp, name):
    obj, elf, out = tmp / f"{name}.o", tmp / f"{name}.elf", tmp / f"{name}.bin"
    tool = "m68k-linux-gnu-"
    subprocess.run([tool + "as", "-m68000", "--register-prefix-optional", "-o", obj, HERE / f"{name}.s"], check=True)
    subprocess.run([tool + "ld", "-Ttext", "0", "-o", elf, obj], check=True, stderr=subprocess.DEVNULL)
    subprocess.run([tool + "objcopy", "-O", "binary", "-j", ".text", elf, out], check=True)
    return out.read_bytes()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        data, bios, tool = tmp / "data", tmp / "bios", tmp / "bird-carry"
        (tmp / "run").mkdir()
        bios.mkdir()
        for name, extra in (("content-tuples.h", ()), ("content-others.h", ("others",))):
            with (tmp / name).open("w") as out:
                subprocess.run(["bash", ROOT / "tools/system/content-tuples.sh",
                                ROOT / "kernel/rocknix/stock-root/run-content.sh", *extra], stdout=out, check=True)
        subprocess.run([os.environ.get("CC", "cc"), "-O1", "-w", "-DCARRY_TEST", f'-DDATA="{data}"',
                        f'-DBIRD_RUN="{tmp}/run"', f"-I{ROOT}/apps/player", f"-I{ROOT}/tools/phone", f"-I{tmp}",
                        "-o", tool, ROOT / "tools/system/bird-carry.c", "-lz"], check=True)
        for name in ("gb", "sms"):
            subprocess.run(["z80asm", "-o", tmp / f"{name}.bin", HERE / f"{name}.asm"], check=True)
        gb, sms, md = (tmp / "gb.bin").read_bytes(), (tmp / "sms.bin").read_bytes(), assemble(tmp, "md")
        boot, head = bytearray(assemble(tmp, "cd").ljust(0x20000, b"\0")), bytearray(b" " * 0x100)
        head[0:16], head[0x20:0x2C], head[0x50:0x5C] = b"SEGA MEGA DRIVE ", b"SEGA-CD BOOT", b"SEGA-CD BOOT"
        head[0x80:0x8E], head[0xF0:0xF3], boot[0x100:0x200] = b"BR 00000000-00", b"JUE", head
        for region in "UEJ":
            (bios / f"bios_CD_{region}.bin").write_bytes(boot)

        def start(core, rom, title):
            saves, ram = data / f"Saves/{core}_p2/{title}", tmp / f"{rom.name}-{core}.ram"
            saves.mkdir(parents=True, exist_ok=True)
            done = 4 if title.startswith(("MD", "SEGACD")) else 2
            run = subprocess.run([sys.executable, HERE / "play.py", CORES / f"{core}_libretro.so", rom, saves, "9000", ram],
                                 capture_output=True, text=True, timeout=90, env=dict(os.environ, DONE=str(done), SYS=str(bios)))
            if run.returncode:
                return "failed", (run.stderr or str(run.returncode))[-200:]
            m = ram.read_bytes()
            word = {0xA5: "good", 0x5A: "none", 0xEE: "bad"}.get(m[0], hex(m[0]))
            return word if m[done] == 0x77 else "unfinished", m[2 if done == 4 else 1]

        def case(job):
            folder, name, ending, rom, first, second = job
            leaf = f"{name}-{first[:4]}-{second[:4]}.{ending}"
            title, last, said = f"{folder}/{leaf}", None, []
            path = tmp / "roms" / title
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(rom)
            for turn, core in enumerate((first, first, second, second, first)):
                if last and core != last:
                    run = subprocess.run([tool, folder, title, path, core, last], capture_output=True, text=True,
                                         env=dict(os.environ, ANSWERS="cc"))
                    kind = "both" if turn == 4 else "only-old"
                    if run.returncode or f"ASK {kind}" not in run.stdout or "Bird save carried" not in run.stdout:
                        said.append(f"bird-carry {run.returncode} {run.stdout.strip()}")
                last = core
                word, generation = start(core, path, title)
                said.append((word, generation))
            words = [s[0] if isinstance(s, tuple) else s for s in said]
            numbers = [s[1] for s in said if isinstance(s, tuple)]
            # The first start finds nothing. Each later one is one generation on.
            good = words == ["none"] + ["good"] * 4 and [n - numbers[1] for n in numbers[1:]] == [0, 1, 2, 3]
            shutil.rmtree(data / "Saves" / f"{first}_p2" / title, ignore_errors=True)
            return good, f"{folder} {leaf} {'ok' if good else said}"

        jobs = [(folder, name, ending, rom, a, b) for folder, name, ending, rom, cores in cases(gb, md, sms)
                for a in cores for b in cores if a != b and WORD in f"{folder} {name}"]
        bad = 0
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            for good, line in pool.map(case, jobs):
                bad += not good
                if not good or WORD:
                    print(line, flush=True)
        print(f"{len(jobs) - bad} of {len(jobs)} went there and back")
        return bad > 0 or not jobs


if __name__ == "__main__":
    sys.exit(main())
