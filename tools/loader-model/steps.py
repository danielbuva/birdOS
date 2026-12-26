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
NAMES = ("begin", "read", "uncounted", "back", "no-uboot", "spare", "back-spare")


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
        for count in range(6):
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


def rows(said, digits):
    """(rule, extlinux.conf, trial.conf, trial's word): where each kind of builds, count and failure ends"""
    return {tuple(map(int, at)): ends.split() for at, ends in re.findall(rf"where (\d{{{digits}}})((?: \S{{6}})+)", said)}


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
        for gone, how in enumerate(HOW):
            for place, read in enumerate(READS):
                for there in (1, 0):
                    for bad in range(1, 6) if there and not gone else (1,):
                        for kept in range(8) if bad == 1 else (0, 5):
                            for word in range(3) if kept == 5 else (1,):
                                said = subprocess.run([work / "lock", *map(str, (gone, place, there, bad, kept, word))],
                                                      check=True, stdout=subprocess.PIPE, text=True)
                                yield (how, read, there, bad, kept, word), rows(said.stdout, 3)


HOW = ("no file", "damaged", "too long", "KERNEL")     # the last two are a person's, and U-Boot's
READS = ("folders", "finding", "selector", "START", "START but the spare's", "selector but the spare's")
GONE, NO_START, DAMAGED = 2, 1, 5
FAILED, DEAD, STUCK, STUCK_TRIED, COUNT_STUCK, COUNT_STUCK_TRY = range(3, 9)      # lock-host.c's words


def model_end(want, at, kinds, count, fails, how, read, there, kept, promised):
    """Where the model ends for one run."""
    first, other, word = at
    dead = word == DEAD or word == COUNT_STUCK and not count
    armed = word == 1 or word == COUNT_STUCK_TRY
    fresh = not count or word in (1, 2, COUNT_STUCK_TRY)        # starts as if none before it had failed
    if armed:
        first, other = other, first
    kinds, spare, persons = list(kinds), max(kept - 4, 0), how in HOW[2:]
    straight = count == 3 and not fresh and not dead        # to the spare, and the build's own files are not looked at
    if first == GONE and persons or first == GONE and other == GONE and how == "damaged":
        texts = how != "too long"
    else:
        texts = first != GONE or other != GONE or how == "damaged"
    if persons and first == GONE:
        # A person's selector is U-Boot's: as a build without START, and there is no other and no spare.
        first = other = int(armed)
        kinds[first] = NO_START
        spare *= straight
    elif persons and other == GONE:
        other = first
    build = first if first != GONE else other
    if count == 2 and not fresh and not dead and fails & 1 and read == READS[5] and how == HOW[0] and other == GONE != first:
        # One can't be read and one isn't there: at this count that is as if none were.
        first, fails, promised = GONE, fails & 2, 1
    # A read that fails has to be reached. Only a first try looks for BL31's tree, and takes a lost one for a failed read.
    reached = {"folders": True, "finding": True, "selector": texts, READS[5]: texts}.get(read, build != GONE and kinds[build] != NO_START)
    failed = not there and fresh and not dead or fails & 1 and reached
    if fails & 1 and (read not in READS[4:] or read == READS[5] and reached and not straight):
        spare = 0       # it fails when the spare is read, or no selector promised a START
    if build != GONE and promised != 1 and not straight:
        spare = 0
    if promised == 1:
        kinds = [DAMAGED if kind == NO_START else kind for kind in kinds]
    row = {STUCK: FAILED, STUCK_TRIED: FAILED, COUNT_STUCK: 5, COUNT_STUCK_TRY: 6}.get(word, word)
    if armed:
        first, other = other, first
    end = want[spare, first, other, row][((kinds[0] * 6 + kinds[1]) * 6 + count) * 4 + (fails & 2) + bool(failed)]
    return f"{end[:4]}{word - 4}{end[5]}" if word in (STUCK, STUCK_TRIED) else end


def compare(tree):
    want, runs, wrong = rows(blood("where"), 4), 0, 0
    assert len(want) == 4 * 63 and {len(ends) for ends in want.values()} == {864}
    names = "old new gone".split()
    for (how, read, there, bad, kept, word), got in whole(tree):
        assert len(got) == 81 and {len(ends) for ends in got.values()} == {864}
        shown = 0
        for at, ends in got.items():
            if how != "no file" and GONE not in at[:2]:
                continue
            for i, end in enumerate(ends):
                old, new, count, fails = i // 144, i // 24 % 6, i // 4 % 6, i % 4
                if not fails & 1 and read != "folders" or bad > 1 and 5 not in (old, new):
                    continue
                runs += 1
                model = model_end(want, at, (old, new), count, fails, how, read, there, kept, word)
                if end != model:
                    wrong += 1
                    shown += 1
                    if shown <= 2 and wrong < 1000:
                        print(f"extlinux.conf={names[at[0]]} trial.conf={names[at[1]]} trial={at[2]} old={old} new={new} count={count} fails={fails} "
                              f"({how}, {read}, tree {there}, START {bad}, spare {kept}, word {word}): lock.c {end}, the model {model}")
    print(f"{runs} whole runs, {wrong} end elsewhere")
    return wrong


parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("--tree", type=Path, default=HERE.parents[1])
tree = parser.parse_args().tree
want, got = model(), code(tree)
assert {key[0] for key in got} == set(NAMES) and max(key[1] for key in got) == 255
wrong = 0
for (name, count, result, alone), answer in sorted(got.items()):
    # Counts above 5 can only be another program's. They have to count as 5 does.
    expected = want[name, min(count, 5), result, alone]
    if expected[1] == 6 and count > 5:
        expected = expected[0], count + 1
    if answer != expected:
        wrong += 1
        if count < 6:
            print(f"{name} count={count} result={result} alone={alone}: step.c says {answer}, the model {expected}")
print(f"{len(got)} answers, {wrong} differ")
raise SystemExit(bool(wrong + compare(tree)))
