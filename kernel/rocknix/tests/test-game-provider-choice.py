#!/usr/bin/env python3
"""P6: ordinary provider selection and generated save namespace, no game launch."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: native path fixture needs Linux and compiler")
    sys.exit(77)
# Extract only the existing identity and read helpers, not admission,
# driver, lifecycle or any code that opens a physical device.
run_source = (SYSTEM / "bird-run.h").read_text()
owner_source = (SYSTEM / "bird-owner.h").read_text()
load, = re.findall(r"static ssize_t load\(const char \*path, char \*text, size_t size\)\n\{.*?\n\}", run_source, re.S)
paths, = re.findall(r"static bool save_paths\(struct game \*g\)\n\{.*?\n\}", run_source, re.S)
title, = re.findall(r"static bool plain_title\(char \*title\)\n\{.*?\n\}", owner_source, re.S)
program = r"""
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#define ROMS "/storage/roms/"
#define SAVE_PROFILE DATA "/Bird/state/save-profile"
#define SECOND_MARK "/.sd2/"
#define AS_MARK "/.as/"
struct tuple { const char *folder, *platform, *core, *program, *saves, *states; };
static const struct tuple tuples[] = {
#include "tuples.h"
};
static const struct tuple other_tuples[] = {
#include "others.h"
};
struct game {
    const struct tuple *tuple;
    char path[4096], saves[4096], states[4096];
    enum { RETROARCH, DS } app;
};
/* Only the two verified generated tuple identities are declared available.
 * This is not the actual provider signature/mount or core availability check. */
static bool core_there(const char *core) { return !strcmp(core, "mgba"); }
static bool dsperate_wanted(const char *core) { (void)core; return false; }
static const struct tuple dsperate_tuple = {0};
#include "path-helpers.h"
#include "bird-choice.h"
int main(void)
{
    const struct tuple *base = NULL;
    for (unsigned i = 0; i < sizeof tuples / sizeof *tuples; i++)
        if (!strcmp(tuples[i].folder, "GB"))
            base = &tuples[i];
    assert(base);
    struct game g = {.tuple = base, .app = RETROARCH};
    strcpy(g.path, ROMS "GB/Original.gb");
    apply_choice(&g);
    assert(save_paths(&g));
    printf("%s\n%s\n%s\n", g.tuple->core, g.saves, g.states);
    return 0;
}
"""
with tempfile.TemporaryDirectory(prefix="bird-provider-choice-") as tmp:
    temp = Path(tmp)
    data = temp / "data"
    state = data / "Bird/state"
    state.mkdir(parents=True)
    (state / "save-profile").write_text("bird-saves-v1\n")
    # Existing project generator uses an internal disposable directory and
    # a complete ordinary managed profile, then emits only tuple declarations.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BIRD_", "RAD_"))}
    for filename, args in (("tuples.h", []), ("others.h", ["others"])):
        result = subprocess.run(["bash", SYSTEM / "content-tuples.sh",
                                 ROOT / "kernel/rocknix/stock-root/run-content.sh", *args],
                                check=True, capture_output=True, text=True, env=env, timeout=20)
        (temp / filename).write_text(result.stdout)
    (temp / "path-helpers.h").write_text("\n".join((load, title, paths)) + "\n")
    (temp / "main.c").write_text(program)
    exe = temp / "provider"
    subprocess.run([CC, "-std=gnu11", "-O1", f'-DDATA="{data}"',
                    "-I", temp, "-I", SYSTEM, "-o", exe, temp / "main.c"], check=True)
    choice = state / "play-choices"
    other = b"/storage/roms/GBA/Another.gba\tarq_gba\tsaver\n"
    results = {}
    for core in ("gambatte", "mgba", "gambatte"):
        record = f"/storage/roms/GB/Original.gb\t{core}\tbalanced\n".encode() + other
        choice.write_bytes(record)
        result = subprocess.run([exe], check=True, capture_output=True, text=True, timeout=10)
        actual, saves, states = result.stdout.splitlines()
        assert actual == core
        expected = (str(data / "Saves" / (core + "_p2") / "GB/Original.gb"),
                    str(data / "States" / (core + "_p2_s1") / "GB/Original.gb"))
        assert (saves, states) == expected
        assert choice.read_bytes() == record
        if core in results:
            assert results[core] == (saves, states)
        results[core] = (saves, states)
    assert set(results["gambatte"]).isdisjoint(results["mgba"])
    # Pure selection/path decision does not create save files/directories.
    assert not (data / "Saves").exists() and not (data / "States").exists()
print("PASS generated provider tuples, original -> alternate -> original path identity, settings untouched")
