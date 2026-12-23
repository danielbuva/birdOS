#!/usr/bin/env python3
"""tools/a53/light-race.c against a pretend display.

It must count what a panel would have shown late, use the game's layer only when
the kernel can scale it, and bring the menu's picture back whatever ends it.
"""
from pathlib import Path
import json
import os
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

# Blanks come every 16.667 ms of real time, each reported 0 to 40 us late. The
# line register follows the same clock.
FAKE = r"""
#define _GNU_SOURCE
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define PERIOD (813 * 533 / 26e6 * 1e9)
static const char *const names[] = { "FB_ID", "CRTC_ID", "SRC_X", "SRC_Y", "SRC_W", "SRC_H", "CRTC_X", "CRTC_Y",
    "CRTC_W", "CRTC_H", "SCALING_FILTER", "type" };
static struct { uint32_t page, game; } *d;
static uint64_t wanted;
static unsigned blanks;

static void note(const char *what, unsigned a, unsigned b)
{
    FILE *f = fopen(getenv("NOTES"), "a");
    fprintf(f, "%s %u %u\n", what, a, b);
    fclose(f);
}
static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e9 + t.tv_nsec;
}
__attribute__((constructor)) static void start(void)
{
    d = mmap(NULL, sizeof(*d), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    d->page = 7;
}
int fake_open(const char *path, int flags, ...)
{
    if (!strncmp(path, "/dev/dri/card", 13)) return path[13] == '1' ? 100 : -1;
    if (!strcmp(path, "/dev/mem")) return -1;
    return openat(AT_FDCWD, path, flags);
}
int fake_close(int fd) { return fd == 100 ? 0 : close(fd); }
void *fake_mmap(void *at, size_t size, int prot, int flags, int fd, off_t offset)
{
    return mmap(at, size, prot, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
}
int fake_poll(struct pollfd *p, nfds_t n, int timeout)
{
    double due = wanted * PERIOD + wanted * 7919 % 40 * 1000;
    if (getenv("CRASH") && blanks > 200) abort();
    if (getenv("HANG") && blanks > 130) for (;;) pause();
    if (!wanted) return 0;
    while (now() < due) {
        if (!timeout) return 0;
        usleep(200);
    }
    return 1;
}
ssize_t fake_read(int fd, void *to, size_t size)
{
    if (fd != 100) return read(fd, to, size);
    struct drm_event_crtc_sequence e = { .base = { DRM_EVENT_CRTC_SEQUENCE, sizeof(e) },
        .time_ns = wanted * PERIOD + wanted * 7919 % 40 * 1000, .sequence = wanted };
    wanted = 0;
    blanks++;
    memcpy(to, &e, sizeof(e));
    return sizeof(e);
}
int fake_ioctl(int fd, unsigned long request, ...)
{
    va_list args;
    va_start(args, request);
    void *p = va_arg(args, void *);
    va_end(args);
    if (_IOC_TYPE(request) == 'E') {
        if (_IOC_NR(request) == 0x06) return strcpy(p, "H700 Gamepad"), 12;
        return 0;
    }
    if (request == DRM_IOCTL_SET_MASTER) return getenv("TAKEN") ? -1 : (note("master", 0, 0), 0);
    if (request == DRM_IOCTL_DROP_MASTER) return note("drop", 0, 0), 0;
    if (request == DRM_IOCTL_SET_CLIENT_CAP) return 0;
    if (request == DRM_IOCTL_MODE_GETRESOURCES) {
        struct drm_mode_card_res *r = p;
        ((uint32_t *)(uintptr_t)r->connector_id_ptr)[0] = 41;
        ((uint32_t *)(uintptr_t)r->crtc_id_ptr)[0] = 59;
        ((uint32_t *)(uintptr_t)r->crtc_id_ptr)[1] = 60;
        r->count_connectors = 1;
        r->count_crtcs = 2;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_GETCONNECTOR) {
        struct drm_mode_get_connector *c = p;
        c->connector_type = DRM_MODE_CONNECTOR_DPI;
        c->encoder_id = 51;
        c->count_modes = 4;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_GETENCODER) return ((struct drm_mode_get_encoder *)p)->crtc_id = 60, 0;
    if (request == DRM_IOCTL_MODE_GETCRTC) {
        struct drm_mode_crtc *c = p;
        c->mode = (struct drm_mode_modeinfo){ .clock = 26000, .htotal = 813, .vtotal = 533, .hdisplay = 720, .vdisplay = 480 };
        c->fb_id = d->page; c->mode_valid = 1;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_GETPLANERESOURCES) {
        struct drm_mode_get_plane_res *r = p;
        for (int i = 0; i < 4; i++) ((uint32_t *)(uintptr_t)r->plane_id_ptr)[i] = 30 + i;
        return r->count_planes = 4, 0;
    }
    if (request == DRM_IOCTL_MODE_GETPLANE) {       /* 30 belongs to the other screen */
        struct drm_mode_get_plane *g = p;
        return g->possible_crtcs = g->plane_id == 30 ? 1 : 2, 0;
    }
    if (request == DRM_IOCTL_MODE_OBJ_GETPROPERTIES) {
        struct drm_mode_obj_get_properties *g = p;
        uint32_t *ids = (uint32_t *)(uintptr_t)g->props_ptr;
        uint64_t *v = (uint64_t *)(uintptr_t)g->prop_values_ptr;
        int scales = getenv("SCALES") && g->obj_id == 31;
        g->count_props = 0;
        for (int i = 0; i < 12; i++) {
            if (i == 10 && !scales) continue;
            ids[g->count_props] = 200 + i;
            v[g->count_props++] = i == 11 ? g->obj_id == 32 : g->obj_id == 32 && i < 2 ? (i ? 60 : 7) : 0;
        }
        return 0;
    }
    if (request == DRM_IOCTL_MODE_GETPROPERTY) {
        struct drm_mode_get_property *g = p;
        return strcpy(g->name, names[g->prop_id - 200]), 0;
    }
    if (request == DRM_IOCTL_MODE_CREATE_DUMB) {
        struct drm_mode_create_dumb *c = p;
        c->pitch = c->width * c->bpp / 8; c->size = c->pitch * c->height; c->handle = 1;
        note("buffer", c->width, c->height);
        return 0;
    }
    if (request == DRM_IOCTL_MODE_ADDFB2) return ((struct drm_mode_fb_cmd2 *)p)->fb_id = 100, 0;
    if (request == DRM_IOCTL_MODE_MAP_DUMB) return 0;
    if (request == DRM_IOCTL_MODE_SETCRTC) {
        d->page = ((struct drm_mode_crtc *)p)->fb_id;
        return note("page", d->page, 0), 0;
    }
    if (request == DRM_IOCTL_MODE_SETPLANE) {
        struct drm_mode_set_plane *s = p;
        d->game = s->fb_id;
        return note("layer", s->plane_id, s->fb_id), 0;
    }
    if (request == DRM_IOCTL_MODE_ATOMIC) {
        struct drm_mode_atomic *a = p;
        uint32_t *o = (uint32_t *)(uintptr_t)a->objs_ptr, *c = (uint32_t *)(uintptr_t)a->count_props_ptr;
        uint32_t *k = (uint32_t *)(uintptr_t)a->props_ptr;
        uint64_t *v = (uint64_t *)(uintptr_t)a->prop_values_ptr;
        static const uint64_t want[13] = { 100, 60, 0, 0, 240 << 16, 160 << 16, 0, 0, 720, 480, 1, 0, 0 };
        static const uint32_t keys[13] = { 200, 201, 202, 203, 204, 205, 206, 207, 208, 209, 210, 200, 201 };
        if (a->count_objs != 2 || c[0] != 11 || c[1] != 2 || memcmp(v, want, sizeof(want)) || memcmp(k, keys, sizeof(keys)))
            return errno = EINVAL, -1;
        d->page = 0;
        d->game = 100;
        return note("atomic", o[0], o[1]), 0;
    }
    if (request == DRM_IOCTL_CRTC_QUEUE_SEQUENCE) {
        struct drm_crtc_queue_sequence *q = p;
        if (q->crtc_id != 60 || q->flags != DRM_CRTC_SEQUENCE_RELATIVE) return errno = EINVAL, -1;
        wanted = (uint64_t)(now() / PERIOD) + q->sequence;
        return 0;
    }
    errno = EINVAL;
    return -1;
}
"""

