#!/usr/bin/env python3
"""core_model.py: the sequences are well formed, each has its control, and the reader
gives back known answers. An AArch64 compiler also builds and an emulator runs them."""
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "tools/a53"
sys.path.insert(0, str(TOOLS))
import core_model  # noqa: E402

with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    source = folder / "core-model.S"
    count = core_model.emit(source)
    text = source.read_text()
    names = re.findall(r'^n\d+: \.asciz "(.*)"$', text, re.M)
    assert len(names) == count == len(set(names)) and f"bird_test_count: .word {count}" in text
    assert "@" not in re.sub(r"//.*|%progbits", "", text), "a label was not filled in"
    known = set(names)
    for name in names:
        if name.startswith("pair/"):
            assert name.rsplit("/", 1)[0] + "/8" in known and name.rsplit("/", 1)[0] + "/24" in known, name
        if name.startswith("wait/") and name.endswith("/1") and "/flags/ccmp/" not in name:
            assert name[:-1] + "0" in known, name

    # A core on which a pair takes 1.5 cycles and a reader waits 2, 1 and 0.
    rows = [{"core_model": 1, "midr": "410fd034", "core": 3, "tests": 2}]
    for copies in (8, 24):
        rows.append({"test": f"pair/alu/ldr/{copies}", "loops": 10, "copies": copies, "cycles": 10 * (7 + 1.5 * copies)})
    for gap in range(3):
        for wait in (1, 0):
            rows.append({"test": f"wait/int/ldr/alu/{gap}/{wait}", "loops": 10, "copies": 8,
                         "cycles": 10 * 8 * (3 + gap + wait * (2 - gap))})
    (folder / "rows").write_text("".join(json.dumps(r) + "\n" for r in rows))
    head, tests = core_model.read(folder / "rows")
    assert head["midr"] == "410fd034"
    assert core_model.slopes(tests) == {("alu", "ldr"): 1.5}
    assert core_model.waits(tests) == {("int", "ldr", "alu"): {0: 2, 1: 1, 2: 0}}
    (folder / "other").write_text('{"test":"x"}\n')
    try:
        core_model.read(folder / "other")
    except ValueError:
        pass
    else:
        raise AssertionError("accepted rows of another program")

    cc = next((c for c in ("aarch64-linux-gnu-gcc", "aarch64-linux-gnu-gcc-14") if shutil.which(c)), None)
    if os.uname().machine == "aarch64":
        cc = shutil.which("cc")
    if cc:
        flags = [cc, "-O2", "-Wall", "-Wextra", "-Werror", "-static", "-mcpu=cortex-a53"]
        subprocess.run([*flags, TOOLS / "core-model.c", source, "-o", folder / "core-model"], check=True)
        subprocess.run([*flags, TOOLS / "why.c", "-o", folder / "why"], check=True)
        run = [] if os.uname().machine == "aarch64" else [shutil.which("qemu-aarch64") or shutil.which("qemu-aarch64-static")]
        if run == [None]:
            print("skip - no AArch64 emulator to run the sequences")
        else:
            out = subprocess.run([*run, folder / "core-model", "--dry", "1"], check=True, capture_output=True, text=True).stdout
            assert out == f"{count} sequences ran\n", out
    else:
        print("skip - no AArch64 compiler to build the sequences")
print(f"ok - {count} sequences, their controls and the reader")
