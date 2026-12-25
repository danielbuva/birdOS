#!/usr/bin/env python3
"""Does the locked part of kernel/bird-boot do what split.blood does?

step.c is asked for every count, result and kind of build. Then lock.c runs whole
(lock-host.c), from every situation, and has to end where the model's ends.

    python3 -B steps.py [--tree CHECKOUT]      needs blood in PATH, and a C compiler
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
NAMES = ("begin", "read", "uncounted", "back", "no-uboot")


def blood(test):
    return subprocess.run(["blood", "test", "--show-output", "-k", test], cwd=HERE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True).stdout


def model():
    said = blood("answers")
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


def rows(said):
    """(extlinux.conf, trial.conf, trial's word): where each kind of builds, count and failure ends"""
    return {tuple(map(int, at)): ends.split() for at, ends in re.findall(r"where (\d{3})((?: \S{5})+)", said)}


def whole(tree):
    """lock.c on this computer. Yields what is odd about the runs, and where they end."""
    boot = tree / "kernel/bird-boot"
    text = (boot / "lock.c").read_text()
    text, sums = re.subn(r"static u32 crc32\(.*?\n}\n", "", text, flags=re.S)
    text, flushes = re.subn(r"\tasm volatile\(.*?\);\n", "", text)
    assert (sums, flushes) == (1, 1) and "asm" not in text, "lock-host.c has to stand in for other instructions now"
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        (work / "lock.c").write_text(text)
        (work / "uboot.h").write_text("#define UBOOT_SECTOR 1024\n#define UBOOT_BYTES 4\n#define UBOOT_CRC 0x2144df1cu\n")
        subprocess.run(["cc", "-std=gnu11", "-w", "-O1", "-I", work, "-I", boot, f'-DLOCK_C="{work}/lock.c"', HERE / "lock-host.c",
                        boot / "step.c", boot / "choice.c", "-o", work / "lock"], check=True)
        def run(*how):
            return rows(subprocess.run([work / "lock", *map(str, how)], check=True, stdout=subprocess.PIPE, text=True).stdout)
        for gone, how in enumerate(("no file", "no LINUX line", "too long")):
            for place, read in enumerate(("folders", "finding", "selector", "START")):
                for there in (1, 0):
                    yield (how, read, there, 0), run(gone, place, there, 0)
        for bad in range(1, 6):
            for place, read in enumerate(("folders", "finding", "selector", "START")):
                yield ("no file", read, 1, bad), run(0, place, 1, bad)


def compare(tree):
    want, runs, wrong = rows(blood("where")), 0, 0
    assert len(want) == 45 and {len(ends) for ends in want.values()} == {500}
    for (how, read, there, bad), got in whole(tree):
        assert got.keys() >= want.keys() and len(got) == 63
        shown = 0
        for at, ends in got.items():
            for i, end in enumerate(ends):
                old, new, count, fails = i // 100, i // 20 % 5, i // 4 % 5, i % 4
                if bad and 1 not in (old, new):
                    continue
                if how != "no file" and 2 not in at[:2] or not fails & 1 and read != "folders" or at[2] == 4 and not there:
                    continue
                word = at[2]
                stuck = word > 4        # a trial's word that takes no change is no trial
                first, other = at[:2] if word != 1 else at[1::-1]
                build = first if first != 2 else other
                # A read that fails has to be reached, and the first try looks for BL31's tree before it reads.
                reached = read in ("folders", "finding") or (read, how) == ("selector", "no LINUX line") or build != 2 and (read == "selector" or bad or (old, new)[build] != 1)
                lost = not there and (not count or word in (1, 2))
                failed = lost or fails & 1 and reached
                expected = want[(*at[:2], 3 if stuck else word)][i & 2 | bool(failed) | i // 4 * 4]
                if stuck:
                    expected = f"{expected[:3]}{word - 4}{expected[4]}"
                runs += 1
                if end != expected:
                    wrong += 1
                    shown += 1
                    if shown <= 3:
                        print(f"extlinux.conf={'old new gone'.split()[at[0]]} trial.conf={'old new gone'.split()[at[1]]} trial={at[2]} "
                              f"old={old} new={new} count={count} fails={fails} ({how}, {read}, tree {there}, START {bad}): lock.c {end}, the model {expected}")
        if shown > 3:
            print(f"  and {shown - 3} more like these")
    print(f"{runs} whole runs, {wrong} end elsewhere")
    return wrong


parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("--tree", type=Path, default=HERE.parents[1])
tree = parser.parse_args().tree
want, got = model(), code(tree)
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
raise SystemExit(bool(wrong + compare(tree)))
