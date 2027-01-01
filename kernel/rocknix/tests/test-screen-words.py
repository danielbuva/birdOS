#!/usr/bin/env python3
"""Every language's words for screens and apps can be drawn (docs/LANGUAGES.md):
no character is without a letter, and the C that draws finds each glyph and
each text in the file the generator writes. Waiting languages too."""
import importlib.util
import json
import os
import runpy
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
    if (argc < 2 || !words_file(file, size) || !words_sorted) return 1;
    /* Each code on the command line has its rows; its neighbours answer too. */
    for (int i = 2; i < argc - 1; i++) {
        char *want;
        u32 code = (u32)strtoul(argv[i], &want, 16);
        int n = words_rows(code, rows);
        if (n != atoi(want + 1)) { printf("U+%04X has %d rows\n", code, n); return 2; }
    }
    if (words_rows(1, rows) || words_rows(0xfffe, rows)) return 3;
    puts(words_of("GOODBYE"));
    /* Exact lookup of every ordinary key and translation, not just GOODBYE. */
    FILE *expected = fopen(argv[argc - 1], "r");
    if (!expected) return 4;
    char line[4096];
    while (fgets(line, sizeof(line), expected)) {
        char *tab = strchr(line, '\t'), *end = strchr(line, '\n');
        if (!tab || !end) return 5;
        *tab++ = 0;
        *end = 0;
        if (strcmp(words_of(line), tab)) return 6;
    }
    fclose(expected);
    if (strcmp(words_of("Ordinary sample not translated"), "Ordinary sample not translated")) return 7;
    /* A valid UTF-8 format that fills the fixed buffer exactly, including its terminator. */
    char message[12];
    const char *at = message;
    int n = snprintf(message, sizeof(message), "%u \xc3\xa9 \xe3\x81\x82\xe3\x81\x84", 3U);
    const u32 codes[] = {'3', ' ', 0xe9, ' ', 0x3042, 0x3044};
    if (n != (int)sizeof(message) - 1) return 8;
    for (unsigned i = 0; i < sizeof(codes) / sizeof(codes[0]); i++)
        if (words_decode(&at) != codes[i]) return 9;
    if (*at || at != message + sizeof(message) - 1) return 10;
    /* An earlier file may put the last key first. As before, the first
     * translation of a repeated key wins. Ignore broken records. */
    char old[] = "Z\tlast\n# comment\nA\tfirst\nnone\nA\tsecond\nBAD\ta\0b\nAA\tpair";
    words_use(old, sizeof(old) - 1);
    if (words_sorted || strcmp(words_of("A"), "first") || strcmp(words_of("Z"), "last") ||
        strcmp(words_of("BAD"), "BAD") || strcmp(words_of("AA"), "pair")) return 11;
    char sorted[] = "A\tfirst\nAA\tpair\nAAA\tthree\nZ\tlast\n";
    words_use(sorted, sizeof(sorted) - 1);
    if (!words_sorted || strcmp(words_of("A"), "first") || strcmp(words_of("AA"), "pair") ||
        strcmp(words_of("AAA"), "three") || strcmp(words_of("Z"), "last") ||
        strcmp(words_of("AAAA"), "AAAA") || strcmp(words_of("AB"), "AB") ||
        strcmp(words_of(""), "")) return 12;
    words_use(sorted, 0);
    if (strcmp(words_of("A"), "A")) return 13;
    return 0;
}
"""
CYRILLIC_AS_LATIN = "\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0425"

# The existing source inventory includes some conservative candidates; preserve
# its explicit invariant list and track unfinished wording, without claiming
# that the inventory proves coverage of generated or dynamic messages.
inventory = runpy.run_path(str(ROOT / "tools/words.py"))
shown = inventory["shown"](menu.FORMAT)
same = set((menu.SCREENS / "same.txt").read_text(encoding="utf-8").splitlines())
required = set(shown) - same
pending = {}
for line in (Path(__file__).with_name("screen-words-pending.tsv")).read_text(encoding="utf-8").splitlines():
    if line and not line.startswith("#"):
        codes, english = line.split("\t", 1)
        for code in codes.split(","):
            pending.setdefault(code, set()).add(json.loads(english))


def missing(words, expected, allowed):
    return expected - words.keys() - allowed


# Original benign seeded catalog omissions. No app is run with invented text.
assert not missing({"COUNT": "NUMBER"}, {"COUNT"}, set())
assert missing({}, {"COUNT"}, set()) == {"COUNT"}
with tempfile.TemporaryDirectory() as fixture:
    original = menu.SCREENS
    try:
        menu.SCREENS = Path(fixture)
        sample = menu.SCREENS / "sample.tsv"
        sample.write_text("%u ITEMS %s\t%u THINGS %s\n", encoding="utf-8")
        assert menu.screen_words("sample") == {"%u ITEMS %s": "%u THINGS %s"}
        for words in ("THINGS %s", "%s THINGS %u", "%d THINGS %s"):
            sample.write_text(f"%u ITEMS %s\t{words}\n", encoding="utf-8")
            try:
                menu.screen_words("sample")
            except SystemExit as error:
                assert "other %-marks" in str(error)
            else:
                raise AssertionError("inconsistent format accepted")
    finally:
        menu.SCREENS = original

home, settings, menu_words = menu.parse(menu.SOURCE.read_text())
order = menu.live(home, settings)
languages = menu.all_languages(order, settings, menu_words)
key = menu.keys(menu.slots(order, settings, menu_words), menu.texts(order, settings, menu_words))
assert set(languages) == {path.stem for path in menu.SCREENS.glob("*.tsv")}
assert set(pending) <= set(languages)
# A page that a program fills has the menu's letters, which the file carries for these.
for path in sorted(menu.SCREENS.glob("*.tsv")):
    owed = [p for p in menu.page_phrases() if p not in menu.screen_words(path.stem) and p not in same]
    assert not owed, (path.stem, "pages.txt has no translation of", owed)
print(f"{len(languages)} languages, {len(key)} live menu text slots each")
table = menu.glyphs()
compiler = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang")
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    (folder/"host.c").write_text(HOST)
    for name, flags in (("host", []), ("kit", ["-DBIRD_WORDS_MEMCHR"])):
        subprocess.run([compiler, "-O1", "-Wall", "-Werror", "-Wno-unused-function", "-I", ROOT/"launcher",
                        *flags, folder/"host.c", "-o", folder/name], check=True)
    for path in sorted(menu.SCREENS.glob("*.tsv")):
        words = menu.screen_words(path.stem)
        owed = required - words.keys()
        assert not missing(words, required, pending.get(path.stem, set())), (path.stem, "new untranslated candidates")
        assert owed == pending.get(path.stem, set()), (path.stem, "remove resolved entries from screen-words-pending.tsv")
        print(f"{path.stem}: {len(required - words.keys())} pending of {len(required)} screen/app candidates, {len(words)} catalog rows")
        used = {c for said in words.values() for c in said}
        lost = sorted(c for c in used if not (" " <= c <= "~" or "\u00c0" <= c <= "\u00ff"
                      or c in "\u00bf\u00a1\u201c\u201d" + CYRILLIC_AS_LATIN or c in table))
        assert not lost, (path.stem, "no letter for", lost)
        (folder/"file").write_bytes(menu.language_file(key, languages[path.stem], words))
        codes = [f"{ord(c):x}:{len(table[c])}" for c in sorted(used) if c in table]
        (folder/"expected").write_text("".join(f"{english}\t{said}\n" for english, said in words.items()), encoding="utf-8")
        for name in ("host", "kit"):
            out = subprocess.run([folder/name, folder/"file", *codes, folder/"expected"], capture_output=True, text=True)
            assert out.returncode == 0, (path.stem, name, out.returncode, out.stdout)
            assert out.stdout.strip() == words["GOODBYE"], (path.stem, name, out.stdout)
print("ok - every language's screen words have their letters and are found")
