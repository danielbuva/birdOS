#!/usr/bin/env python3
"""Host model of ordinary native early dispatch; never mount the host."""
from pathlib import Path
import os
import runpy
import shutil
import shlex
import subprocess
import sys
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
static int anchor_checks, anchor_sleeps, anchor_ready_at, anchor_unsupported, anchor_incomplete;
static int sleep_interrupted, sleep_failed, anchor_empty;
static const char *mount_paths[] = {"/dev", "/proc", "/sys", "/run"};

long bird_test_call(long nr, long a, long b, long c, long d, long e) {
    if (nr == SYS_statx) {
        struct anchor_stat *st = (struct anchor_stat *)e;
        assert(a == AT_FDCWD && !strcmp((const char *)b, STORAGE_MARKER));
        assert(c == 0 && d == STATX_SIZE);
        ++anchor_checks;
        if (anchor_unsupported) return -38;
        if (anchor_incomplete) { st->mask = 0; return 0; }
        if (anchor_ready_at && anchor_checks >= anchor_ready_at) {
            st->mask = STATX_SIZE;
            st->size = 21;
            return 0;
        }
        if (anchor_empty) { st->mask = STATX_SIZE; st->size = 0; return 0; }
        return -2;
    }
    if (nr == SYS_nanosleep) {
        long *pause = (long *)a, *remaining = (long *)b;
        ++anchor_sleeps;
        assert(pause[0] == 0 && pause[1] > 0 && pause[1] <= 1000000);
        if (sleep_failed) return -22;
        if (sleep_interrupted) {
            sleep_interrupted = 0;
            remaining[0] = 0;
            remaining[1] = 500000;
            return -4;
        }
        return 0;
    }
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
    anchor_checks=anchor_sleeps=anchor_ready_at=anchor_unsupported=anchor_incomplete=sleep_interrupted=sleep_failed=anchor_empty=0;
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
    assert(!strcmp(WAIT_ARG, "--bird-native-wait-storage"));
    reset(); anchor_ready_at=1; assert(wait_storage_anchor()==0 && anchor_checks==1 && anchor_sleeps==0);
    reset(); anchor_ready_at=4; assert(wait_storage_anchor()==0 && anchor_checks==4 && anchor_sleeps==3);
    reset(); anchor_ready_at=500; assert(wait_storage_anchor()==0 && anchor_checks==500 && anchor_sleeps==499);
    reset(); anchor_ready_at=501; assert(wait_storage_anchor()==2 && anchor_checks==500 && anchor_sleeps==500);
    reset(); anchor_unsupported=1; assert(wait_storage_anchor()==1 && anchor_checks==1 && anchor_sleeps==0);
    reset(); anchor_incomplete=1; assert(wait_storage_anchor()==1 && anchor_checks==1 && anchor_sleeps==0);
    reset(); anchor_ready_at=2; sleep_interrupted=1;
    assert(wait_storage_anchor()==0 && anchor_checks==2 && anchor_sleeps==2);
    reset(); anchor_empty=1; anchor_ready_at=3;
    assert(wait_storage_anchor()==0 && anchor_checks==3 && anchor_sleeps==2);
    reset(); sleep_failed=1; assert(wait_storage_anchor()==1 && anchor_checks==1 && anchor_sleeps==1);
    puts("19 native early-init host model cases passed");
    puts("9 native storage-anchor wait model cases passed");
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

    busybox = shutil.which("busybox")
    if busybox:
        # Exercise the shell authority with an ordinary FIFO and private
        # marker/diagnostics, never the host's /run/bird or actual devices.
        original = (ROCK / "stock-root/bird-early.sh").read_text()
        for name, native, status, ready in (
                ("native-ready", True, 0, True),
                ("native-timeout", True, 2, False),
                ("native-fallback", True, 1, True),
                ("legacy-ready", False, 99, True)):
            work = tmp / name
            work.mkdir()
            run = work / "run"
            run.mkdir()
            helper = work / "native-init"
            continuation = work / "native-shell"
            helper.write_text(f"#!/bin/sh\nexit {status}\n")
            helper.chmod(0o755)
            if native:
                continuation.touch(mode=0o755)
            fifo = run / "bird-storage-ready"
            os.mkfifo(fifo)
            if ready:
                (run / "bird-storage-anchor-ready").write_text("ready\n")
            script = work / "bird-early.sh"
            script.write_text(original.replace("BUSYBOX=/usr/bin/busybox", f"BUSYBOX={busybox}")
                              .replace("RUN=/run/bird", f"RUN={run}")
                              .replace("/bird-init-shell", str(continuation))
                              .replace("/init --bird-native-wait-storage", f"{helper} --bird-native-wait-storage")
                              .replace("/sys/class/leds/", f"{work}/leds/"))
            fd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
            try:
                subprocess.run([busybox, "ash", script, "root-ready"], check=True, timeout=10)
                assert os.read(fd, 32) == b"ready\n", name
            finally:
                os.close(fd)
            disarm = run / "boot-watchdog-disarmed"
            if ready:
                assert disarm.read_bytes() == b"storage-anchor-ready\n", name
            else:
                assert not disarm.exists(), name
                assert "storage timeout wait_ms=500" in (run / "initramfs-launcher.log").read_text(), name
        print("4 real BusyBox storage-anchor shell authority cases passed")

        # For handoff, the ordinary one-line PID record should need no
        # extra processes at all. Unusual records retain the old cat/kill
        # observation and diagnostics. Probe only our own child.
        work = tmp / "handoff"
        work.mkdir()
        run = work / "run"
        run.mkdir()
        calls = work / "calls"
        wrapper = work / "busybox"
        wrapper.write_text("#!/bin/sh\nprintf '%s\\n' \"$1\" >>" +
                           shlex.quote(str(calls)) + "\nexec " +
                           shlex.quote(busybox) + " \"$@\"\n")
        wrapper.chmod(0o755)
        script = work / "bird-early.sh"
        script.write_text(original.replace("BUSYBOX=/usr/bin/busybox", f"BUSYBOX={wrapper}")
                          .replace("RUN=/run/bird", f"RUN={run}")
                          .replace("/sys/class/leds/", f"{work}/leds/"))
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            record = run / "initramfs-launcher.pid"
            log = run / "initramfs-launcher.log"
            for data, expected, missing in (
                    (f"{child.pid}\n", [], False),
                    (f"{child.pid}\n\n", ["cat", "kill"], False),
                    (str(child.pid), ["cat", "kill"], False),
                    ("not-a-pid\n", ["cat"], True)):
                record.write_text(data)
                calls.write_text("")
                log.write_text("")
                subprocess.run([busybox, "ash", script, "handoff"], check=True, timeout=5)
                assert calls.read_text().splitlines() == expected, data
                assert ("owner missing" in log.read_text()) == missing, data
        finally:
            child.terminate()
            child.wait(timeout=5)
        print("4 real BusyBox handoff cases passed")

        # The actual overlay AWK rewrite replaces only the proc read;
        # tokenization and the recovery/boot parser body stay unchanged.
        builder = (ROCK / "build-stock-root-early-initramfs.sh").read_text()
        start = builder.index("'\n", builder.index("awk -v source_overlay=")) + 2
        end = builder.index("' \"$OFFICIAL_INIT\" >", start)
        rewrite = tmp / "cmdline-rewrite.awk"
        rewrite.write_text(builder[start:end])
        fixture = "#!/bin/sh\nfor arg in $(cat /proc/cmdline); do\n  printf '<%s>\\n' \"$arg\"\ndone\n"
        generated = subprocess.run(["awk", "-v", "source_overlay=1", "-f", rewrite],
                                   input=fixture, text=True, capture_output=True, check=True).stdout
        assert "for arg in $BIRD_CMDLINE; do" in generated
        assert "unset BIRD_CMDLINE BIRD_EXTRA_CMDLINE" in generated
        assert "printf '<%s>\\n' \"$arg\"" in generated
        work = tmp / "cmdline"
        work.mkdir()
        data = work / "cmdline"
        scripts = []
        for name, body in (("legacy", fixture), ("candidate", generated)):
            script = work / name
            script.write_text(body.replace("/proc/cmdline", str(data)))
            scripts.append(script)
        for raw in ("boot=LABEL=BIRD disk=FILE=BIRD-STORAGE quiet\n",
                    " boot=LABEL=BIRD\tquiet progress  \n",
                    "boot=LABEL=BIRD\ndisk=FILE=BIRD-STORAGE quiet\n",
                    "boot=LABEL=BIRD quiet", "\n", ""):
            data.write_text(raw)
            old, new = [subprocess.run([busybox, "ash", path], cwd=work,
                                       stdout=subprocess.PIPE, check=True).stdout
                        for path in scripts]
            assert old == new, raw
        print("6 real BusyBox command-line tokenization cases passed")

        # The live release lookup must still take the stock mismatch path
        # for an absent module tree, including when uname's personality
        # can differ from the UTS sysctl. No reads from real card paths.
        fixture = '''#!/bin/sh
prepare_sysroot() {
  if [ ! -d "/sysroot/usr/lib/kernel-overlays/base/lib/modules/$(uname -r)/" -a -f "/sysroot/usr/lib/systemd/systemd" ]; then
    printf 'mismatch\\n'
  else
    printf 'normal\\n'
  fi
}
prepare_sysroot
'''
        generated = subprocess.run(["awk", "-v", "source_overlay=1", "-f", rewrite],
                                   input=fixture, text=True, capture_output=True, check=True).stdout
        assert '$BIRD_KERNEL_RELEASE/' in generated
        work = tmp / "kernel-release"
        work.mkdir()
        sysroot = work / "sysroot"
        modules = sysroot / "usr/lib/kernel-overlays/base/lib/modules"
        modules.mkdir(parents=True)
        (modules / "7.0.11").mkdir()
        marker = sysroot / "usr/lib/systemd/systemd"
        marker.parent.mkdir(parents=True)
        personality, release = work / "personality", work / "osrelease"
        calls = work / "calls"
        scripts = []
        for name, body in (("legacy", fixture), ("candidate", generated)):
            script = work / name
            body = (body.replace("/sysroot/", str(sysroot) + "/")
                        .replace("/proc/self/personality", str(personality))
                        .replace("/proc/sys/kernel/osrelease", str(release)))
            # Match the actual fallback stdout and return status, without
            # changing the tested shell's real Linux personality.
            script.write_text(body.replace("prepare_sysroot() {", "uname() { printf 'call\\n' >>" +
                shlex.quote(str(calls)) + "; printf '%s' \"$TEST_UNAME\"; return \"$TEST_UNAME_STATUS\"; }\nprepare_sysroot() {", 1))
            scripts.append(script)
        for perso, rel, uname, status, expected, fast in (
                ("00000000\n", "7.0.11\n", "7.0.11\n", 0, "normal", True),
                ("00000000\n", "7.0.12\n", "7.0.12\n", 0, "mismatch", True),
                ("00020000\n", "7.0.11\n", "2.6.60\n", 0, "mismatch", False),
                (None, "7.0.11\n", "7.0.12\n", 0, "mismatch", False),
                ("00000000\n", None, "7.0.11\n", 0, "normal", False),
                ("00000000\nextra\n", "7.0.11\n", "7.0.12\n", 0, "mismatch", False),
                ("00000000\n", "7.0.11\nextra\n", "7.0.12\n", 0, "mismatch", False),
                ("00000000\n", "7.0.11", "7.0.12\n", 0, "mismatch", False),
                ("00000000\n", "\n", "7.0.12\n", 0, "mismatch", False),
                ("00000000\n", "7.0.11 weird\n", "7.0.12\n", 0, "mismatch", False),
                ("00000000\n", None, "7.0.12\n", 1, "mismatch", False)):
            marker.touch()
            for path, data in ((personality, perso), (release, rel)):
                path.unlink(missing_ok=True)
                if data is not None:
                    path.write_text(data)
            for with_marker in (True, False):
                if not with_marker:
                    marker.unlink()
                for index, script in enumerate(scripts):
                    calls.write_text("")
                    result = subprocess.run([busybox, "ash", script], cwd=work, capture_output=True,
                                            check=True, env=dict(os.environ, TEST_UNAME=uname,
                                                                 TEST_UNAME_STATUS=str(status)))
                    assert result.stdout.decode().strip() == (expected if with_marker else "normal"), (perso, rel, script, result)
                    assert calls.read_text().count("call\n") == (0 if index == 1 and fast else 1), (perso, rel, script)
        print("22 real BusyBox live-release compatibility and fallback cases passed")
