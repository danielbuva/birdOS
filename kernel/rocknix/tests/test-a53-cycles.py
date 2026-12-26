#!/usr/bin/env python3
"""cycles.py names the lines that cost most. With QEMU's plugin header, an AArch64
compiler and an emulator, cycles.c also has to agree with what handheld A measured.

QEMU_PLUGIN_HEADERS names the folder with qemu-plugin.h, QEMU_AARCH64 the emulator."""
import contextlib
import io
import gzip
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

    # cycles.py start: a kernel at 0x1000 with three functions, one initcall table and a start of 3 ms.
    system_map, image = folder / "System.map", folder / "Image"
    system_map.write_text("1000 T _text\n1000 T _stext\n1000 T one\n1040 T two\n1050 t three\n1090 T _etext\n"
                          "2000 D __initcall_start\n2000 d entry\n2008 D __initcall_end\n"
                          "3000 T _sinittext\n3000 t first_init\n3010 t second_init\n3040 T _einittext\n")
    table = bytearray(0x1008)
    table[0x1000:0x1004] = (0x3000 - 0x2000).to_bytes(4, "little", signed=True)
    table[0x1004:0x1008] = (0x1050 - 0x2004).to_bytes(4, "little", signed=True)
    image.write_bytes(table)
    code, names = cycles.symbols(system_map)
    calls = cycles.initcalls(image, names)
    assert calls == [0x3000, 0x1050], calls
    moved = [line.split() for line in cycles.in_order(code, names, ["three", "second_init"]).splitlines()]
    assert moved == [["1000", "1040", "1040"], ["1040", "1050", "1080"], ["1050", "1090", "1000"],
                     ["3000", "3010", "3030"], ["3010", "3040", "3000"]], moved
    archive = subprocess.run(["cpio", "-it", "--quiet"], input=gzip.decompress(cycles.smallest_archive()),
                             stdout=subprocess.PIPE, check=True).stdout if shutil.which("cpio") else b"init\n"
    assert archive == b"init\n", archive
    out = folder / "start"
    ms = cycles.MHZ * 1000
    out.with_suffix(".json").write_text(json.dumps({
        "cycles": 3 * ms, "instructions": 2_000_000, "code_far": 1000, "code_next": 10, "data_far": 5, "data_next": 6,
        "steps": [[0x3000, ms, 1], [0x1050, 2 * ms, 1], [0x1040, 5, 1], [0x3010, 0, 0]]}))
    out.with_suffix(".lines").write_text(f"1000 10 {ms} 0 -\n1044 1000 {2 * ms} {ms} load_miss\n200 1 7 0 -\n")
    lines = said(cycles.told, out, system_map, calls, 5, 3).splitlines()
    assert lines[0].startswith("3.00 ms for 2.0 million"), lines
    assert lines[1] == "lines from memory: code 1,000 and 10 beside another, data 5 and 6", lines
    assert lines[2].split() == ["2.00", "ms", "1k", "two", "load_miss", "50%"], lines
    assert any(line.split()[-3:] == ["two", "first", "ran"] for line in lines), lines
    assert lines[-1].split()[:4] == ["1.00", "ms", "initcall", "first_init,"] and lines[-1].endswith("at 1.00"), lines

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

        # Ignore setup and exit. A missing or extra marker must not give a count.
        (folder / "window.c").write_text(r"""
int main(int argc, char **argv) {
    if (argc == 4) { __asm__ volatile("hint #42\nhint #42"); return 0; }
    if (argc == 5) return 0;
    if (argc == 3) __asm__ volatile("hint #42");
    if (argc == 2) __asm__ volatile("hint #42");
    else __asm__ volatile("hint #42\nnop\nnop\nhint #42");
    return 0;
}
""")
        subprocess.run([cc, "-O2", "-static", folder / "window.c", "-o", folder / "window"], check=True)
        for extra in range(5):
            path = folder / f"window{extra}"
            run = subprocess.run([emulator, "-plugin", f"{plugin},out={path},window=on", folder / "window",
                                  *(["extra"] * extra)], check=True, capture_output=True, text=True)
            if extra:
                assert not path.with_suffix(".json").exists() and "expected two markers" in run.stderr
            else:
                totals = json.loads(path.with_suffix(".json").read_text())
                assert totals["window_markers"] == 2 and totals["instructions"] == 2

        # Eight consecutive lines each of code and data. Only the code
        # after the opening marker and the eight loads enter the caches.
        (folder / "rows.c").write_text(r"""
static char data[8 * 64] __attribute__((aligned(64)));
int main(void) {
    char *p = data;
    __asm__ volatile(".balign 64\nhint #42\n.rept 8\nldr x9, [%0], #64\n.endr\n"
                     ".rept 119\nnop\n.endr\nhint #42" : "+r"(p) : : "x9", "memory");
    return 0;
}
""")
        subprocess.run([cc, "-O2", "-static", folder / "rows.c", "-o", folder / "rows"], check=True)
        subprocess.run([emulator, "-plugin", f"{plugin},out={folder / 'rows'},window=on", folder / "rows"], check=True)
        row = json.loads((folder / "rows.json").read_text())
        assert row["instructions"] == 127
        assert (row["code_far"], row["code_next"]) == (5, 3), row
        assert (row["data_far"], row["data_next"]) == (3, 5), row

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
