#!/usr/bin/env python3
"""Host model of ordinary native early dispatch; never mount the host."""
from pathlib import Path
import runpy
import subprocess
import tempfile

ROCK = Path(__file__).resolve().parents[1]
convert = runpy.run_path(str(ROCK / "native-early-shell.py"))["continuation"]
shell = r'''#!/bin/sh
if /opt/bird/bird-early-fifo; then
  BIRD_FRESH_FIFO=yes
else
  BIRD_FRESH_FIFO=no
  /usr/bin/busybox mount -a
fi
echo 1 >/sys/kernel/rcu_expedited || :
printf "\033[H\033[J\033[?25l"
if [ -f /sys/devices/virtual/graphics/fbcon/cursor_blink ]; then
  echo 0 >/sys/devices/virtual/graphics/fbcon/cursor_blink
fi
bird_start init-start
unset BIRD_FRESH_FIFO
bird_console() { :; }
# main boot sequence
mount_flash
check_disks
mount_sysroot
mount_storage
prepare_sysroot
exec /usr/bin/busybox switch_root /sysroot /usr/lib/systemd/systemd
'''
candidate = convert(shell)
assert candidate.split("bird_console()")[1] == shell.split("bird_console()")[1]
assert candidate.count("--bird-native-ready") == 1
assert candidate.count("--bird-native-mounted") == 1
try:
    convert(shell.replace("bird_start init-start\n", ""))
except ValueError:
    pass
else:
    raise AssertionError("changed upstream anchor must fail closed")
model = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define BIRD_EARLY_INIT_HOST
#include "bird-early-init.c"
static const char *paths[128];
static int nextfd, mounts, unwinds, fifo, clones, pid_records, releases, kills, waits;
static int mount_fail, unwind_fail, log_fail, clone_fail, record_fail, hook_present, panel_missing;
static int brightness, blank, pipes, exec_fail, fifo_fail, mkdir_fail, pipe_fail;
static const char *mount_paths[] = {"/dev", "/proc", "/sys", "/run"};

