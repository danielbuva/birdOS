#!/usr/bin/env python3
"""Every language's words for screens and apps can be drawn (docs/LANGUAGES.md):
no character is without a letter, and the C that draws finds each glyph and
each text in the file the generator writes. Waiting languages too."""
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("menu", ROOT/"generate-launcher-menu.py")
menu = importlib.util.module_from_spec(spec)
sys.modules["menu"] = menu
spec.loader.exec_module(menu)

HOST = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
static const u8 label_font[96][7];
static void rectangle(int x, int y, int w, int h, u32 c) { (void)x; (void)y; (void)w; (void)h; (void)c; }
static void label_character(int x, int y, u8 c, int s, u32 k) { (void)x; (void)y; (void)c; (void)s; (void)k; }
#include "bird-words.h"
int main(int argc, char **argv) {
    static char file[1 << 18];
    FILE *in = fopen(argv[1], "rb");
    long size = (long)fread(file, 1, sizeof(file), in);
    u32 rows[12];
    if (argc < 2 || !words_file(file, size)) return 1;
    /* Each code on the command line has its rows; its neighbours answer too. */
    for (int i = 2; i < argc; i++) {
        char *want;
        u32 code = (u32)strtoul(argv[i], &want, 16);
        int n = words_rows(code, rows);
        if (n != atoi(want + 1)) { printf("U+%04X has %d rows\n", code, n); return 2; }
    }
    if (words_rows(1, rows) || words_rows(0xfffe, rows)) return 3;
    puts(words_of("GOODBYE"));
    return 0;
}
"""
CYRILLIC_AS_LATIN = "\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0425"

table = menu.glyphs()
compiler = shutil.which("cc") or shutil.which("clang")
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    (folder/"host.c").write_text(HOST)
    subprocess.run([compiler, "-O1", "-Wall", "-Werror", "-Wno-unused-function", "-I", ROOT/"launcher",
                    folder/"host.c", "-o", folder/"host"], check=True)
    for path in sorted(menu.SCREENS.glob("*.tsv")):
        words = menu.screen_words(path.stem)
        used = {c for said in words.values() for c in said}
        lost = sorted(c for c in used if not (" " <= c <= "~" or "\u00c0" <= c <= "\u00ff"
                      or c in "\u00bf\u00a1\u201c\u201d" + CYRILLIC_AS_LATIN or c in table))
        assert not lost, (path.stem, "no letter for", lost)
        (folder/"file").write_bytes(menu.language_file([1], ["A"], words))
        codes = [f"{ord(c):x}:{len(table[c])}" for c in sorted(used) if c in table]
        out = subprocess.run([folder/"host", folder/"file", *codes], capture_output=True, text=True)
        assert out.returncode == 0, (path.stem, out.returncode, out.stdout)
        assert out.stdout.strip() == words["GOODBYE"], (path.stem, out.stdout)
print("ok - every language's screen words have their letters and are found")
