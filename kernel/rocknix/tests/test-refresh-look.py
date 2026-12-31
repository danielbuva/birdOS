#!/usr/bin/env python3
"""tools/a53/refresh-look.c against a pretend display.

The program must leave the panel in the mode it found, whatever ends it, and
must refuse unknown panels, clocks and incompatible target modes.
"""
from fractions import Fraction
from pathlib import Path
import json
import os
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
cc = os.environ.get("CC") or shutil.which("cc")
if not sys.platform.startswith("linux") or not cc:
    print("SKIP: needs Linux and a C compiler")
    raise SystemExit(77)
if subprocess.run([cc, "-E", "-"], input=b"#include <drm/drm_mode.h>\n#include <linux/input.h>\n",
                  capture_output=True).returncode:
    print("SKIP: needs the kernel's display headers")
    raise SystemExit(77)

# The display lives in shared memory, so both halves of the program see one.
# Its clock runs ahead of ours: a refresh costs no real time unless SLOW is set.
FAKE = r"""
#define _GNU_SOURCE
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

static struct { struct drm_mode_modeinfo mode; uint32_t fb, sequence, sets, busy; double ms; int events[2]; } *d;
static const unsigned list[][3] = { {26000,813,533}, {52000,813,533}, {26000,826,527}, {52000,826,527} };

static void fill(struct drm_mode_modeinfo *m, int i)
{
    memset(m, 0, sizeof(*m));
    m->clock = list[i][0]; m->htotal = list[i][1]; m->vtotal = list[i][2];
    m->hdisplay = 720; m->vdisplay = 480;
    if (getenv("SP")) {
        m->clock = 24000; m->hdisplay = 640;
        m->hsync_start = 664; m->hsync_end = 672; m->htotal = 720;
        m->vsync_start = 512; m->vsync_end = 516; m->vtotal = 560;
        m->flags = DRM_MODE_FLAG_PHSYNC | DRM_MODE_FLAG_PVSYNC;
        if (getenv("OTHER_CLOCK")) m->clock++;
    }
}
static void note(const char *what)
{
    FILE *f = fopen(getenv("NOTES"), "a");
    fprintf(f, "%s\n", what);
    fclose(f);
}
__attribute__((constructor)) static void start(void)
{
    d = mmap(NULL, sizeof(*d), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    fill(&d->mode, 0);
    if (getenv("OTHER_ACTIVE")) d->mode.hsync_start++;
    d->fb = 7;
    pipe(d->events);
}
int fake_open(const char *path, int flags, ...)
{
    if (!strncmp(path, "/dev/dri/card", 13)) return path[13] == '1' ? dup(d->events[0]) : -1;
    if (!strncmp(path, "/sys/", 5)) path = getenv("PANEL");
    if (!strcmp(path, "/proc/device-tree/compatible")) path = getenv("BOARD");
    if (!strcmp(path, "/proc/device-tree/spi/panel@0/compatible")) path = getenv("SPI");
    return openat(AT_FDCWD, path, flags);
}
int fake_klogctl(int type, char *to, int size)
{
    return snprintf(to, size, "%s", getenv("KLOG") ? getenv("KLOG") : "");
}
void *fake_mmap(void *at, size_t size, int prot, int flags, int fd, off_t offset)
{
    return mmap(at, size, prot, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
}
int fake_ioctl(int fd, unsigned long request, ...)
{
    va_list args;
    va_start(args, request);
    void *p = va_arg(args, void *);
    va_end(args);
    char text[80];
    if (_IOC_TYPE(request) == 'E') {
        if (_IOC_NR(request) == 0x06) return strcpy(p, "H700 Gamepad"), 12;
        return 0;
    }
    if (request == DRM_IOCTL_SET_MASTER) return getenv("TAKEN") ? -1 : (note("master"), 0);
    if (request == DRM_IOCTL_DROP_MASTER) return note("drop"), 0;
    if (request == DRM_IOCTL_MODE_GETRESOURCES) {
        struct drm_mode_card_res *r = p;
        ((uint32_t *)(uintptr_t)r->connector_id_ptr)[0] = 40;
        ((uint32_t *)(uintptr_t)r->connector_id_ptr)[1] = 41;
        r->count_connectors = 2;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_GETCONNECTOR) {
        struct drm_mode_get_connector *c = p;
        c->connector_type = c->connector_id == 41 ? DRM_MODE_CONNECTOR_DSI : DRM_MODE_CONNECTOR_HDMIA;
        c->encoder_id = c->connector_id + 10;
        c->count_modes = getenv("SP") ? 1 : 4;
        for (unsigned i = 0; i < c->count_modes; i++) fill((struct drm_mode_modeinfo *)(uintptr_t)c->modes_ptr + i, i);
        return 0;
    }
    if (request == DRM_IOCTL_MODE_GETENCODER) {
        struct drm_mode_get_encoder *e = p;
        e->crtc_id = e->encoder_id == 51 ? 60 : 0;
        if (getenv("OTHER_ENCODER")) e->encoder_type = DRM_MODE_ENCODER_DSI;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_GETCRTC) {
        struct drm_mode_crtc *c = p;
        if (c->crtc_id != 60) return -1;
        c->mode = d->mode; c->fb_id = d->fb; c->mode_valid = 1;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_CREATE_DUMB) {
        struct drm_mode_create_dumb *c = p;
        c->pitch = c->width * 4; c->size = c->pitch * c->height; c->handle = 1;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_ADDFB) { ((struct drm_mode_fb_cmd *)p)->fb_id = 100; return 0; }
    if (request == DRM_IOCTL_MODE_MAP_DUMB) return 0;
    if (request == DRM_IOCTL_MODE_SETCRTC) {
        struct drm_mode_crtc *c = p;
        if (c->fb_id == 7 && d->busy) { d->busy--; errno = EBUSY; return -1; }
        if (getenv("SP")) {
            const struct drm_mode_modeinfo *m = &c->mode;
            int delta = m->htotal == 738 ? 18 : 0;
            if (m->clock != 24000 || m->hdisplay != 640 || m->vdisplay != 480 ||
                m->flags != (DRM_MODE_FLAG_PHSYNC | DRM_MODE_FLAG_PVSYNC) ||
                m->htotal != 720 + delta || m->vtotal != 560 - delta ||
                m->hsync_start != 664 + delta || m->hsync_end != 672 + delta ||
                m->vsync_start != 512 - delta || m->vsync_end != 516 - delta) abort();
        }
        d->mode = c->mode; d->fb = c->fb_id; d->ms += 250;
        snprintf(text, sizeof(text), "set %u %ux%u fb %u", c->mode.clock, c->mode.htotal, c->mode.vtotal, c->fb_id);
        note(text);
        if (++d->sets == (getenv("CRASH") ? 2 : 0)) { d->busy = 3; abort(); }
        return 0;
    }
    if (request == DRM_IOCTL_MODE_PAGE_FLIP) {
        double refresh = d->mode.htotal * d->mode.vtotal / (double)d->mode.clock;
        int skip = getenv("SKIP_AT") && d->sequence == (uint32_t)atoi(getenv("SKIP_AT"));
        if (getenv("STUCK") && d->sets == 2) { pause(); }
        if (getenv("SLOW")) usleep(2000);
        d->sequence += 1 + skip;
        d->ms += refresh * (1 + skip);
        struct drm_event_vblank e = { .base = { DRM_EVENT_FLIP_COMPLETE, sizeof(e) }, .sequence = d->sequence,
            .tv_sec = d->ms / 1000, .tv_usec = (d->ms - (long)(d->ms / 1000) * 1000) * 1000 };
        return write(d->events[1], &e, sizeof(e)) == sizeof(e) ? 0 : -1;
    }
    errno = EINVAL;
    return -1;
}
"""

