#!/usr/bin/env python3
"""Does kernel/bird-boot/step.c answer as split.blood does? Every count, result and kind of build.

    python3 -B steps.py [--tree CHECKOUT]      needs blood in PATH, and a C compiler
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
NAMES = ("begin", "read", "uncounted", "back", "no-uboot")


def model():
    said = subprocess.run(["blood", "test", "--show-output", "-k", "answers"], cwd=HERE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True).stdout
    rows = dict(re.findall(r"answers (\d)((?: \d[\d-])+)", said))
    assert len(rows) == len(NAMES), said
    answers = {}
    for what, name in enumerate(NAMES):
        cells = iter(rows[str(what)].split())
        for count in range(5):
            for result in (0, -1, -2):
                for alone in (0, 1):
                    cell = next(cells)
                    answers[name, count, result, alone] = (int(cell[0]), -1 if cell[1] == "-" else int(cell[1]))
    return answers


def code(tree):
    boot = tree / "kernel/bird-boot"
    with tempfile.TemporaryDirectory() as work:
        program = Path(work) / "steps"
        files = [boot / name for name in ("check/test-files.c", "check/first-files.c", "files.c", "choice.c", "step.c")]
        subprocess.run(["cc", "-std=gnu11", "-w", "-I", boot, *files, "-o", program], check=True)
        said = subprocess.run([program, "steps"], check=True, stdout=subprocess.PIPE, text=True).stdout
    answers = {}
    for line in said.splitlines():
        asked, answer = line.split(": ")
        name, *numbers = asked.split()
        answers[(name, *map(int, numbers))] = tuple(map(int, answer.split()))
    return answers


parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("--tree", type=Path, default=HERE.parents[1])
want, got = model(), code(parser.parse_args().tree)
assert {key[0] for key in got} == set(NAMES) and max(key[1] for key in got) == 255
wrong = 0
for (name, count, result, alone), answer in sorted(got.items()):
    # Counts above 4 can only be another program's. They have to count as 4 does.
    expected = want[name, min(count, 4), result, alone]
    if answer != expected:
        wrong += 1
        if count < 5:
            print(f"{name} count={count} result={result} alone={alone}: step.c says {answer}, the model {expected}")
print(f"{len(got)} answers, {wrong} differ")
raise SystemExit(bool(wrong))