long bird_test_call(long nr, long a, long b, long c, long d, long e) {
    (void)d; (void)e;
    if (nr == SYS_openat) {
        const char *path = (const char *)b;
        assert(a == AT_FDCWD && (c & O_CLOEXEC));
        if (log_fail && !strcmp(path, LOG)) return -2;
        if (panel_missing && strstr(path, "/backlight/")) return -2;
        assert(nextfd < 128);
        paths[nextfd] = path;
        return nextfd++;
    }
    if (nr == SYS_close) return 0;
    if (nr == SYS_read) {
        if (paths[a] && !strcmp(paths[a], "status") && exec_fail == clones) return 1;
        return 0;
    }
    if (nr == SYS_faccessat) return hook_present ? 0 : -2;
    if (nr == SYS_mount) {
        assert(mounts < 4 && !strcmp((const char *)b, mount_paths[mounts]));
        if (mount_fail == mounts + 1) return -5;
        mounts++;
        return 0;
    }
    if (nr == SYS_umount2) {
        assert(mounts > unwinds && !strcmp((const char *)a, mount_paths[mounts-unwinds-1]));
        unwinds++;
        return unwind_fail ? -5 : 0;
    }
    if (nr == SYS_mkdirat) {
        assert(mounts == 4 && !strcmp((const char *)b, "/run/bird"));
        return mkdir_fail ? -28 : 0;
    }
    if (nr == SYS_mknodat) {
        assert(mounts == 4 && !strcmp((const char *)b, "/run/bird/bird-storage-ready") &&
               c == (S_IFIFO | 0600));
        if (fifo_fail) return -28;
        fifo = 1; return 0;
    }
    if (nr == SYS_pipe2) {
        int *pipe = (int *)a;
        if (++pipes == pipe_fail) return -24;
        pipe[0] = nextfd++;
        pipe[1] = nextfd++;
        paths[pipe[0]] = pipes % 2 ? "gate-read" : "status";
        paths[pipe[1]] = pipes % 2 ? "barrier" : "status-write";
        return 0;
    }
    if (nr == SYS_clone) {
        assert(fifo && (panel_missing || (brightness && blank)));
        clones++;
        if (clone_fail == clones) return -11;
        return 100 + clones;
    }
    if (nr == SYS_write) {
        const char *path = paths[a];
        const char *data = (const char *)b;
        assert(path);
        if (!strcmp(path, WATCHDOG_FILE) || !strcmp(path, LAUNCHER_FILE)) {
            pid_records++;
            assert(c == 4);
            if (pid_records == record_fail) return -28;
            assert(data[0] == '1' && data[1] == '0' && data[2] == '0' + pid_records && data[3] == '\n');
        } else if (!strcmp(path, "barrier")) {
            assert(pid_records == releases + 1 && c == 1 && data[0] == '1');
            releases++;
        } else if (strstr(path, "/brightness")) {
            assert(c == 4 && !memcmp(data, "250\n", 4)); brightness = 1;
        } else if (strstr(path, "/bl_power")) {
            assert(brightness && c == 2 && !memcmp(data, "0\n", 2)); blank = 1;
        }
        return c;
    }
    if (nr == SYS_kill) { assert(a > 100); kills++; return 0; }
    if (nr == SYS_wait4) { assert(a > 100); if (c == 1) return 0; waits++; return a; }
    assert(!"unexpected syscall"); return -1;
}
static void reset(void) {
    nextfd=3; mounts=unwinds=fifo=clones=pid_records=releases=kills=waits=0;
    mount_fail=unwind_fail=log_fail=clone_fail=record_fail=hook_present=panel_missing=0;
    brightness=blank=pipes=exec_fail=fifo_fail=mkdir_fail=pipe_fail=0; memset(paths,0,sizeof(paths));
}
int main(void) {
    reset(); assert(prepare(0)==READY_ARG && releases==2 && !kills && !unwinds);
    for (int n=1; n<=4; n++) {
        reset(); mount_fail=n; assert(!prepare(0)); assert(mounts==n-1 && unwinds==n-1 && !clones);
    }
    reset(); mount_fail=3; unwind_fail=1; assert(prepare(0)==(const char *)-1 && !clones);
    reset(); hook_present=1; assert(!prepare(0) && !mounts);
    reset(); panel_missing=1; assert(prepare(0)==READY_ARG && releases==2);
    reset(); log_fail=1; assert(prepare(0)==MOUNTED_ARG && !clones);
    reset(); clone_fail=1; assert(prepare(0)==MOUNTED_ARG && !releases);
    reset(); clone_fail=2; assert(prepare(0)==MOUNTED_ARG && releases==1 && kills==1 && waits==1);
    reset(); record_fail=1; assert(prepare(0)==MOUNTED_ARG && !releases && kills==1 && waits==1);
    reset(); record_fail=2; assert(prepare(0)==MOUNTED_ARG && releases==1 && kills==2 && waits==2);
    reset(); mkdir_fail=1; assert(!prepare(0) && unwinds==4 && !clones);
    reset(); fifo_fail=1; assert(!prepare(0) && unwinds==4 && !clones);
    reset(); pipe_fail=1; assert(prepare(0)==MOUNTED_ARG && !clones);
    reset(); pipe_fail=2; assert(prepare(0)==MOUNTED_ARG && !clones);
    reset(); exec_fail=1; assert(prepare(0)==MOUNTED_ARG && releases==1 && kills==1 && waits==1);
    reset(); exec_fail=2; assert(prepare(0)==MOUNTED_ARG && releases==2 && kills==2 && waits==2);
    puts("19 native early-init host model cases passed");
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="bird-native-early-") as tmp:
    tmp = Path(tmp)
    (tmp / "shell").write_text(candidate)
    subprocess.run(["sh", "-n", tmp / "shell"], check=True)
    (tmp / "model.c").write_text(model)
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-I", ROCK / "stock-root", tmp / "model.c", "-o", tmp / "model"], check=True)
    subprocess.run([tmp / "model"], check=True)
