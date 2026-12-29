#!/usr/bin/env python3
"""Every look's sounds (tools/look/sounds.py) pass the rules a package is held to,
and every look that has a set ships it."""
import array
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT/"tools/look"), str(ROOT/"kernel/rocknix/provision")]
import sounds as s
import tunes as m
import themes as t

for look in s.LOOKS:
    with tempfile.TemporaryDirectory() as tmp:
        s.write(look, Path(tmp)/"sounds")
        bank = t.sound_bank(Path(tmp), look)
        assert bank, look
        if look in m.TUNES:
            assert bank.endswith(t.tune_data(m.TUNES[look]())), f"{look}: its tune is left out"
        # One independent set of samples checks every file in this package.
        expected = s.sounds(look)
        paths = [p for p in (Path(tmp)/"sounds").iterdir() if p.name != t.TUNE_FILE]
        assert {path.stem for path in paths} == expected.keys(), look
        for path in paths:
            values = expected[path.stem]
            assert path.read_bytes() == s.wav(values), (look, path.stem)
            assert max(map(abs, values)) <= t.SOUND_PEAK, (look, path.stem)
            assert abs(values[0]) < 400 and abs(values[-1]) < 100, f"{look} {path.stem} starts or ends with a step"
    build = (ROOT/"apps"/look/"build.sh").read_text()
    assert f'tools/look/sounds.py" {look} "$out/sounds"' in build, f"apps/{look}/build.sh leaves its sounds out"
    assert f"id\t{look}\n" in (ROOT/"apps"/look/"app.tsv").read_text()
# The player's own check takes every tune, and it sounds. The same code as on a handheld.
cc = shutil.which("clang") or shutil.which("gcc")
if cc:
    with tempfile.TemporaryDirectory() as tmp:
        program = Path(tmp)/"listen"
        subprocess.run([cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-o", program,
                        ROOT/"tools/look/listen.c"], check=True)
        for look, make in m.TUNES.items():
            (Path(tmp)/"tune").write_bytes(t.struct.pack("<8s24s9I", b"BSOUNDS1", look.encode(), *[0]*9) + make())
            out = subprocess.run([program, Path(tmp)/"tune", "6"], stdout=subprocess.PIPE, check=True).stdout
            values = array.array("h", out)
            assert len(values) == 2*6*48000 and 1000 < max(map(abs, values)) < 8192, f"{look}: its tune's level"
else:
    print("skip - the tunes through the player: no C compiler")

assert set(m.TUNES) <= set(s.LOOKS), "a tune for a look without sounds would never be written"
assert len({f() for f in m.TUNES.values()}) == len(m.TUNES), "two looks share a tune"
assert len(m.VOICES) == t.TUNE_VOICES
print(f"ok - {len(s.LOOKS)} looks' sounds fit the rules, {len(m.TUNES)} with a tune of their own")
