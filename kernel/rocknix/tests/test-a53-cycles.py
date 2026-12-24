#!/usr/bin/env python3
"""cycles.py names the lines that cost most. With QEMU's plugin header, an AArch64
compiler and an emulator, cycles.c also has to agree with what handheld A measured.

QEMU_PLUGIN_HEADERS names the folder with qemu-plugin.h, QEMU_AARCH64 the emulator."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "tools/a53"
sys.path.insert(0, str(TOOLS))
import core_model  # noqa: E402
import cycles  # noqa: E402

# Cycles for one round of the loop on A, core 3, 2026-12-23. Both rounds agreed.
ON_A = {
    "loop/2/0": 1.02, "loop/2/4": 1.03, "loop/4/0": 2.02, "loop/4/4": 3.02, "loop/5/0": 3.03, "loop/8/4": 5.03, "loop/9/0": 5.02,
    "pair/alu/alu/24": 25.3, "pair/ldr/alu/24": 25.2, "pair/ldp/alu/24": 49.2, "pair/stp/alu/24": 25.3, "pair/ldr/ldr/24": 48.2,
    "pair/mul64/alu/24": 49.3, "pair/mul32/stp/24": 48.3, "pair/ldr_q/vadd/24": 73.2, "pair/ldr/vadd/24": 25.4,
    "pair/vadd/vadd/24": 49.3, "pair/vadd64/vadd64/24": 25.2,
    "wait/int/alu/alu/0/1": 17.3, "wait/int/ldr/alu/0/1": 25.3, "wait/int/alu/address/0/1": 25.4, "wait/int/ldr/address/0/1": 33.3,
    "wait/int/ldrb/address/0/1": 41.4, "wait/int/mul32/address/0/1": 49.4,
    "memory/load_cross8": 32.1, "memory/store_cross8": 16.1, "memory/store_cross16": 32.2, "memory/reload_same": 48.1,
    "memory/reload_wider": 80.2, "dispatch/own/4": 6.0, "dispatch/one/4": 9.0, "guess/random": 10.6,
    "copy/byte/0/0/0": 3086, "copy/eight/0/0/0": 398,
}


# Calls through code that a program writes and then changes, as emulators do. A call
# that took the place of another instruction still has to pair with its return.
CHANGED = """
#include <sys/mman.h>
int main(void) {
    unsigned *code = mmap(0, 4096, 7, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    unsigned text[] = {0xaa1e03e9, 0xd503201f, 0xd65f0120, 0xd65f03c0}; /* mov x9, x30; nop; ret x9; ret */
    for (int round = 0; round < 2; round++) {
        for (int i = 0; i < 4; i++) code[i] = text[i];
        __builtin___clear_cache((char *)code, (char *)(code + 4));
        for (volatile int i = 0; i < 20000; i++) ((void (*)(void))code)();
        text[1] = 0x94000002; /* bl to the last ret */
    }
    return 0;
}
"""


def said(function, *arguments):
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        function(*arguments)
    return text.getvalue()


with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    # One file with code at offset 0x1000 for address 0x401000, mapped at 0x7f0000001000.
    header = bytearray(0x2000)
    header[:5] = b"\x7fELF\x02"
    header[32:40] = (64).to_bytes(8, "little")
    header[54:56], header[56:58] = (56).to_bytes(2, "little"), (1).to_bytes(2, "little")
    header[64:68] = (1).to_bytes(4, "little")
    for at, value in ((72, 0x1000), (80, 0x401000), (96, 0x1000)):
        header[at:at + 8] = value.to_bytes(8, "little")
    program = folder / "program"
    program.write_bytes(header)
    out = folder / "run"
    out.with_suffix(".json").write_text(json.dumps({"cycles": 1000, "instructions": 900}))
    out.with_suffix(".maps").write_text(f"7f0000001000-7f0000002000 r-xp 00001000 00:00 1   {program}\n"
                                        "7ffff000-7ffff800 rw-p 00000000 00:00 0   [stack]\n")
    out.with_suffix(".lines").write_text("7f0000001000 100 100 0 -\n7f0000001004 100 400 300 address\n"
                                         "7f0000001100 60 60 0 -\n7f0000001100 40 40 0 -\n7fffff000000 1 1 0 -\n")
    cycles.functions = lambda path: [(0x401000, "slow(int)"), (0x401100, "quick")]
    found = cycles.read(out)[str(program)]
    assert found[0x401004] == (100, 400, 300, "address") and len(found) == 3
    lines = said(cycles.report, out, 5).splitlines()
    assert lines[1].split()[:2] == ["50.0%", "slow(int)"] and lines[1].endswith("address 60%"), lines
    assert lines[2].split()[:2] == ["10.0%", "quick"] and lines[2].endswith("busy"), lines
    try:
        cycles.show(out, "missing", 5)
    except SystemExit as error:
        assert "did not run" in str(error)
    else:
        raise AssertionError("a function that never ran was shown")

    headers = os.environ.get("QEMU_PLUGIN_HEADERS") or next((p for p in ("/usr/include", "/usr/include/qemu")
                                                             if Path(p, "qemu-plugin.h").exists()), None)
    emulator = os.environ.get("QEMU_AARCH64") or shutil.which("qemu-aarch64")
    cc = next((c for c in ("aarch64-linux-gnu-gcc", "aarch64-linux-gnu-gcc-14") if shutil.which(c)), None)
    if not (headers and emulator and cc and shutil.which("pkg-config")):
        print("skip - no QEMU plugin header, emulator or AArch64 compiler to compare the model with A")
    else:
        plugin, model = folder / "cycles.so", folder / "core-model"
        cycles.build(str(plugin), [headers])
        core_model.emit(folder / "core-model.S")
        subprocess.run([cc, "-O2", "-static", TOOLS / "core-model.c", folder / "core-model.S", "-o", model], check=True)

        def rounds(only, name):
            command = [emulator, "-plugin", f"{plugin},out={folder / name}", model, "--marks", "1", "--only", only]
            text = subprocess.run(command, check=True, capture_output=True, text=True).stdout.split("\n")
            marks = [int(x) for x in (folder / f"{name}.marks").read_text().split()]
            rows = [line.split() for line in text if line]
            assert len(marks) == 2 * len(rows)
            return {row[0]: (marks[2 * n + 1] - marks[2 * n]) / int(row[1]) for n, row in enumerate(rows)}

        for family in sorted({name.split("/")[0] for name in ON_A}):
            seen = rounds(family + "/", family)
            for name, real in ON_A.items():
                if name.startswith(family + "/"):
                    assert abs(seen[name] - real) < 0.35 + 0.05 * real, f"{name}: model {seen[name]:.2f}, A {real}"
        (folder / "changed.c").write_text(CHANGED)
        subprocess.run([cc, "-O2", "-static", folder / "changed.c", "-o", folder / "changed"], check=True)
        subprocess.run([emulator, "-plugin", f"{plugin},out={folder / 'changed-run'}", folder / "changed"], check=True)
        wrong = json.loads((folder / "changed-run.json").read_text())["wrong_guesses"]
        assert wrong < 8000, f"{wrong} wrong guesses: a changed instruction was taken for the old one"
        print(f"ok - the model agrees with A on {len(ON_A)} sequences")
print("ok - costs are found by function and by line")
