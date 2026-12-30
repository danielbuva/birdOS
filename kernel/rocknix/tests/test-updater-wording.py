#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the displayed add-on guidance uses the actual menu name in each language.
No package admission, updater, or storage operations are exercised.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

cc=shutil.which(os.environ.get("CC","cc"))
if sys.platform!="linux" or not cc:
    print("SKIP: native Updater wording needs Linux and a C compiler")
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
KEY = "ADD IT IN UPDATER."
source = (ROOT / "tools/system/bird-run.h").read_text()
assert f'"{KEY}" : "ADD IT AGAIN FROM THE APP STORE."' in source
assert '"ADD IT IN SOFTWARE UPDATE."' not in source
assert any('\tUPDATER\t' in line for line in (ROOT/'launcher/menu.tsv').read_text().splitlines())
with tempfile.TemporaryDirectory(prefix="bird-updater-words-") as tmp:
    folder = Path(tmp)
    words = folder / "words"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", words], check=True)
    c = folder / "words.c"
    c.write_text(r'''
#include "bird-kit.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static struct kit_event none(int limit, void *data) { (void)limit; (void)data; return (struct kit_event){KIT_QUIT,0}; }
int main(int argc, char **argv) {
    assert(argc == 3);
    kit_open_inside(none,NULL);
    assert(!strcmp(kit_word("UPDATER"),argv[1]));
    assert(!strcmp(kit_word("ADD IT IN UPDATER."),argv[2]));
    printf("%s | %s\n",argv[1],argv[2]);
    return 0;
}
''')
    exe = folder / "words-test"
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    f"-I{KIT}", f"-I{ROOT}/launcher", "-o", exe, c,
                    KIT / "bird-kit.c", KIT / "qrcodegen.c", "-lm"], check=True)
    for lang in ("", "de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh"):
        label, notice = "UPDATER", KEY
        if lang:
            rows = dict(line.split("\t", 1) for line in (ROOT / "launcher/screen-text" / (lang + ".tsv")).read_text().splitlines()
                        if "\t" in line and not line.startswith("#"))
            label, notice = rows["UPDATER"], rows[KEY]
            menu = dict(line.split("\t", 1) for line in (ROOT/"launcher/menu-text"/(lang+".tsv")).read_text().splitlines()
                        if "\t" in line and not line.startswith("#"))
            assert menu["UPDATER"] == label, (lang, menu["UPDATER"], label)
        assert label in notice, (lang, label, notice)
        env = dict(os.environ, KIT_WORDS=str(words), KIT_LANGUAGE=lang, KIT_LAYOUT=str(folder / "layout"),
                   KIT_LAYOUT_STYLE=str(folder / "style"), KIT_CONTROLS=str(folder / "controls"))
        print(lang or "en", subprocess.check_output([exe, label, notice], env=env, text=True, timeout=10).strip())
print("PASS: actual generated language lookups use the menu's name in all ten languages")
