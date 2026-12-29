#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordinary empty-slot row text, without a display, sockets or state operations."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which(os.environ.get("CC", "cc")) or shutil.which("clang")
if not CC:
    print("SKIP: needs a C compiler")
    sys.exit(77)

source = (ROOT / "tools/dsperate/bird_host.c").read_text()
rows = source.split("static void send_rows(", 1)[1].split("\nbool bird_host_menu(", 1)[0]
program = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include "bird_host.h"
struct menu_host { int unused; };
static void menu_row(const struct menu_host *m, const char *id, const char *label,
                     const char *value, const char *flags, const char *note) {
    (void)m;
    printf("%s\t%s\t%s\t%s\t%s\n", id, label, value, flags, note);
}
static void menu_send(const struct menu_host *m, const char *text) { (void)m; puts(text); }
static void menu_replaces(char *p, size_t n, time_t t) { (void)p; (void)n; (void)t; assert(0); }
static void menu_age(char *p, size_t n, const char *label, time_t t) { (void)p; (void)n; (void)label; (void)t; assert(0); }
static void slot_path(void *self, int slot, char *path, size_t size) {
    snprintf(path, size, "%s/empty-%d", (const char *)self, slot);
}
''' + "static void send_rows(" + rows + r'''
int main(int argc, char **argv) {
    assert(argc == 2);
    struct menu_host m = {0};
    struct bird_menu menu = {.states = true, .fast = -1, .slot_path = slot_path, .self = argv[1]};
    for (menu.slot = 0; menu.slot < 10; ++menu.slot) send_rows(&m, &menu);
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="bird-ds-empty.") as tmp:
    path = Path(tmp)
    (path / "rows.c").write_text(program)
    subprocess.run([CC, "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-Wall", "-Wextra", "-Werror",
                    f"-I{ROOT}/tools/dsperate", path / "rows.c", "-o", path / "rows"], check=True)
    empty = path / "empty"
    empty.mkdir()
    out = subprocess.check_output([path / "rows", empty], text=True, timeout=10).splitlines()
    expected = []
    for slot in range(10):
        expected.extend([f"save\tSAVE STATE\t{slot}\tk<\tTHIS SLOT IS EMPTY",
                         f"load\tLOAD STATE\t{slot}\tk<x\tTHIS SLOT IS EMPTY",
                         "reset\tRESTART GAME\t\t!\tUNSAVED PROGRESS WILL BE LOST",
                         "settings\tALL SETTINGS\t\t\tPICTURE, BUTTONS, CHEATS, THIS GAME'S OPTIONS",
                         "go"])
    assert out == expected, out[:5]
    assert not list(empty.iterdir())
for lang in ("de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh"):
    rows = (ROOT / "launcher/screen-text" / (lang + ".tsv")).read_text().splitlines()
    matches = [line.split("\t", 1)[1] for line in rows if line.startswith("THIS SLOT IS EMPTY\t")]
    assert len(matches) == 1 and matches[0].strip(), lang
print("ok - ten empty slots, unchanged row actions, nine existing translations")
