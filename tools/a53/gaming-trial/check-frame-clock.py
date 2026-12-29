#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host check. Give the path to the frontend's libretro.h."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

import frame_clock as clock


CORE = r'''
#include <libretro.h>
#include <time.h>
static retro_video_refresh_t video;
static unsigned n;
static uint32_t pixel;
void retro_set_video_refresh(retro_video_refresh_t cb) { video = cb; }
void retro_init(void) { n = 0; }
bool retro_load_game(const struct retro_game_info *g) { return g == NULL; }
void retro_run(void)
{
    if (n % 3 != 2)
        video(n % 3 ? NULL : &pixel, 1, 1, sizeof(pixel));
    n++;
}
void retro_reset(void) { video(&pixel, 1, 1, sizeof(pixel)); }
void retro_deinit(void) {}
bool retro_serialize(void *p, size_t len)
{
    if (len != 1) return false;
    *(uint8_t *)p = n;
    return true;
}
bool retro_unserialize(const void *p, size_t len) { return len == 1 && *(const uint8_t *)p == n; }
'''

PLAYER = r'''
#include <assert.h>
#include <libretro.h>
#include <time.h>
static unsigned copies, shown;
static uint64_t ns(void)
{
    struct timespec t;
    assert(!clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t));
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}
static void show(const void *p, unsigned w, unsigned h, size_t stride)
{
    assert(w == 1 && h == 1 && stride == 4);
    uint64_t first = ns();
    while (ns() - first < 200000) {}
    if (p) shown++;
    else copies++;
}
int main(void)
{
    retro_set_video_refresh(show);
    retro_init();
    assert(retro_load_game(NULL));
    for (int i = 0; i < 12; i++) retro_run();
    retro_reset();
    unsigned char b = 0;
    assert(retro_serialize(&b, 1) && b == 12);
    assert(retro_unserialize(&b, 1));
    assert(!retro_unserialize(NULL, 0));
    retro_deinit();
    assert(copies == 4 && shown == 5);
}
'''


def refuses(error, action, *args):
    try:
        action(*args)
    except error:
        return
    raise AssertionError(f"{action} accepted {args}")


def check(d, include):
    cc = [os.environ.get("CC", "cc"), "-O2", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", include]
    (d / "core.c").write_text(CORE)
    (d / "player.c").write_text(PLAYER)
    src = Path(__file__).with_name("frame-clock.c")
    subprocess.run([*cc, "-shared", "-fPIC", d / "core.c", "-o", d / "frame-core.so"], check=True)
    subprocess.run([*cc, "-shared", "-fPIC", f'-DLAB="{d}/"', src, "-o", d / "probe.so", "-ldl", "-lz"], check=True)
    subprocess.run([*cc, d / "player.c", d / "probe.so", "-o", d / "player"], check=True)
    file = d / "frame-clock"
    clock.create(file)
    assert clock.progress(file) == 0
    refuses(FileExistsError, clock.create, file)
    refuses(ValueError, clock.report, file)
    (d / "frame-verify").touch()
    p = subprocess.run([d / "player"], check=True, capture_output=True, text=True)
    for how in ("saved", "loaded"):
        assert f"{how} 1 {zlib.crc32(bytes([12])):08x} ok" in p.stderr, p.stderr
    assert "loaded 0 00000000 refused" in p.stderr
    assert clock.progress(file) == 12
    for skip, n in [(0, 12), (3, 6), (9, 3)]:
        r = clock.report(file, skip, n)
        assert r["total"] == 12 and r["runs"] == n and r["outside_total"] == 1
        assert r["pictures"] == r["repeats"] == r["no_callback"] == n // 3
        assert .13 <= r["video_cpu_ms"]["mean"] <= r["cpu_ms"]["mean"]
    refuses(ValueError, clock.report, file, 11, 2)
    refuses(ValueError, clock.report, file, -1)
    # A second invocation cannot append to a previous measurement.
    old = file.read_bytes()
    subprocess.run([d / "player"], check=True, capture_output=True)
    assert old == file.read_bytes()
    for offset, bad in [(0, 2), (8, clock.LIMIT + 1), (16, 1), (56, 0), (clock.HEADER.size, 0)]:
        changed = bytearray(old)
        struct.pack_into("<Q", changed, offset, bad)
        file.write_bytes(changed)
        refuses(ValueError, clock.report, file)
    file.write_bytes(old[:-1])
    refuses(ValueError, clock.report, file)


if __name__ == "__main__":
    header = Path(sys.argv[1]).resolve()
    assert header.name == "libretro.h" and header.is_file()
    with tempfile.TemporaryDirectory() as work:
        check(Path(work), header.parent)
    print("ok - frame counts, callbacks, CPU time, positions and refused readings")
