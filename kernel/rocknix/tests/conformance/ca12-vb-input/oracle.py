"""Independent mapping from ordinary RetroPad IDs to logical marker cells."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('stereo_oracle', Path(__file__).resolve().parent.parent / 'ca12-vb-video/oracle.py')
stereo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stereo)
# Public RetroPad and VB controller register mappings, no ROM decoding.
CELL = {8: 0, 0: 1, 11: 2, 10: 3, 7: 6, 6: 7, 5: 8, 4: 9, 3: 10, 2: 11}
CASES = (
    ((), 'neutral'),
    ((8,), 'press A'),
    ((8,), 'hold A'),
    ((8, 4), 'add up'),
    ((4,), 'release A'),
    ((6, 0), 'change to left+B'),
    ((6, 0), 'hold left+B'),
    ((), 'release'),
    ((11, 10), 'both triggers'),
    ((2, 3), 'select+start'),
    ((5,), 'down'),
    ((7,), 'right'),
    ((), 'release again'),
)

def expected_eye(eye, buttons):
    out = bytearray(stereo.expected_eye(eye))
    active = {CELL[b] for b in buttons}
    for y in range(192, 196):
        for x in range(48, 328):
            if (x - 48) // 20 in active and (x - 48) % 20 < 4:
                out[y*384+x] = 3
    return bytes(out)
