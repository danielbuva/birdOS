#!/usr/bin/env python3
"""PSP cheats come from libretro-database (psp-cheats.py); no unlicensed pictures or codes come back."""
import lzma
from pathlib import Path
import re
import runpy

repo = Path(__file__).resolve().parents[3]
system = repo/"tools/system"
cheats = runpy.run_path(str(system/"psp-cheats.py"))

one = '''cheats = "4"
cheat0_desc = "___[General]___"
cheat0_code = "_L 0x00000000 0x00000000"
cheat1_desc = "Max  money"
cheat1_code = "_L 0x20000000 0x0000270F _L 0x20000004 0x00000001"
cheat2_desc = "Pick your value"
cheat2_code = "_L 0x20000008 0x000000XX"
cheat3_desc = "No code"
'''
made = cheats["convert"]([("A Game [US] [ULUS-10080].cht", one), ("Homebrew.cht", one),
                          ("A Game (Demo) [US] [ULUS10080].cht", 'cheat0_desc = "Extra"\ncheat0_code = "_L 0x1 0x2"')])
assert made == cheats["HEAD"] + ("_S ULUS-10080\n_G A Game (Demo)\n_C0 Extra\n_L 0x1 0x2\n"
                                 "_C0 Max money\n_L 0x20000000 0x0000270F\n_L 0x20000004 0x00000001\n"), made

kept = lzma.decompress((system/"psp-cheats.db.xz").read_bytes()).decode()
assert kept.startswith(cheats["HEAD"]) and "CC BY-SA 4.0" in cheats["HEAD"]
assert kept.count("\n_S ") > 2500
assert all(re.match(r"(#|_S [A-Z]{4}-\d{5}$|_G |_C0 |_L 0x[0-9A-Fa-f]{1,8} 0x[0-9A-Fa-f]{1,8}$)", line)
           for line in kept.splitlines())
assert "libretro-database" in (system/"credits.txt").read_text()
assert 'psp-cheats.db.xz >"$psp/PSP/Cheats/cheat.db"' in (system/"install-providers.sh").read_text()
assert " cheat.db " not in (system/"providers.sources").read_text()

# The build and the source bundle leave out the same borders, and keep the animated ones.
borders = re.compile(runpy.run_path(str(system/"source-bundle.py"))["BORDERS"])
for name in ("borders/img/snes-lttp.png", "borders/gb.cfg", "borders/gba-4k.cfg", "borders/nes-smb2-integer.cfg",
             "borders/snes-lttp.cfg", "borders/tv-integer.cfg"):
    assert borders.search("/top/"+name), name
for name in ("borders/animated-border/nes-border.cfg", "borders/animated-border/img-sfc/BTN_A.png",
             "effects/scanlines/img/scanlines1920x1080.png"):
    assert not borders.search("/top/"+name), name
assert "--exclude='*/borders/img'" in (system/"assets.sh").read_text()