work = Path(tempfile.mkdtemp())
try:
    (work/"fake.c").write_text(FAKE)
    subprocess.run([cc, "-c", "-O1", "-w", work/"fake.c", "-o", work/"fake.o"], check=True)
    subprocess.run([cc, "-c", "-O1", "-U_FORTIFY_SOURCE", "-Wall", "-Wextra", "-Werror", "-Wno-sign-compare",
                    f"-I{ROOT/'launcher'}", "-Dopen=fake_open", "-Dioctl=fake_ioctl", "-Dmmap=fake_mmap",
                    "-Dread=fake_read", "-Dpoll=fake_poll", "-Dclose=fake_close",
                    ROOT/"tools/a53/light-race.c", "-o", work/"race.o"], check=True)
    subprocess.run([cc, work/"fake.o", work/"race.o", "-o", work/"race"], check=True)
    pad = work/"pad"
    os.mkfifo(pad)
    keep = os.open(pad, os.O_RDWR)              # the pad stays plugged in
    count = 0

    def start(*args, pad=pad, **env):
        global count
        count += 1
        notes = work/f"notes{count}"
        notes.touch()
        p = subprocess.Popen([work/"race", "--pad", pad, *map(str, args)], text=True, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env={"NOTES": str(notes), **env})
        p.notes = notes
        return p

    def finish(p, code=0):
        out, err = p.communicate(timeout=60)
        assert p.returncode == code, (p.returncode, out, err)
        return out, err, p.notes.read_text().splitlines()

    BACK = ["page 7 0", "drop 0 0"]
    BACK_SCALED = ["page 7 0", "layer 31 0", "drop 0 0"]

    # The ordinary layer when nothing scales, or when asked for.
    out, _, log = finish(start("--seconds", 2, "--work", 6, "--spare", 4))
    r = json.loads(out)
    assert r["layer"] == "plain" and r["restored"] and r["end"] == "done" and log[-2:] == BACK
    assert log[1:3] == ["buffer 720 480", "page 100 0"], log
    assert r["pictures"] + r["lost_pictures"] == 119 or r["pictures"] + r["lost_pictures"] == 120, r
    assert r["lines"] == r["pictures"] * 160 and abs(r["hz"] - 60.0006) < 0.001, r
    assert abs(r["drift_ppm"]) < 50, r
    # Six milliseconds of work against fifteen of light: far ahead at the end.
    assert 7 < r["ahead_ms"]["p50"] < 10 and r["early"] == 0, r
    host_ok = r["woke_late_ms"] < 2
    if host_ok:
        assert r["late"] == 0 and 2 < r["ahead_ms"]["least"] <= 4.05, r
    assert json.loads(finish(start("--plain", "--seconds", 0.5, SCALES="1"))[0])["layer"] == "plain"

    # The game's layer. The other screen's one is left alone.
    out, _, log = finish(start("--seconds", 1, "--work", 15.5, "--spare", 3, SCALES="1"))
    r = json.loads(out)
    assert r["layer"] == "scaled" and r["restored"] and log[-3:] == BACK_SCALED, log
    assert log[1:3] == ["buffer 240 160", "atomic 31 32"], log
    if r["woke_late_ms"] < 2:                   # slower than the light: the last line decides
        assert r["ahead_ms"]["p50"] < 4 and r["ahead_ms"]["least"] < 3.2, r

    # Behind the light on purpose: every picture is late, and says so.
    r = json.loads(finish(start("--seconds", 0.5, "--work", 15, "--spare", -1))[0])
    assert r["late_pictures"] == r["pictures"] > 0 and r["ahead_ms"]["least"] < -0.9, r

    # The sweep stops at a press and tells how much was left. The bottom is in time.
    p = start("--sweep")
    time.sleep(2.2 + 4.5)                       # 128 blanks, then the third step
    os.write(keep, bytes(16) + (1).to_bytes(2, "little") + (304).to_bytes(2, "little") + (1).to_bytes(4, "little"))
    r = json.loads(finish(p)[0])
    assert r["test"] == "sweep" and r["end"] == "button" and 1.6 <= r["spare_ms"] <= 1.9, r

    # Whatever ends it, the menu is back.
    p, q, h = start("--seconds", 20, SCALES="1"), start(CRASH="1"), start("--seconds", 0.1, "--busy", 1, HANG="1")
    time.sleep(3)
    p.send_signal(signal.SIGTERM)
    out, _, log = finish(p, 1)
    assert '"stopped":"signal","restored":true' in out and log[-3:] == BACK_SCALED
    out, _, log = finish(q, 1)
    assert "working half failed" in out and '"restored":true' in out and log[-2:] == BACK
    out, _, log = finish(h, 1)
    assert '"stopped":"time limit","restored":true' in out and log[-2:] == BACK

    # Nothing is touched without the screen or the buttons.
    _, err, log = finish(start(TAKEN="1"), 1)
    assert "Go back to the menu" in err and not log
    _, err, log = finish(start(pad="/nothing"), 1)
    assert "buttons" in err and not log
    finish(start("--work", 20), 2)
    if not host_ok:
        print("note: this host woke too late to judge the timing")
    print("PASS light-race counts late lines and always brings the menu's picture back")
finally:
    shutil.rmtree(work)
