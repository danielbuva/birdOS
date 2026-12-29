#!/usr/bin/env python3
"""Zoom in a game (docs/ZOOM.md): the words bird-fixed-controls sends and where
they put the picture. The patch itself is applied by the frontend's recipe."""
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
if not shutil.which("cc"):
    print("SKIP: needs a C compiler")
    sys.exit(77)

PROGRAM = r"""
#include <assert.h>
#include "bird-zoom.h"
static void place(const struct bird_zoom *z, int *x, int *y, unsigned *w, unsigned *h,
                  int x0, int y0, unsigned w0, unsigned h0, bool down)
{
    *x = x0, *y = y0, *w = w0, *h = h0;
    bird_zoom_place(z, x, y, w, h, 720, 480, down);
}
int main(void)
{
    struct bird_zoom z = {0};
    int x, y;
    unsigned w, h;
    /* Off: nothing moves, and the D-pad does nothing. */
    assert(!bird_zoom_word(&z, "left") && !bird_zoom_word(&z, "word"));
    place(&z, &x, &y, &w, &h, 40, 0, 640, 480, false);
    assert(x == 40 && y == 0 && w == 640 && h == 480);
    /* 150%, in the middle. */
    assert(bird_zoom_word(&z, "next") && !strcmp(bird_zoom_name(&z), "150%"));
    place(&z, &x, &y, &w, &h, 40, 0, 640, 480, false);
    assert(w == 960 && h == 720 && x == -120 && y == -120);
    /* To the right and top edges and no further. */
    for (int i = 0; i < BIRD_ZOOM_PAN; i++)
        assert(bird_zoom_word(&z, "right") && bird_zoom_word(&z, "up"));
    assert(!bird_zoom_word(&z, "right") && !bird_zoom_word(&z, "up"));
    place(&z, &x, &y, &w, &h, 40, 0, 640, 480, false);
    assert(x + (int)w == 720);           /* the picture's right edge on the screen's */
    assert(y + (int)h == 480);           /* GL counts up: its top edge on the screen's */
    place(&z, &x, &y, &w, &h, 40, 0, 640, 480, true);
    assert(y == 0);                      /* counted down, the top is at nought */
    /* A small picture that still fits stays in the middle. */
    place(&z, &x, &y, &w, &h, 200, 120, 320, 240, false);
    assert(w == 480 && h == 360 && x == 120 && y == 60);
    /* 200%, then off again, which forgets where one looked. */
    assert(bird_zoom_word(&z, "next") && !strcmp(bird_zoom_name(&z), "200%"));
    assert(bird_zoom_word(&z, "next") && !z.level && !z.right && !z.up);
    assert(bird_zoom_word(&z, "back") && z.level == 2);
    return 0;
}
"""

with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder)/"zoom.c"
    source.write_text(PROGRAM)
    program = pathlib.Path(folder)/"zoom"
    san = ["-fsanitize=undefined", "-fno-sanitize-recover=undefined"]
    probe = pathlib.Path(folder) / "probe"
    built = subprocess.run(["cc", *san, "-x", "c", "-", "-o", probe],
                           input=b"int main(void) { return 0; }\n",
                           capture_output=True, timeout=60)
    if built.returncode or subprocess.run([probe], capture_output=True, timeout=30).returncode:
        print("NOTE: UBSan unavailable; running the ordinary zoom checks")
        san = []
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", *san, f"-I{ROOT}/tools/system",
                    str(source), "-o", str(program)], check=True)
    subprocess.run([str(program)], check=True)

# The patch and the sender use the same word.
assert '"BIRD_ZOOM"' in (ROOT/"tools/system/bird-zoom.patch").read_text().replace('{ "BIRD_ZOOM",', '"BIRD_ZOOM",')
assert '"BIRD_ZOOM "' in (ROOT/"kernel/rocknix/stock-root/bird-fixed-controls.c").read_text()
assert 'recipe/bird-zoom.patch' in (ROOT/"tools/system/apps.sh").read_text()
print("ok")
