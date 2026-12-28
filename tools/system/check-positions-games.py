#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Our own test programs, laid out for check-positions-kept.py: OUT/EMULATOR/GAME.

usage: check-positions-games.py OUT

Everything is made here, so a set of positions with them can be kept and passed on. DOS needs
GNU as and ld for x86. An emulator that isn't listed needs a game or a BIOS from somewhere
else: add a folder with its name to OUT.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
GAMES = {       # emulator: files of the generators below
    "gambatte": "Frame.gb ZZTEST-count.gb", "mgba": "Frame.gba ZZTEST-count.gba", "arq_gba": "Frame.gba",
    "nestopia": "Frame.nes ZZTEST-count.nes", "snes9x": "Frame.sfc ZZTEST-count.sfc",
    "genesis_plus_gx": "Frame.md ZZTEST-count.md Frame.sms", "picodrive": "Frame.md ZZTEST-count.md Frame.sms",
    "gearsystem": "Frame.sms ZZTEST-count.sms", "beetle_pce_fast": "Frame.pce", "beetle_supergrafx": "Frame.pce",
    "vice_xvic": "vic20.prg", "vice_xplus4": "plus4.prg", "vice_x128": "c128.prg", "vice_xpet": "pet.prg",
    "quasi88": "bird-pc88.d88", "x1": "bird-x1.d88", "np2kai": "pc98.d88", "applewin": "bird.dsk", "dosbox_pure": "Frame.com",
    "vecx": "none.vec",
}


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        raise SystemExit(__doc__)
    out = Path(sys.argv[1])
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="positions-games-") as made:
        made = Path(made)
        core_tests = TOOLS / "cloud/core-tests"
        for command in ([TOOLS / "a53/frame_roms.py", made / "frames"], [HERE / "save-count/rom.py", "write", made / "count"],
                        [core_tests / "commodore.py", made / "commodore"], [core_tests / "z80-disks.py", made / "z80"],
                        [core_tests / "pc98-sam.py", made / "pc98"], [core_tests / "apple2.py", made / "apple2"],
                        [TOOLS / "a53/frame-roms/build-dos.py", made / "Frame.com"]):
            if subprocess.run([sys.executable, "-B", *command], stdout=subprocess.DEVNULL).returncode:
                print(f"not made: {command[0].name}", file=sys.stderr)
        (made / "none.vec").write_bytes(bytes(8192))       # an empty cartridge: the console's own first picture
        files = {p.name: p for p in made.rglob("*") if p.is_file()}
        for core, names in GAMES.items():
            for name in names.split():
                if name in files:
                    (out / core).mkdir(exist_ok=True)
                    shutil.copy(files[name], out / core / name)
    print(f"{sum(1 for p in out.rglob('*') if p.is_file())} games for {sum(1 for _ in out.iterdir())} emulators")


if __name__ == "__main__":
    main()
