#!/usr/bin/env python3
"""The small /init of an early archive in two parts: every step that can fail, and the files it makes. Never mounts the host."""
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
static int mount_fail, unwind_fail, log_fail, clone_fail, record_fail, panel_missing;
static int second_missing, second_refused, busybox_missing, trailer_at, umasks;
static char second[128];
#ifdef BIRD_PANEL_CONTROLS_BACKLIGHT
enum { early_unblank = 0 };
#else
enum { early_unblank = 1 };
#endif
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
        if (strstr(path, "/bl_power")) assert(early_unblank);
        if (panel_missing && strstr(path, "/backlight/")) return -2;
        if (!strcmp(path, SECOND_PART)) {
            /* The menu runs, and nothing that needs a shell does. */
            assert(clones == 2 && releases == 1);
            if (second_missing) return -2;
            if (second_refused) return -13;
        }
        assert(nextfd < 128);
        paths[nextfd] = path;
        return nextfd++;
    }
    if (nr == SYS_close) return 0;
    if (nr == SYS_read) {
        if (paths[a] && !strcmp(paths[a], "status") && exec_fail == clones) return 1;
        if (paths[a] && !strcmp(paths[a], SECOND_PART) && trailer_at < 124) {
            long n = c < 7 ? c : 7;
            if (n > 124 - trailer_at) n = 124 - trailer_at;
            memcpy((void *)b, second + trailer_at, n);
            trailer_at += n;
            return n;
        }
        return 0;
    }
    if (nr == SYS_faccessat) { assert(!strcmp((const char *)b, BUSYBOX)); return busybox_missing ? -2 : 0; }
    if (nr == SYS_umask) { assert(a == (umasks++ % 2 ? 022 : 0)); return 022; }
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
        clones++;
        /* The guard comes first, the shell's deadline once the files are there. */
        assert(fifo && (clones == 1 ? !brightness : panel_missing || (brightness && blank == early_unblank)));
        assert(clones < 3 || second_missing || trailer_at == 124);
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
            assert(data[0] == '1' && data[1] == '0' && data[2] == '1' + pid_records && data[3] == '\n');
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
    mount_fail=unwind_fail=log_fail=clone_fail=record_fail=panel_missing=0;
    second_missing=second_refused=busybox_missing=trailer_at=umasks=0; part_at=part_end=0;
    memset(second, 0, sizeof(second));
    sprintf(second, "070701%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d%08x%8dTRAILER!!!", 0,0,0,0,0,0,0,0,0,0,0,11,0);
    for (int i = 0; i < 110; i++) if (second[i] == ' ') second[i] = '0';
    brightness=blank=pipes=exec_fail=fifo_fail=mkdir_fail=pipe_fail=0; memset(paths,0,sizeof(paths));
    anchor_checks=anchor_sleeps=anchor_ready_at=anchor_unsupported=anchor_incomplete=sleep_interrupted=sleep_failed=anchor_empty=0;
}
static int cases;
/* why: the reason, or 0 for a start that goes on. living: children that are left, the guard among them. */
static void run(const char *why, int living) {
    long guard = 0;
    const char *got = prepare(0, &guard);
    if (why ? !got || strcmp(got, why) : !!got || guard != 101) {
        printf("%s instead of %s\n", got ? got : "went on", why ? why : "going on");
        assert(0);
    }
    assert(umasks % 2 == 0 && kills == waits && clones - (clone_fail != 0) - kills == living);
    cases++;
}
int main(void) {
    /* The guard goes only when the shell's deadline runs, and stays in every start that can't go on. */
    reset(); run(0, 2); assert(releases==2 && kills==1 && !unwinds && umasks==2);
    for (int n=1; n<=4; n++) {
        reset(); mount_fail=n; run("no early mounts", 0); assert(mounts==n-1 && unwinds==n-1);
    }
    reset(); mount_fail=3; unwind_fail=1; run("no early mounts", 0);
    reset(); mkdir_fail=1; run("no early mounts", 0); assert(unwinds==4);
    reset(); fifo_fail=1; run("no early mounts", 0); assert(unwinds==4);
    reset(); panel_missing=1; run(0, 2); assert(releases==2);
    reset(); clone_fail=1; run("no guard", 0);
    reset(); log_fail=1; run("no early files", 1);
    reset(); clone_fail=2; run("no menu", 1); assert(!releases);
    reset(); record_fail=1; run("no menu", 1); assert(!releases);
    reset(); pipe_fail=1; run("no menu", 1);
    reset(); pipe_fail=2; run("no menu", 1);
    reset(); exec_fail=2; run("no menu", 1); assert(releases==1);
    reset(); clone_fail=3; run("no deadline", 2); assert(releases==1);
    reset(); record_fail=2; run("no deadline", 2); assert(releases==1);
    reset(); pipe_fail=3; run("no deadline", 2);
    reset(); exec_fail=3; run("no deadline", 2); assert(releases==2);
    /* A kernel in one piece has brought all files. */
    reset(); second_missing=1; run(0, 2); assert(!umasks);
    reset(); second_missing=1; busybox_missing=1; run("no second part", 2);
    reset(); second_refused=1; run("no second part", 2);
    reset(); second[0]='1'; run("no second part", 2);
    reset(); trailer_at=50; run("no second part", 2);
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
    printf("%d starts of the small /init passed\n", cases);
    puts("9 native storage-anchor wait model cases passed");
    return 0;
}
'''
maker = r'''
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
int mkdirat(int, const char *, unsigned);
unsigned umask(unsigned);
/* A Mac has other numbers for these. */
enum { HOST_HERE = AT_FDCWD, HOST_WRITE = O_WRONLY, HOST_NEW = O_CREAT, HOST_OWN = O_EXCL, HOST_EXEC = O_CLOEXEC };
#undef STATX_SIZE
#undef O_RDONLY
#undef O_WRONLY
#undef O_CREAT
#undef O_EXCL
#undef O_TRUNC
#undef O_APPEND
#undef O_CLOEXEC
#undef AT_FDCWD
#undef S_IFIFO
#undef ENOENT
#undef EEXIST
#undef EINTR
#define BIRD_EARLY_INIT_HOST
#include "bird-early-init.c"
#define DONE(x) ({ long n_ = (x); n_ < 0 ? -errno : n_; })
long bird_test_call(long nr, long a, long b, long c, long d, long e) {
    (void)e;
    if (nr == SYS_openat || nr == SYS_mkdirat) a = HOST_HERE;
    if (nr == SYS_symlinkat) b = HOST_HERE;
    if (nr == SYS_openat)
        c = (c & O_WRONLY ? HOST_WRITE : 0) | (c & O_CREAT ? HOST_NEW : 0) | (c & O_EXCL ? HOST_OWN : 0) |
            (c & O_CLOEXEC ? HOST_EXEC : 0);
    switch (nr) {
    case SYS_openat: return DONE(openat(a, (char *)b, c, d));
    case SYS_close: return DONE(close(a));
    case SYS_read: return DONE(read(a, (void *)b, c > 30011 ? 30011 : c));
    case SYS_write: return DONE(write(a, (void *)b, c));
    case SYS_mkdirat: return DONE(mkdirat(a, (char *)b, c));
    case SYS_symlinkat: return DONE(symlinkat((char *)a, b, (char *)c));
    case SYS_umask: return umask(a);
    }
    return -38;
}
int main(int argc, char **argv) {
    int fd = argc == 3 ? open(argv[1], 0) : -1;
    if (fd < 0 || chdir(argv[2])) return 1;
    umask(0);
    printf("%d\n", make(fd));
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="bird-native-early-") as tmp:
    tmp = Path(tmp)
    (tmp / "shell").write_text(candidate)
    subprocess.run(["sh", "-n", tmp / "shell"], check=True)
    (tmp / "model.c").write_text(model)
    for flags in ([], ["-DBIRD_PANEL_CONTROLS_BACKLIGHT"]):
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", *flags,
                        "-I", ROCK / "stock-root", tmp / "model.c", "-o", tmp / "model"], check=True)
        subprocess.run([tmp / "model"], check=True)

    # The files it makes, from archives as second.py lets them through, and from broken ones.
    (tmp / "maker.c").write_text(maker)
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-Wno-unused-variable",
                    "-I", ROCK / "stock-root", tmp / "maker.c", "-o", tmp / "maker"], check=True)

    def entry(name, mode, data=b"", links=1):
        head = "070701" + "".join(f"{n:08x}" for n in (0, mode, 0, 0, links, 0, len(data), 0, 0, 0, 0, len(name) + 1, 0))
        part = head.encode() + name.encode() + b"\0"
        part += bytes(-len(part) % 4) + data
        return part + bytes(-len(part) % 4)

    end = entry("TRAILER!!!", 0)
    wanted = {"usr": (0o40755, b""), "usr/bin": (0o40711, b""), "usr/bin/large": (0o100755, bytes(range(256)) * 1031 + b"end"),
              "usr/bin/empty": (0o100600, b""), "usr/bin/sh": (0o120777, b"large"), "usr/" + "n" * 249: (0o100644, b"x"),
              "far": (0o120777, b"t" * 255)}
    whole = b"".join(entry(name, *what) for name, what in wanted.items())
    second = runpy.run_path(str(ROCK.parents[1] / "tools/kernel-split/second.py"))

    def files(archive, before=()):
        root = Path(tempfile.mkdtemp(dir=tmp))
        (tmp / "archive").write_bytes(archive)
        for name in before:
            (root / name).mkdir()
        done = subprocess.run([tmp / "maker", tmp / "archive", root], stdout=subprocess.PIPE, text=True, check=True).stdout.strip()
        return done == "1", root

    for before in ((), ("usr",)):
        good, root = files(whole + end + bytes(300), before)
        assert good
        for name, (mode, data) in wanted.items():
            path = root / name
            assert path.lstat().st_mode == mode or before and name == "usr", name
            assert (os.readlink(path).encode() if path.is_symlink() else path.read_bytes() if path.is_file() else b"") == data, name
        assert {p.relative_to(root).as_posix() for p in root.rglob("*")} == set(wanted)
    second["fit"](None, whole + end)
    broken = {"cut": whole[:-5000] + end, "without its end": whole, "cut in a file": whole[:200000], "another format": b"070702" + whole[6:] + end,
              "a file twice": whole + entry("usr/bin/large", 0o100755, b"other") + end, "a hard link": whole + entry("two", 0o100644, b"", 2) + end,
              "a device": whole + entry("null", 0o20666) + end, "no folder": whole + entry("etc/file", 0o100644) + end,
              "a long name": whole + entry("m" * 256, 0o100644) + end, "a long target": whole + entry("link", 0o120777, b"t" * 256) + end}
    for what, archive in broken.items():
        assert not files(archive)[0], what
        try:
            second["fit"](None, archive)
        except ValueError:
            continue
        assert what in ("cut", "without its end"), what
    first = entry("usr", 0o40755) + entry("init", 0o100755, b"i") + end
    second["fit"](first, whole + end)
    for more in (entry("init", 0o100755), entry("proc/x", 0o100644), entry("run", 0o120777, b"x"), entry("a/../b", 0o100644)):
        for archive in (whole + more + end,):
            try:
                second["fit"](first, archive)
            except ValueError:
                continue
            raise AssertionError(more[110:140])
    try:
        second["fit"](entry("usr", 0o40700) + end, whole + end)
    except ValueError:
        pass
    else:
        raise AssertionError("two modes")
    print(f"the small /init makes {len(wanted)} files and folders, refuses {len(broken)} broken archives")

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
                done = subprocess.run([busybox, "ash", script, "root-ready"], timeout=10).returncode
                assert done == (0 if ready else 1), (name, done)
                assert os.read(fd, 32) == b"ready\n", name
            finally:
                os.close(fd)
            # Init disarms, after prepare_sysroot.
            assert not (run / "boot-watchdog-disarmed").exists(), name
            if not ready:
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
