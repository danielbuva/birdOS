#!/usr/bin/env python3
"""Does board.blood say what a real kernel does?

    check.py LOG [LOG ...]

A LOG is the console of a start with "initcall_debug loglevel=8 log_buf_len=2M" on the kernel's line, in the emulator or on a
unit. random-delays.patch makes many orders out of one kernel (README.md). For every try of a driver in the table:

- one that was put off must have missed a supplier the table names,
- one that came up must have had all of them (a supplier can be used while its own try goes on),
- without added delays the first turns come in the table's order.

What the added delays put off by themselves doesn't count.
"""
from pathlib import Path
import re
import sys

TEXT = (Path(__file__).parent / "board.blood").read_text()
CONST = [m[0] for m in re.findall(r"^pub const (\w+): u8 = (\d+)u8$", TEXT, re.M)]
NAMES = dict(zip(CONST, re.findall(r'^    "(.*)",$', TEXT, re.M)))
NEEDS = {NAMES[who]: [NAMES[x] for x in re.findall(r"bit\((\w+)\)", needs)]
         for who, needs in re.findall(r"d\[(\w+)\.to_u64\(\)\] = Driver \{(.*)\}", TEXT)}
BESIDE = {NAMES[who] for who, rest in re.findall(r"d\[(\w+)\.to_u64\(\)\] = Driver \{(.*)\}", TEXT) if "beside" in rest}
ORDER = [NAMES[x] for part in re.findall(r"let (?:first|then|last): \[u8; \d+\] = \[(.*)\]", TEXT) for x in part.split(", ")]
TRY = re.compile(r"\[ *([\d.]+)\] probe of (\S+) returned (-?\d+) after (\d+) usecs")
# Always there in time, unless a test's delays put them off, so the model leaves them out. The planes hang on the display's bus.
AHEAD = {"300b000.pinctrl": ["3001000.clock"], "3002000.dma-controller": ["3001000.clock"], "backlight": ["300a000.pwm"],
         "6511000.lcd-controller": ["1100000.planes"]}


def starts(path):
    """A log can hold several starts, one after the other."""
    parts = path.read_text(errors="replace").split("Booting Linux on physical CPU")
    return [read(part) for part in parts if " probe of " in part]


def read(text):
    tries, delayed, there, added = [], [], {}, False
    for line in text.splitlines():
        if m := re.search(r"bird_delay_probe: (\S+) put off", line):
            delayed.append(m[1])
            added = True
        elif m := TRY.search(line):
            end, name, result = float(m[1]), m[2], int(m[3])
            if abs(result) == 517 and name in delayed:
                delayed.remove(name)
                continue
            tries.append((name, result, end - int(m[4]) / 1e6, end))
            if result == 0:
                there.setdefault(name, end)
    return tries, there, added


def main(logs):
    wrong = put_off = came_up = number = 0
    unused = {(who, x) for who, needs in NEEDS.items() for x in needs}
    for path, (tries, there, added) in ((path, start) for path in map(Path, logs) for start in starts(path)):
        number += 1
        begun = {name: begin for name, result, begin, _ in tries if result == 0}
        turns = [name for name in dict.fromkeys(name for name, *_ in tries) if name in ORDER and name not in BESIDE and name != "1100000.planes"]
        if not added and turns != [name for name in ORDER if name in turns]:
            wrong += 1
            print(f"{path}: the first turns come in another order: {' '.join(turns)}")
        for name, result, begin, end in tries:
            needs = NEEDS.get(name, [])
            if abs(result) == 517 and name in NAMES.values():
                put_off += 1
                missed = [x for x in needs + AHEAD.get(name, []) if there.get(x, 1e9) > begin]
                if not missed:
                    wrong += 1
                    print(f"{path}: {name} was put off at {end:.6f} with everything there")
                if len(missed) == 1:
                    unused.discard((name, missed[0]))
            elif result == 0:
                came_up += name in NEEDS
                for x in needs:
                    if begun.get(x, 1e9) > end:
                        wrong += 1
                        print(f"{path}: {name} came up at {end:.6f} without {x}")
    for who, x in sorted(unused):
        print(f"never the only reason in these logs: {who} waits for {x}")
    print(f"{number} starts, {put_off} tries put off, {came_up} came up, {wrong} don't fit")
    return wrong != 0 or not came_up


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) if len(sys.argv) > 1 else __doc__)
