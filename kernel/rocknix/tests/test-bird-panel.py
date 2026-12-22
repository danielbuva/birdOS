#!/usr/bin/env python3
"""bird-panel.c: what it answers for each reply of the panel and pin PE6."""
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
#define BIRD_PANEL_HOST
#include "bird-panel.c"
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
static int asked, pin, pin_reads, open_files;
int sys_open(const char *path) {
    if (!strcmp(path, PANEL_ID)) { if (!ids[asked]) { asked++; return -2; } open_files++; return 100; }
    assert(!strncmp(path, "/dev/gpiochip", 13));
    if (path[13] > '1') return -2;
    open_files++;
    return path[13] - '0';                      /* chip 1 is the main one */
}
long sys_read(int fd, void *to, unsigned long size) {
    const char *id = ids[asked++];
    assert(fd == 100 && size == 8);
    memcpy(to, id, strlen(id));
    return (long)strlen(id);
}
int sys_close(int fd) { (void)fd; open_files--; return 0; }
void settle(void) {}
int sys_ioctl(int fd, unsigned long request, void *argument) {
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
    ids[0] = a; ids[1] = b; ids[2] = c; asked = pin_reads = 0; pin = level;
    result = panel();
    assert(!open_files);
    return result;
}
int main(void) {
    const char *ok = "305201\n", *no = "970300\n", *none = "ffffff\n";
    assert(run(ok, no, no, 1) == 0 && asked == 1 && !pin_reads);  /* one answer settles it */
    assert(run(none, NULL, ok, 1) == 0 && !pin_reads);            /* a bad read is asked again */
    assert(run(no, no, no, 1) == 10);                             /* both signs agree */
    assert(run(none, none, none, 1) == 10);
    assert(run(no, no, no, 0) == 0);                              /* they disagree: original */
    assert(run(no, no, no, -1) == 1);                             /* the pin can't be read */
    assert(run(NULL, NULL, NULL, 1) == 1 && !pin_reads);          /* the panel never answered */
    assert(run("30520\n", "3052011", NULL, 1) == 1);              /* not an ID */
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
    clang = shutil.which("clang")
    if clang:
        subprocess.run([clang, "--target=aarch64-linux-gnu", "-mcpu=cortex-a53", "-Os", "-ffreestanding",
                        "-fno-builtin", "-nostdlib", "-Wall", "-Wextra", "-Werror", "-c",
                        str(ROOT/"launcher/bird-panel.c"), "-o", str(Path(tmp)/"arm.o")], check=True)
print("bird-panel: original, revised and unreadable units ok")
