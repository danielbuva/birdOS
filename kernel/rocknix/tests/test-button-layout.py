#!/usr/bin/env python3
"""Button layouts (launcher/bird-layout.h, docs/BUTTONS.md): the menu's choices
are the words the other programs read, in the same order, and each layout has one
button for each job."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
header = (ROOT / "launcher/bird-layout.h").read_text()
menu = (ROOT / "launcher/menu.tsv").read_text()


def words(name):
    found = re.search(name + r"\[\w+\]\[12\] = \{(.*?)\};", header, re.S)
    return re.findall(r'"([^"]+)"', found.group(1))


for setting, name in (("button-layout", "bird_pad_word"), ("button-style", "bird_style_word")):
    values = [line.split("\t")[3] for line in menu.splitlines()
              if line.startswith(setting + "\t")]
    assert values == [""] + words(name)[1:], (setting, values, words(name))

# A look that draws hints of its own asks bird-key.h what goes in the cap.
own = re.compile(r'\b\w+_(?:hint\w*|key)\([^;\n]*"A"|\bPT_HINT\("A"|\bLO_HINT\("A"')
for look in sorted(path.parent.name for path in (ROOT / "launcher").glob("*/look.h")):
    source = "".join(path.read_text() for path in sorted((ROOT / "launcher" / look).glob("*.h")))
    if own.search(source) and look != "pipit":
        shared = re.findall(r'#include "\.\./(\w+/\w+\.h)"', source)
        source += "".join((ROOT / "launcher" / name).read_text() for name in shared)
        assert "bird_key" in source, look + " draws hints and does not ask bird-key.h"

CODE = r"""
#include <assert.h>
#include <string.h>
#include "bird-layout.h"
int main(void) {
    for (unsigned i = 0; i < LAYOUT_COUNT; i++) {
        const struct bird_layout *l = &bird_layouts[i];
        unsigned jobs = 0, meant = 0;
        assert(layout_row(l->pad, l->style) == i);
        for (int at = 0; at < AT_COUNT; at++) jobs |= 1U << l->does[at];
        assert(jobs == 15);
        /* The four face buttons stay four different ones, and the rest stay. */
        for (int code = 304; code <= 308; code++)
            if (code != 306) meant |= 1U << (layout_code(i, code) - 304);
        assert(meant == (1U << 0 | 1U << 1 | 1U << 3 | 1U << 4));
        assert(layout_code(i, 306) == 306 && layout_code(i, 316) == 316);
    }
    for (unsigned pad = 0; pad < PAD_COUNT; pad++) {
        assert(bird_layouts[layout_row(pad, STYLE_PLAIN)].pad == pad);
        assert(layout_offers(pad, STYLE_PLAIN) && layout_offers(pad, STYLE_COLOUR));
        assert(layout_offers(pad, layout_usual_style(pad)));
    }
    /* No file: every button is itself. */
    unsigned none = layout_named("", 0, "", 0);
    for (int code = 304; code <= 318; code++) assert(layout_code(none, code) == code);
    /* Xbox: the bottom button (304) says yes, which is A's code. */
    unsigned xbox = layout_named("xbox\n", 5, "", 0);
    assert(layout_code(xbox, 304) == 305 && layout_code(xbox, 305) == 304);
    assert(bird_layouts[layout_named("gamecube", 8, "colour  ", 8)].style == STYLE_COLOUR);
    assert(bird_layouts[layout_named("xbox", 4, "purple", 6)].style == STYLE_PLAIN);
    assert(!strcmp(bird_layouts[layout_named("playstation", 11, "", 0)].menu, "PS"));
    return 0;
}
"""
compiler = shutil.which("clang") or shutil.which("cc")
if not compiler:
    print("SKIP: no C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory() as folder:
    program = Path(folder) / "layout"
    san = ["-fsanitize=undefined", "-fno-sanitize-recover=undefined"]
    probe = Path(folder) / "probe"
    built = subprocess.run([compiler, *san, "-x", "c", "-", "-o", probe],
                           input=b"int main(void) { return 0; }\n",
                           capture_output=True, timeout=60)
    if built.returncode or subprocess.run([probe], capture_output=True, timeout=30).returncode:
        print("NOTE: UBSan unavailable; running the ordinary layout checks")
        san = []
    subprocess.run([compiler, "-std=gnu11", "-Wall", "-Wextra", "-Werror", *san, "-I", ROOT / "launcher",
                    "-x", "c", "-", "-o", program], input=CODE, text=True, check=True)
    subprocess.run([program], check=True)
print("ok - the menu's button choices match bird-layout.h, and every layout is whole")
