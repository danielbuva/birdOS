#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The 640-wide system screens, with the pretend DRM display from check-frame.c."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from frame_headers import HEADERS

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
cc = os.environ.get("CC") or shutil.which("cc")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)

# Compile the actual drawing code without the Linux input, BlueZ or mpv headers.
def between(source, first, last):
    return source[source.index(first):source.index(last, source.index(first))]

# These Linux-only callers must use the same dimensions as the code below.
standby = (SYSTEM / "bird-standby.c").read_text()
assert "var.xres == PICTURE_WIDTH" in standby and "#include BIRD_CONTRACT_HEADER" in standby
assert "screen_w != 720" not in (SYSTEM / "bird-stats.h").read_text()
assert "720" not in (ROOT / "apps/player/play-screen.h").read_text()
assert "720" not in (SYSTEM / "emulators.py").read_text()
assert any('${panel[@]}' in line and 'usr/bin/bird-ask ' in line
           for line in (SYSTEM / "console.sh").read_text().splitlines())

bt = (SYSTEM / "bird-bluetooth.c").read_text()
pip = (ROOT / "tools/pip/bird-pip.c").read_text()
menu = (ROOT / "apps/game-menu/game-menu.h").read_text()
source = between(bt, '#ifdef BIRD_CONTRACT_HEADER', '#define BLUEZ') + r'''
#define _GNU_SOURCE
#define main frame_test_main
#include "check-frame.c"
#undef main
#include "bird-kit.h"
#include "bird-charge-picture.h"
#include "bird-bluetooth.h"
#include "game-menu.h"
''' + between(menu, 'static bool menu_part(', '/* It ends by itself') + between(
    pip, 'enum { PANEL_W', 'static mpv_handle') + between(
    pip, 'static int picture_w', 'static void window_read(') + between(
    bt, 'enum { LIST_X', '/* The built-in pad.') + r'''
static struct bird_device devices[BIRD_DEVICES];
''' + between(bt, 'static void draw_value(', '/* A busy step') + r'''
int main(void)
{
    _Static_assert(KIT_W == 640 && PANEL_W == 640 && BIRD_PIP_BAR_W == 640, "video");
    _Static_assert(BIRD_MENU_W == 640 && MENU_PANEL_WIDTH == 640, "menu");
    _Static_assert(PICTURE_WIDTH == 640 && FB_STRIDE == 640, "framebuffer");
    int part[4];
    CHECK(menu_part("0\t0\t640\t480", part));
    CHECK(!menu_part("1\t0\t640\t480", part));
    static uint32_t page[480][648];
    memset(page, 0xaa, sizeof(page));
    charge_picture(&page[0][0], 648, 100);
    for (int y = 0; y < 480; y++)
        for (int x = 640; x < 648; x++)
            CHECK(page[y][x] == 0xaaaaaaaa);
    CHECK(page[180][180] == 0xffffff && page[180][459] == 0xffffff);
    static unsigned pixels[640 * 480];
    fb = pixels;
    draw_row(&(struct bird_row){ .kind = BIRD_ROW_SWITCH }, 116, true);
    CHECK(fb[116 * 640 + 48] == PAPER && fb[116 * 640 + 591] == PAPER);
    CHECK(!fb[116 * 640 + 47] && !fb[116 * 640 + 592]);

    FILE *file = tmpfile();
    CHECK(file && !ftruncate(fileno(file), 640 * 480 * 2));
    int card = fileno(file);
    strcpy(choices, "choices");
    strcpy(pip_file, "pip");
    reset("shell grid *\n");
    CHECK(bird_frame_read("/storage/roms/GB/a.gb"));
    struct bird_view gb = {80, 24, 480, 432, 640, 480, 160, 144};
    for (int i = 0; i < 60; i++)
        bird_frame_step_at(card, CRTC, &gb, false);
    CHECK(fake.sets == 1 && fake.w == 640 && fake.h == 480);
    CHECK(at(0, 240) && at(639, 240) && !at(80, 240) && (at(559, 240) & 15) == 4);
    struct bird_view full = {0, 0, 640, 480, 640, 480, 320, 240};
    CHECK(!bird_frame_effect_at(&full, BIRD_EFFECT_GRID));
    bird_frame.effect = BIRD_EFFECT_SCANLINES;
    bird_frame_step_at(card, CRTC, &full, false);
    CHECK(!at(639, 478) && (at(639, 479) & 15) == 7);
    struct bird_view tv = {0, 0, 720, 480, 720, 480, 240, 160};
    bird_frame_step_at(card, CRTC, &tv, false);
    CHECK(!fake.on);
    struct bird_pip_shared *p = bird_pip_map(true);
    CHECK(p);
    p->magic = BIRD_PIP_MAGIC;
    p->pid = getpid();
    shared = p;
    window_put();
    CHECK(p->x == 329 && p->y == 11);
    for (size = 0; size < SIZES; size++) {
        int w, h;
        window_size(&w, &h);
        place_x = place_y = 999;
        window_put();
        CHECK(p->x + w == 640 - EDGE && p->y + h == 480 - EDGE && p->bar_y == 4);
        place_x = place_y = 0;
        window_put();
        CHECK(p->x == EDGE && p->y == EDGE && p->bar_y == 424);
    }
    p->x = 337; p->w = 300; p->h = 168;
    p->focus = 1; p->bar_y = 424;
    p->bar[639] = 0xfffe;
    bird_pip_wake();
    bird_frame_step_at(card, CRTC, &gb, false);
    CHECK(fake.on && fake.w == 640 && fake.h == 480 && at(639, 424) == 0xfffe);
    p->x++;
    CHECK(!bird_pip_now().w);
    bird_pip_unmap(p);
    fake.menu = true;
    CHECK(bird_menu_plane_open(card, CRTC, 640, 480) == 77);
    CHECK(bird_menu_plane_show(0, 0, 640, 480) && fake.w == 640);
    bird_menu_plane_close();
    fake.left = 40;
    CHECK(bird_menu_plane_open(card, CRTC, 720, 480) == 77);
    CHECK(bird_menu_plane_show(0, 0, 640, 480) && fake.x == 40 && fake.w == 640);
    bird_menu_plane_close();
    reset(NULL);
    fclose(file);
    return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    for name, text in HEADERS.items():
        (folder / name).write_text(text)
    subprocess.run([ROOT / "tools/device/cc.sh", "-std=gnu11", "-O2", "-x", "c", "-",
                    f"-I{SYSTEM}", f"-I{ROOT}/apps/kit", f"-I{ROOT}/apps/game-menu",
                    "-I.", f"-I{ROOT}/launcher", "-lm", "-o", "panel"], input=source, text=True, cwd=folder,
                   env=dict(os.environ, BIRD_DEVICE="rg35xxsp", BIRD_CC=cc), check=True)
    subprocess.run(["./panel"], cwd=folder, check=True)
print("ok - 640-wide Bluetooth, charging, game menu, frame and video window")
