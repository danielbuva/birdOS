#!/usr/bin/env python3
"""A game's group collected by its owner while another asks about it.

The exit control and the game's owner watch the same group, and whoever sees it
empty first removes it. The loser's open or read of cgroup.events then fails.
That is GONE, not UNKNOWN (docs/POWER_OFF.md). Here a plain folder stands for
the group, and the removal is made to happen between the two looks.
"""
import subprocess
import tempfile
from pathlib import Path

from systemd_fixture import systemd_flags

ROOT = Path(__file__).resolve().parents[3]
CC, CFLAGS, LIBS = systemd_flags()

PROBE = r'''
#define main scope_main
#include "tools/system/bird-scope.c"
#undef main
static enum { STAYS, BEFORE_OPEN, BEFORE_READ, BY_HALVES, NEVER, BROKEN } collect;
static int looks;
static char group[160], events[176];
static void collected(void) { unlink(events); rmdir(group); }
int __real_open(const char *, int, ...);
ssize_t __real_read(int, void *, size_t);
int __wrap_open(const char *path, int flags, ...)
{
    if (!strcmp(path, events) && collect == BEFORE_OPEN)
        collected();
    if (!strcmp(path, events) && collect == BY_HALVES) {
        if (++looks == 1)
            unlink(events);         /* the files go first */
        else
            rmdir(group);
    }
    if (!strcmp(path, events) && collect == NEVER)
        unlink(events);
    return __real_open(path, flags, 0600);
}
ssize_t __wrap_read(int fd, void *to, size_t n)
{
    if (collect == BEFORE_READ) {
        collected();
        errno = ENODEV;     /* what kernfs answers for a removed file */
        return -1;
    }
    if (collect == BROKEN) {
        errno = EIO;        /* the group is still there: never GONE */
        return -1;
    }
    return __real_read(fd, to, n);
}
int main(void)
{
    struct scope s = { .name = "bird-content-0123abcd-7-9.scope" };
    native_path(s.name, NULL, group, sizeof(group));
    snprintf(events, sizeof(events), "%s/cgroup.events", group);
    const int want[] = { ACTIVE, GONE, GONE, GONE, UNKNOWN, UNKNOWN };
    for (collect = STAYS; collect <= BROKEN; collect++) {
        struct stat st;
        int fd = -1;
        if ((mkdir(group, 0755) && errno != EEXIST) || stat(group, &st) ||
            (fd = __real_open(events, O_WRONLY | O_CREAT | O_TRUNC, 0600)) < 0 ||
            write(fd, "populated 1\n", 12) != 12 || close(fd))
            return 9;
        native_identity(&s, st.st_ino);
        int got = native_inspect(&s);
        if (got != want[collect]) {
            fprintf(stderr, "case %d: %d, not %d\n", collect, got, want[collect]);
            return 1;
        }
        collected();
    }
    return 0;
}
'''

with tempfile.TemporaryDirectory() as tmp:
    (Path(tmp) / "slice").mkdir()
    (Path(tmp) / "content-tuples.h").write_text('{"GB", "gb", "gambatte", "retroarch", "gambatte_p2", "gambatte_p2_s1"},\n')
    probe = Path(tmp) / "probe.c"
    probe.write_text(PROBE)
    program = Path(tmp) / "probe"
    subprocess.run([CC, *CFLAGS, "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                    "-U_FORTIFY_SOURCE", "-D_FORTIFY_SOURCE=0",
                    f'-DCGROUP_SLICE="{tmp}/slice/"', f"-I{tmp}", f"-I{ROOT}",
                    "-Wl,--wrap=open,--wrap=read", "-o", program, probe, *LIBS], check=True)
    subprocess.run([program], check=True)
print("ok: a group collected between two looks is gone, a read error is unknown")
