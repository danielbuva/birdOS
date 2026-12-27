#!/usr/bin/env python3
"""Every look's sounds (tools/look/sounds.py) pass the rules a package is held to,
and every look that has a set ships it."""
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT/"tools/look"), str(ROOT/"kernel/rocknix/provision")]
import sounds as s
import themes as t

for look in s.LOOKS:
    with tempfile.TemporaryDirectory() as tmp:
        s.write(look, Path(tmp)/"sounds")
        assert t.sound_bank(Path(tmp), look), look
        # One independent set of samples checks every file in this package.
        expected = s.sounds(look)
        paths = list((Path(tmp)/"sounds").iterdir())
        assert {path.stem for path in paths} == expected.keys(), look
        for path in paths:
            values = expected[path.stem]
            assert path.read_bytes() == s.wav(values), (look, path.stem)
            assert max(map(abs, values)) <= t.SOUND_PEAK, (look, path.stem)
            assert abs(values[0]) < 400 and abs(values[-1]) < 100, f"{look} {path.stem} starts or ends with a step"
    build = (ROOT/"apps"/look/"build.sh").read_text()
    assert f'tools/look/sounds.py" {look} "$out/sounds"' in build, f"apps/{look}/build.sh leaves its sounds out"
    assert f"id\t{look}\n" in (ROOT/"apps"/look/"app.tsv").read_text()
print(f"ok - {len(s.LOOKS)} looks' sounds fit the rules")
