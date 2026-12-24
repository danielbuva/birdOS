#!/usr/bin/env python3
"""bird-panel.h: what it answers for each reply of the panel and pin PE6."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
cc = os.environ.get("CC") or shutil.which("clang") or shutil.which("cc")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)

HOST = r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int u32;
typedef unsigned long long u64;
static int same(const char *a, const char *b) { return !strcmp(a, b); }
static long sys_open(const char *path);
static long sys_read(long fd, void *to, u64 size);
static void sys_close(long fd);
static long sys_ioctl(long fd, u64 request, void *argument);
static void pause_ns(long ns);
#include "bird-panel.h"
#ifdef __linux__
#include <linux/gpio.h>
_Static_assert(sizeof(struct chip) == sizeof(struct gpiochip_info), "chip");
_Static_assert(sizeof(struct request) == sizeof(struct gpio_v2_line_request), "request");
_Static_assert(__builtin_offsetof(struct request, flags) == __builtin_offsetof(struct gpio_v2_line_request, config), "config");
_Static_assert(__builtin_offsetof(struct request, num_lines) == __builtin_offsetof(struct gpio_v2_line_request, num_lines), "lines");
_Static_assert(__builtin_offsetof(struct request, fd) == __builtin_offsetof(struct gpio_v2_line_request, fd), "fd");
_Static_assert(sizeof(struct values) == sizeof(struct gpio_v2_line_values), "values");
_Static_assert(GET_CHIP == GPIO_GET_CHIPINFO_IOCTL, "GET_CHIP");
_Static_assert(GET_LINE == GPIO_V2_GET_LINE_IOCTL, "GET_LINE");
_Static_assert(GET_VALUES == GPIO_V2_LINE_GET_VALUES_IOCTL, "GET_VALUES");
_Static_assert(INPUT_PULL_UP == (GPIO_V2_LINE_FLAG_INPUT | GPIO_V2_LINE_FLAG_BIAS_PULL_UP), "flags");
#endif
static const char *ids[3];
static int asked, busy, pin, pin_reads, open_files;
static long sys_open(const char *path) {
    if (!strcmp(path, PANEL_ID)) { if (asked == 3 || !ids[asked]) return -2; open_files++; return 100; }
    assert(!strncmp(path, "/dev/gpiochip", 13));
    if (path[13] > '1') return -2;
    open_files++;
    return path[13] - '0';                      /* chip 1 is the main one */
}
static long sys_read(long fd, void *to, u64 size) {
    const char *id;
    assert(fd == 100 && size == 8);
    if (busy) { busy--; return -11; }            /* still waking */
    id = ids[asked++];
    if (id[0] == '!') return -5;                 /* awake, but the read failed */
    memcpy(to, id, strlen(id));
    return (long)strlen(id);
}
static void sys_close(long fd) { (void)fd; open_files--; }
static long waited;
static void pause_ns(long ns) { waited += ns; }
static long sys_ioctl(long fd, u64 request, void *argument) {
    if (request == GET_CHIP) {
        struct chip *c = argument;
        strcpy(c->label, fd == 1 ? "300b000.pinctrl" : "7022000.pinctrl");
        c->lines = 288;
        return 0;
    }
    if (request == GET_LINE) {
        struct request *r = argument;
        assert(fd == 1 && r->offsets[0] == 134 && r->num_lines == 1 && r->flags == 0x104 && !r->num_attrs);
        if (pin < 0) return -16;
        r->fd = 50; open_files++;
        return 0;
    }
    assert(request == GET_VALUES && fd == 50);
    pin_reads++;
    ((struct values *)argument)->bits = (u64)pin;
    return 0;
}
static int run(const char *a, const char *b, const char *c, int level) {
    int result;
    ids[0] = a; ids[1] = b; ids[2] = c; asked = pin_reads = 0; waited = 0; pin = level;
    result = which_panel();
    assert(!open_files);
    return result;
}
int main(void) {
    const char *ok = "305201\n", *no = "970300\n", *none = "ffffff\n", *failed = "!";
    assert(run(ok, no, no, 1) == 0 && asked == 1 && !pin_reads);  /* one answer settles it */
    assert(run(none, no, ok, 1) == 0 && !pin_reads);              /* a wrong read is asked again */
    busy = 5;
    assert(run(ok, no, no, 1) == 0 && waited == 500000000);       /* so is a panel still waking */
    assert(run(no, no, no, 1) == REVISED_PANEL);                             /* both signs agree */
    assert(run(none, none, none, 1) == REVISED_PANEL);
    assert(run(no, no, no, 0) == 0);                              /* they disagree: original */
    assert(run(no, no, no, -1) == UNKNOWN_PANEL);                             /* the pin can't be read */
    assert(run(failed, failed, failed, 1) == REVISED_PANEL);
    assert(run(failed, failed, failed, 0) == 0);
    assert(run(failed, ok, no, 1) == 0 && !pin_reads);            /* one failed read is asked again */
    busy = 100;
    assert(run(no, no, no, 1) == UNKNOWN_PANEL && !pin_reads);    /* it never woke */
    busy = 0;
    assert(run(NULL, NULL, NULL, 1) == UNKNOWN_PANEL && !pin_reads);          /* the panel never answered */
    assert(run("30520\n", "3052011", NULL, 1) == UNKNOWN_PANEL);              /* not an ID */
    puts("ok");
    return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    source, program = Path(tmp)/"host.c", Path(tmp)/"host"
    source.write_text(HOST)
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", str(ROOT/"launcher"),
                    str(source), "-o", str(program)], check=True)
    assert subprocess.check_output([str(program)], text=True) == "ok\n"
print("bird-panel: original, revised and unreadable units ok")
