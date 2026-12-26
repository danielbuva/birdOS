#!/usr/bin/env python3
"""The welcome's 3D quail (apps/welcome/quail3d.h) on a computer: it stays inside the screen, puts back what
it covered, comes to rest, and any movement may interrupt any other."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
PROGRAM = r"""
#include "quail3d.h"
#include <assert.h>
#include <stdio.h>
static struct kit_event none(int limit, void *data) { (void)limit, (void)data; return (struct kit_event){ 0, 0 }; }
static uint32_t ground[KIT_W * KIT_H];
static int painted(void)
{
    int n = 0;
    for (int i = 0; i < KIT_W * KIT_H; i++)
        n += kit_canvas()[i] != ground[i];
    return n;
}
static void lifted(void)
{
    for (int y = 0; y < q.saved_h; y++)
        memcpy(kit_canvas() + (q.saved_y + y) * KIT_W + q.saved_x, q_under + y * q.saved_w, (size_t)q.saved_w * 4);
    q.saved_w = 0;
}
int main(void)
{
    int64_t now = 5000;
    unsigned seed = 7;
    kit_open_inside(none, NULL);
    for (int i = 0; i < KIT_W * KIT_H; i++)
        ground[i] = kit_canvas()[i] = (uint32_t)i * 2654435761u >> 8;
    assert(quail_draw(now) == -1 && !painted());        /* nobody there yet */
    quail_do(QUAIL_FLY_IN, 360, 226, now);
    for (int n = 0; n < 20; n++)
        quail_draw(now += 16);
    assert(q.flying && q.spread.at > 0.7f);             /* on its wings */
    while (q.flying)
        quail_draw(now += 8);
    assert(q.spread.at == 0);                           /* shut as its feet touch */
    float beat = q.beat;
    for (int n = 0; n < 200; n++)
        quail_draw(now += 16);
    assert(q.beat == beat && q.spread.at == 0);         /* and not one beat more */
    assert(q.x == 360 && q.y == 226 && painted() > 8000);
    int wait = 0;
    for (int n = 0; n < 240 && wait <= 16; n++)
        wait = quail_draw(now += 16);
    assert(wait > 16);                                  /* calm: no frames until the next blink */
    lifted();
    assert(!painted());                                 /* and the ground is as it was */
    for (int n = 0; n < 6000; n++) {                    /* a new movement at any moment, also far outside */
        if (n % 17 == 0) {
            seed = seed * 1103515245 + 12345;
            quail_do((enum quail_move)((seed >> 16) % 9), (int)(seed >> 8) % 1200 - 200, (int)(seed >> 12) % 700 - 100, now);
        }
        quail_beak((int)(seed >> 5) % 101);
        wait = quail_draw(now += n % 5 ? 16 : 400);
        assert(wait >= 0 && wait < 5000 && isfinite(q.x) && isfinite(q.heading.at) && isfinite(q.feather[5][0].at));
    }
    lifted();
    assert(!painted());
    for (int i = 0; i < KIT_W * KIT_H; i++)             /* the program drew everything new */
        ground[i] = kit_canvas()[i] = 0x123456;
    quail_draw(now += 16);
    memcpy(kit_canvas(), ground, sizeof(ground));
    quail_forget();
    quail_draw(now += 16);
    lifted();
    assert(!painted());
    puts("ok");
}
"""

if sys.platform != "linux":
    print("SKIP: the app kit needs Linux input and file notification headers")
    sys.exit(77)
compiler = shutil.which("gcc") or shutil.which("clang")
if not compiler:
    print("SKIP: no C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory() as folder:
    source, program = Path(folder, "t.c"), Path(folder, "t")
    source.write_text(PROGRAM)
    kit = ROOT / "apps/kit"
    build = [compiler, "-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", f"-I{kit}",
             f"-I{ROOT / 'apps/welcome'}", source, kit / "bird-kit.c", kit / "qrcodegen.c", "-o", program, "-lm"]
    checked = subprocess.run([*build, "-fsanitize=address,undefined", "-fno-sanitize-recover=all"], capture_output=True)
    if checked.returncode:
        print("skip - this compiler has no sanitizers")
        subprocess.run(build, check=True)
    subprocess.run([program], check=True, env={**os.environ, "ASAN_OPTIONS": "detect_leaks=0"})