work = Path(tempfile.mkdtemp())
try:
    (work/"fake.c").write_text(FAKE)
    subprocess.run([cc, "-c", "-O1", "-w", work/"fake.c", "-o", work/"fake.o"], check=True)
    def build(headers):
        subprocess.run([cc, "-c", "-O1", "-U_FORTIFY_SOURCE", "-Wall", "-Wextra", "-Werror", "-Wno-sign-compare", f"-I{ROOT/headers}",
                        "-Dopen=fake_open", "-Dioctl=fake_ioctl", "-Dmmap=fake_mmap", "-Dklogctl=fake_klogctl",
                        ROOT/"tools/a53/refresh-look.c", "-o", work/"look.o"], check=True)
        subprocess.run([cc, work/"fake.o", work/"look.o", "-o", work/"look"], check=True)

    build("launcher")
    pad, panel, notes = work/"pad", work/"panel", work/"notes"
    os.mkfifo(pad)
    keep = os.open(pad, os.O_RDWR)              # the pad stays plugged in
    panel.write_text("305201\n")

    def start(*args, **env):
        notes.write_text("")
        return subprocess.Popen([work/"look", "--pad", pad, *map(str, args)], text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env={"NOTES": str(notes), "PANEL": str(panel), **env})

    def finish(p, code=0):
        out, err = p.communicate(timeout=60)
        assert p.returncode == code, (p.returncode, out, err)
        return out, err, notes.read_text().splitlines()

    def untouched(p, word):
        out, err, log = finish(p, 1)
        assert word in err and not [l for l in log if l.startswith("set")], (err, log)

    BACK = ["set 26000 813x533 fb 7", "drop"]

    # A whole minute, and back.
    out, _, log = finish(start())
    result = json.loads(out)
    assert result["end"] == "done" and result["restored"] is True
    home, look, again = result["stays"]
    assert (home["khz"], look["khz"], again["khz"]) == (26000, 52000, 26000)
    assert 7190 < look["flips"] < 7210 and look["missed"] == 0
    assert abs(look["ms"]["p50"] - 8.333) < 0.01 and abs(home["ms"]["p50"] - 16.667) < 0.01
    assert look["switch_ms"] > 250
    assert log[-2:] == BACK and log[2] == "set 52000 813x533 fb 100"

    # Other totals, many times. The end is still the mode it found.
    out, _, log = finish(start("--home", "26000:826x527", "--look", "52000:826x527", "--swaps", 20, "--seconds", 1))
    assert len(json.loads(out)["stays"]) == 41 and log[-2:] == BACK
    assert log.count("set 52000 826x527 fb 100") == 20

    # A repeated refresh is counted.
    stays = json.loads(finish(start("--seconds", 1, SKIP_AT="80"))[0])["stays"]
    assert [s["missed"] for s in stays] == [0, 1, 0]

    # A button and a signal end it early, a crash and a hang don't strand it.
    p = start(SLOW="1")
    time.sleep(0.7)
    os.write(keep, bytes(16) + (1).to_bytes(2, "little") + (304).to_bytes(2, "little") + (1).to_bytes(4, "little"))
    out, _, log = finish(p)
    assert json.loads(out)["end"] == "button" and log[-2:] == BACK
    p = start(SLOW="1")
    time.sleep(0.7)
    p.send_signal(signal.SIGTERM)
    out, _, log = finish(p, 1)
    assert '"stopped":"signal","restored":true' in out and log[-2:] == BACK
    out, _, log = finish(start(CRASH="1"), 1)
    assert '"stopped":"drawing failed","restored":true' in out and log[-2:] == BACK
    out, _, log = finish(start("--seconds", 0.1, STUCK="1"), 1)
    assert '"stopped":"time limit","restored":true' in out and log[-2:] == BACK

    # Nothing is touched without the right panel, screen, mode or buttons.
    panel.write_text("000000\n")
    untouched(start(), "original panel")
    panel.unlink()
    untouched(start(KLOG="panel-mipi spi0.0: MIPI Display ID: 9703\n"), "original panel")
    finish(start("--seconds", 1, KLOG="panel-mipi spi0.0: MIPI Display ID: 305201\n"))
    panel.write_text("305201\n")
    untouched(start(TAKEN="1"), "Go back to the menu")
    untouched(start("--look", "52000:824x525"), "does not list")
    untouched(start("--look", "26000:700x525"), "does not list")    # porches too far
    untouched(subprocess.Popen([work/"look", "--pad", "/nothing"], text=True, stderr=subprocess.PIPE,
                               stdout=subprocess.PIPE, env={"NOTES": str(notes), "PANEL": str(panel)}), "buttons")
    # Each console's rate in turn: modes this build doesn't list, made from mode 0.
    out, _, log = finish(start("--console", "--seconds", 1))
    stays = json.loads(out)["stays"]
    totals = [s["totals"] for s in stays if s["khz"] == 26000 and s["totals"] != "813x533"]
    tool = runpy.run_path(str(ROOT/"tools/system/panel-timing.py"))
    stock = dict(hactive=720, hfp=47, hslen=4, hbp=42, vactive=480, vfp=33, vslen=4, vbp=16,
                 khz=26_000, flags=0x0a)
    wanted = (ROOT/"tools/system/kernel.sh").read_text().split("for hz in ", 1)[1].split("; do", 1)[0]
    records = [tool["pick"](stock, Fraction(x))[1] for x in wanted.replace("\\", " ").split()]
    assert totals == ["%dx%d" % tool["totals"](t) for t in records], totals
    assert len(stays) == 13 and log[-2:] == BACK
    # A retime is for the original panel only, like 120 Hz.
    panel.write_text("000000\n")
    untouched(start("--console"), "original panel")
    panel.write_text("305201\n")
    untouched(start("--sp60"), "640-wide")
    build("devices/rg35xxsp")
    board, spi = work/"board", work/"spi"
    board.write_bytes(b"anbernic,rg35xx-sp\0allwinner,sun50i-h700\0")
    spi.write_bytes(b"anbernic,rg35xx-sp-v2-panel\0panel-mipi-dpi-spi\0")
    sp = dict(SP="1", BOARD=str(board), SPI=str(spi))
    panel.write_text("000000\n")
    back = ["set 24000 720x560 fb 7", "drop"]
    out, _, log = finish(start("--sp60", **sp))
    result = json.loads(out)
    assert result["restored"] and result["end"] == "done" and log[-2:] == back
    assert [s["totals"] for s in result["stays"]] == ["720x560", "738x542", "720x560"]
    assert [s["ms"]["p50"] for s in result["stays"]] == [16.8, 16.667, 16.8]
    assert Fraction(24000, 738*542) == Fraction(26000, 813*533)
    for kwargs in ({"CRASH":"1"}, {"STUCK":"1"}):
        out, _, log = finish(start("--sp60", "--seconds", 0.1, **sp, **kwargs), 1)
        assert '"restored":true' in out and log[-2:] == back
    for args in ((), ("--sp60", "--console"), ("--sp60", "--look", "52000:813x533"),
                 ("--sp60", "--seconds", 10), ("--sp60", "--swaps", 2)):
        untouched(start(*args, **sp), "640-wide")
    for flag in ("OTHER_ACTIVE", "OTHER_CLOCK"):
        untouched(start("--sp60", **sp, **{flag:"1"}), "24 MHz")
    untouched(start("--sp60", **sp, OTHER_ENCODER="1"), "panel")
    untouched(start("--sp60", **dict(sp, BOARD=str(spi))), "24 MHz")
    spi.write_bytes(b"anbernic,rg35xx-sp-v2-panel-extra\0")
    untouched(start("--sp60", **sp), "24 MHz")
    print("PASS refresh-look always goes back to the mode it found")
finally:
    shutil.rmtree(work)
