#!/usr/bin/env python3
"""P5: actual menu writer and native choice reader distinguish equal basenames."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang")
if not CC or sys.platform != "linux":
    print("SKIP: native launcher fixture needs Linux and clang")
    sys.exit(77)

# Use the actual reader section, before native provider activation (not
# needed for this ordinary settings-only test).
reader = (ROOT / "tools/system/bird-choice.h").read_text().split(
    "/* Another core has saves and states of its own")[0]
reader_program = r"""
#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "reader.h"
int main(void)
{
    char core[32], mode[16];
    read_choice("/storage/roms/GB/Original.bin", "GB", core, mode);
    assert(!strcmp(core, "mgba") && !strcmp(mode, "balanced") && !all_extras);
    read_choice("/storage/roms/GBA/Original.bin", "GBA", core, mode);
    assert(!strcmp(core, "arq_gba") && !strcmp(mode, "saver") && all_extras);
    return 0;
}
"""
with tempfile.TemporaryDirectory(prefix="bird-choice-identity-") as tmp:
    temp = Path(tmp)
    card = temp / "card"
    data = card / "storage/bird-data"
    state = data / "Bird/state"
    state.mkdir(parents=True)
    path = state / "play-choices"
    # Different platform defaults make the explicit opening/title decisions
    # meaningful in each original same-named record.
    gb_system = b"system:GB\tgambatte\tbalanced\textras\ttitle\n"
    gba_system = b"system:GBA\tmgba\tbalanced\tfastest\tresume\n"
    gb = b"/storage/roms/GB/Original.bin\tmgba\tperformance\tfastest\tresume\n"
    gba = b"/storage/roms/GBA/Original.bin\tarq_gba\tsaver\textras\ttitle\n"
    path.write_bytes(gb_system + gba_system + gb + gba)
    exe = temp / "choice"
    subprocess.run([CC, "-std=gnu11", "-O1", "-w", "-o", exe,
                    Path(__file__).with_name("game-choice-default-host.c")], check=True)
    subprocess.run([exe, card, "same-title"], check=True, timeout=20)
    expected = gb_system + gba_system + gba + gb.replace(b"performance", b"balanced")
    assert path.read_bytes() == expected
    (temp / "reader.h").write_text(reader)
    (temp / "read.c").write_text(reader_program)
    native = temp / "read"
    subprocess.run([CC, "-std=gnu11", "-O1", f'-DDATA="{data}"', "-I", temp,
                    "-o", native, temp / "read.c"], check=True)
    for _ in range(2):
        subprocess.run([native], check=True, timeout=10)
        assert path.read_bytes() == expected
print("PASS equal basenames, independent menu change, both native records on two reopens")
