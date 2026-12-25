#!/usr/bin/env python3
"""Check the running/clean note on the card (docs/CRASH_LOG.md) in a guest.

Usage: check-session-note-qemu.py IMAGE [MODULE.ko...]

Starts the real bird-init as PID 1 and the real bird-crashlog over one exFAT
disk, start after start, and ends each one another way: restart, forced
restart, power-off, reset, power cut, a restart before the note is written
and a kernel fault. As on a card, an ext4 image inside exFAT is mounted at
/storage and the root itself is an image on that exFAT, so shutdown can only
remount the volume read-only. After every orderly ending the volume's dirty
flag must be off, a save written after TERM must be there, and the marks of
the way out must come in order. IMAGE needs PL011, virtio-blk and loop. Pass modules it lacks, such
as exfat.ko and lkdtm.ko, uncompressed. Without lkdtm the fault is only a
taint flag. Exits 77 when a tool is missing.

One emulator part is mounted the whole time, from where bird-part.h opens parts
(PART_DATA, the mount that owns the partition; /storage/bird-data is an alias
on it). Power off leaves it mounted, so it must not hold the card. With
PART_VIA=/storage/bird-data this fails, as it did before 2026-12-25.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CC = os.environ.get("CC", "aarch64-linux-gnu-gcc")
TOOLS = ("qemu-system-aarch64", CC, "cpio", "mkfs.exfat", "fsck.exfat", "mkfs.ext4", "mksquashfs")
PART_VIA = os.environ.get("PART_VIA") or re.search(
    r'#define PART_DATA "([^"]+)"', (HERE / "bird-part.h").read_text()).group(1)

TABLE = r'''
#define ARGV(...) ((const char *const[]){ __VA_ARGS__, NULL })
static const char *const common_env[] = { "PATH=/", NULL };
static const struct { const char *what, *where, *type, *opts; unsigned long flags; } mounts[] = { { 0 } };
static const struct { const char *path; mode_t mode; unsigned uid, gid; } directories[] = {
    { "/run", 0755 }, { "/run/bird", 0755 }, { "/run/bird/log", 0750 } };
static const struct { const char *path; unsigned major, minor; mode_t mode; } nodes[] = { { "/dev/uhid", 10, 239, 0600 } };
static const struct { const char *path, *target; } links[] = { { "/run/var-run", "run" } };
static const struct { const char *file, *value; } sysctls[] = { { 0 } };
static const struct { const char *where, *options; } overlays[] = { { 0 } };
static const struct service services[] = {
    { .name = "bird-crashlog", .kind = ONESHOT, .nice = 19,
      .if_exists = "/run/collect", .argv = ARGV("/bird-crashlog") },
    { .name = "driver", .kind = SIMPLE, .after = "bird-crashlog", .argv = ARGV("/driver") },
};
'''

GUEST = r'''
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/loop.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

static FILE *con;
static void show(const char *path, const char *tag)
{
    char line[512];
    FILE *f = fopen(path, "r");
    while (f && fgets(line, sizeof line, f))
        fprintf(con, "%s %s", tag, line);
    if (f) fclose(f);
}
/* Raw fixture bytes, from the mounted card before the collector sees
 * them and again after it runs. No production writer is changed. */
static void show_note(FILE *out, const char *tag)
{
    unsigned char data[129];
    const char *path = "/storage/bird-data/Bird/log/session.txt";
    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        fprintf(out, "%s %s\n", tag, errno == ENOENT ? "absent" : "error");
        fflush(out);
        return;
    }
    size_t len = 0;
    while (len < sizeof data) {
        ssize_t n = read(fd, data + len, sizeof data - len);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { fprintf(out, "%s error\n", tag); close(fd); fflush(out); return; }
        if (n == 0) break;
        len += (size_t)n;
    }
    close(fd);
    fprintf(out, "%s %zu", tag, len);
    for (size_t i = 0; i < len; i++) fprintf(out, " %02x", data[i]);
    fprintf(out, "\n");
    fflush(out);
}
static void must(int bad, const char *what)
{
    if (bad) { perror(what); for (;;) pause(); }
}
static void put(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY);
    if (fd < 0 || write(fd, text, strlen(text)) < 0) perror(path);
    if (fd >= 0) close(fd);
}
static void copy(const char *from, const char *to)
{
    static char buf[1 << 20];
    int in = open(from, O_RDONLY), out = open(to, O_CREAT | O_WRONLY, 0644);
    for (ssize_t n; (n = read(in, buf, sizeof buf)) > 0;) must(write(out, buf, n) != n, "copy");
    close(in); close(out);
}
static void attach(const char *dev, const char *file, const char *where, int mode, unsigned long flags)
{
    int loop = open(dev, mode), image = open(file, mode);
    must(ioctl(loop, LOOP_SET_FD, image), "loop");
    must(mount(dev, where, "ext4", flags, NULL), where);
    close(loop); close(image);
}
static void init(void)
{
    int collect = 0;
    mkdir("/proc", 0755); mkdir("/sys", 0755); mkdir("/dev", 0755); mkdir("/data", 0755);
    mkdir("/storage", 0755); mkdir("/newroot", 0755);
    mount("proc", "/proc", "proc", 0, NULL);
    mount("sys", "/sys", "sysfs", 0, NULL);
    mount("dev", "/dev", "devtmpfs", 0, NULL);
    int fd = open("/dev/console", O_RDWR);
    dup2(fd, 0); dup2(fd, 1); dup2(fd, 2);
    mount("debug", "/sys/kernel/debug", "debugfs", 0, NULL);
    for (char name[] = "/m0"; name[2] <= '9'; name[2]++) {
        int m = open(name, O_RDONLY);
        if (m >= 0) must(syscall(SYS_finit_module, m, "", 0), name);
    }
    must(mount("/dev/vda", "/data", "exfat", MS_NOATIME, NULL), "exfat");
    if (access("/data/Bird", F_OK)) {  /* the first start fills the disk */
        copy("/ext4", "/data/STORAGE");
        copy("/system", "/data/SYSTEM");
        mkdir("/data/Bird", 0755);
        copy("/part", "/data/Bird/part.sq");
    }
    attach("/dev/loop0", "/data/STORAGE", "/storage", O_RDWR, 0);
    attach("/dev/loop1", "/data/SYSTEM", "/newroot", O_RDONLY, MS_RDONLY);
    mkdir("/storage/bird-data", 0755);
    must(mount("/data", "/storage/bird-data", NULL, MS_BIND, NULL), "bind");
    show_note(stdout, "BEFORE_NOTE");
    char cmd[1024] = "";
    fd = open("/proc/cmdline", O_RDONLY);
    if (read(fd, cmd, sizeof cmd - 1) > 0 && !strstr(cmd, "end=early"))
        collect = 1;
    close(fd);
    /* As switch_root does. The root image now keeps the exFAT volume busy. */
    static const char *const moved[] = { "/proc", "/sys", "/dev", "/data", "/storage" };
    for (size_t i = 0; i < sizeof moved / sizeof *moved; i++) {
        char to[32];
        snprintf(to, sizeof to, "/newroot%s", moved[i]);
        must(mount(moved[i], to, NULL, MS_MOVE, NULL), to);
    }
    must(chdir("/newroot") || mount(".", "/", NULL, MS_MOVE, NULL) || chroot(".") || chdir("/"), "root");
    must(mount("run", "/run", "tmpfs", 0, NULL), "run");
    if (collect) close(open("/run/collect", O_CREAT | O_WRONLY, 0644));
    /* As on a card: /run/bird-data owns the partition, /storage/bird-data is an alias. */
    must(mkdir("/run/bird-data", 0755) || mount("/data", "/run/bird-data", NULL, MS_MOVE, NULL), "bird-data");
    must(mkdir("/run/bird", 0755) || mkdir("/run/bird/packs", 0755) || mkdir("/run/bird/packs/x", 0755), "packs");
    int part = open(PART_VIA "/Bird/part.sq", O_RDONLY), loop = open("/dev/loop2", O_RDONLY);
    must(part < 0 || loop < 0 || ioctl(loop, LOOP_SET_FD, part), "part loop");
    must(mount("/dev/loop2", "/run/bird/packs/x", "squashfs", MS_RDONLY, NULL), "part");
    close(part); close(loop);
    if (strstr(cmd, "end=beside") || strstr(cmd, "end=stuckpanel")) {
        mkdir("/run/bird", 0755);
        close(open("/run/bird/panel-beside", O_CREAT | O_WRONLY, 0644));
        if (strstr(cmd, "end=stuckpanel"))
            close(open("/run/bird/panel-stuck", O_CREAT | O_WRONLY, 0644));
    }
    execl("/bird-init", "bird-init", (char *)NULL);
}
static void ctl(const char *a, const char *b)
{
    if (!fork()) { execl("/systemctl", "systemctl", a, b, (char *)NULL); _exit(127); }
    wait(NULL);
}
/* Programs a power-off finds running, half of them orphans: ones that end at
 * once, one that writes its save 400 ms or 12 s after TERM and one that ignores TERM. */
#define SAVE "/storage/bird-data/Bird/late-save"
static int save_ms = 400;
static void late(int sig)
{
    (void)sig;
    for (int ms = 0; ms < save_ms; ms += 100) usleep(100000);
    int fd = open(SAVE, O_CREAT | O_TRUNC | O_WRONLY, 0644);
    if (fd < 0 || write(fd, "whole\n", 6) != 6) perror(SAVE);
    _exit(0);
}
/* Stands for the supervisor's writer of fb0/blank, which the panel's driver
 * holds for 120 ms: to PID 1, a program that cannot end before that. */
static void held(void)
{
    if (fork()) return;
    signal(SIGTERM, SIG_IGN);
    usleep(120000);
    _exit(0);
}
static void busy(int stubborn)
{
    unlink(SAVE);
    for (int i = 0; i < 24; i++) {
        if (fork()) continue;
        if (i % 2 && fork()) _exit(0);
        if (i == 3) signal(SIGTERM, late);
        if (i == 5 && stubborn) signal(SIGTERM, SIG_IGN);
        for (;;) pause();
    }
    usleep(200000);
}
int main(int argc, char **argv)
{
    if (getpid() == 1) init();
    con = fopen("/dev/console", "w");
    setvbuf(con, NULL, _IOLBF, 0);
    show("/storage/bird-data/Bird/log/last-restart.txt", "LAST");
    show("/storage/bird-data/Bird/log/session.txt", "NOTE");
    show_note(con, "AFTER_NOTE");
    char cmd[1024] = "";
    int fd = open("/proc/cmdline", O_RDONLY);
    if (read(fd, cmd, sizeof cmd - 1) <= 0) return 1;
    char *end = strstr(cmd, "end=") + 4;
    end[strcspn(end, " \n")] = 0;
    if (!strcmp(end, "oops")) {
        if (access("/sys/kernel/debug/provoke-crash/DIRECT", F_OK))
            put("/proc/sys/kernel/tainted", "128");
        else if (!fork()) { put("/sys/kernel/debug/provoke-crash/DIRECT", "WRITE_RO"); _exit(0); }
        else wait(NULL);
        put("/dev/kmsg", "<3>guest fault marker\n");
    }
    fprintf(con, "GUEST-READY\n");
    show(SAVE, "SAVE");
    if (!strcmp(end, "slow")) save_ms = 12000;
    if (!strcmp(end, "busy") || !strcmp(end, "slow") || !strcmp(end, "stubborn")) busy(!strcmp(end, "stubborn"));
    if (!strcmp(end, "held")) held();
    if (!strcmp(end, "force")) ctl("--force", "reboot");
    else if (!strcmp(end, "busy") || !strcmp(end, "slow") || !strcmp(end, "stubborn") || !strcmp(end, "held") || !strcmp(end, "beside") || !strcmp(end, "stuckpanel")) ctl("--force", "poweroff");
    else if (!strcmp(end, "poweroff")) ctl("--no-block", "poweroff");
    else if (!strcmp(end, "sysrq")) { put("/proc/sys/kernel/sysrq", "1"); put("/proc/sysrq-trigger", "b"); }
    else if (strcmp(end, "cut")) ctl("--no-block", "reboot");
    for (;;) pause();
}
'''


def run(*args, **kw):
    return subprocess.run([str(a) for a in args], check=True, **kw)


def build(tmp, modules):
    root = tmp / "root"
    root.mkdir()
    (tmp / "table.h").write_text(TABLE)
    flags = ["-static", "-Os", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-missing-field-initializers"]
    # The guest has no panel: the sleep its driver does stands in for it.
    run(CC, *flags, f'-DBIRD_INIT_TABLE="{tmp / "table.h"}"', '-DPANEL_SLEEP()=usleep(access("/run/bird/panel-stuck", F_OK) ? 120000 : 30000000)',
        "-o", root / "bird-init", HERE / "bird-init.c")
    run(CC, *flags, "-o", root / "bird-crashlog", HERE / "bird-crashlog.c")
    run(CC, "-static", "-Os", "-w", f'-DPART_VIA="{PART_VIA}"', "-o", root / "init", "-x", "c", "-",
        input=GUEST.encode())
    (root / "driver").symlink_to("init")
    (root / "systemctl").symlink_to("bird-init")
    system = tmp / "system"
    system.mkdir()
    for name in ("bird-init", "bird-crashlog", "init", "driver", "systemctl"):
        shutil.move(root / name, system / name)
    shutil.copy(system / "init", root / "init")
    for name in ("proc", "sys", "dev", "data", "storage", "run"):
        (system / name).mkdir()
    with open(root / "system", "wb") as f:
        f.truncate(16 << 20)
    run("mkfs.ext4", "-q", "-O", "^has_journal", "-d", system, root / "system")
    (tmp / "packed").mkdir()
    (tmp / "packed/file").write_text("part\n")
    run("mksquashfs", tmp / "packed", root / "part", "-quiet", "-no-progress", "-noappend")
    ext4 = tmp / "root/ext4"
    with open(ext4, "wb") as f:
        f.truncate(8 << 20)
    run("mkfs.ext4", "-q", ext4)
    for i, module in enumerate(modules):
        shutil.copy(module, root / f"m{i}")
    names = run("find", ".", cwd=root, capture_output=True).stdout
    with open(tmp / "initrd", "wb") as out:
        run("cpio", "--quiet", "-o", "-H", "newc", "-R", "0:0", cwd=root, input=names, stdout=out)


def build_disk(tmp):
    """An empty exFAT disk. The first start adds Bird/ and the ext4 image."""
    disk = tmp / "disk"
    with open(disk, "wb") as f:
        f.truncate(64 << 20)
    run("mkfs.exfat", "-q", disk, stdout=subprocess.DEVNULL)
    return disk


def dirty(disk):
    """The exFAT boot sector's VolumeDirty flag."""
    with open(disk, "rb") as f:
        f.seek(106)
        return bool(f.read(1)[0] & 2)


def mark_checked(disk):
    """Linux keeps a flag it finds at mount. Clear it, as a repair would."""
    with open(disk, "r+b") as f:
        f.seek(106)
        f.write(b"\0")


def start(tmp, image, disk, end):
    log = tmp / "serial"
    with open(log, "wb") as out:
        guest = subprocess.Popen(
            ["qemu-system-aarch64", "-machine", "virt", "-cpu", "cortex-a53", "-smp", "2", "-m", "1024",
             "-display", "none", "-serial", "stdio", "-monitor", "none", "-nic", "none", "-no-reboot",
             "-drive", f"file={disk},format=raw,if=none,id=d", "-device", "virtio-blk-pci,drive=d",
             "-kernel", image, "-initrd", str(tmp / "initrd"), "-append",
             f"console=ttyAMA0 printk.time=1 rdinit=/init bird_release=v0.0.0-guest end={end}"],
            stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
    try:
        deadline = time.monotonic() + 180
        while guest.poll() is None:
            assert time.monotonic() < deadline, f"{end}: no end\n{log.read_text(errors='replace')[-3000:]}"
            if end == "cut" and "GUEST-READY" in log.read_text(errors="replace"):
                break
            time.sleep(0.1)
    finally:
        guest.kill()
        guest.wait()
    text = log.read_text(errors="replace").replace("\r", "")
    assert "GUEST-READY" in text, text[-3000:]
    return text


def fields(text):
    last = dict(line[5:].split(" ", 1) for line in text.splitlines()
                if line.startswith("LAST ") and " " in line[5:])
    note = next((line[5:].split() for line in text.splitlines() if line.startswith("NOTE ")), [])
    return last, note


def note_bytes(text, tag):
    rows = [line[len(tag)+1:] for line in text.splitlines()
            if line.startswith(tag+" ")]
    assert len(rows) == 1, (tag, rows)
    if rows[0] == "absent":
        return None
    fields = rows[0].split()
    data = bytes.fromhex("".join(fields[1:]))
    assert len(data) == int(fields[0]), (tag, rows)
    return data


STEPS = ["all ended", "saves on the card", "card put away, on to the kernel"]


def steps(text):
    """The marks of the way out (docs/POWER_OFF.md), in seconds from the first."""
    found = re.findall(r"^\[ *(\d+\.\d+)\] bird-init: off: (.*)$", text, re.M)
    return {name: float(t) - float(found[0][0]) for t, name in found}


def record(boot, clean=False):
    # Fixed known guest release, independent of the implementation's padding.
    state = "clean  " if clean else "running"
    line = f"{state} {boot} v0.0.0-guest".encode("ascii")
    return line.ljust(127, b" ") + b"\n"


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for tool in TOOLS:
        if not shutil.which(tool):
            print(f"SKIP: {tool} missing")
            sys.exit(77)
    image, *modules = (str(Path(a).resolve()) for a in sys.argv[1:])
    with tempfile.TemporaryDirectory(prefix="bird-session-note.") as name:
        tmp = Path(name)
        build(tmp, modules)
        disk = build_disk(tmp)
        previous = before = None
        expected_on_card = None
        # How each start ends, and the kind it must report for the one before.
        for end, kind in (("reboot", "no-record"), ("force", "clean-restart"), ("poweroff", "clean-restart"),
                          ("busy", "clean-restart"), ("slow", "clean-restart"), ("stubborn", "clean-restart"),
                          ("cut", "clean-restart"), ("sysrq", "ended-without-shutdown"),
                          ("early", None), ("oops", "ended-without-shutdown"), ("poweroff", "kernel-oops"),
                          ("held", "clean-restart"), ("beside", "clean-restart"), ("stuckpanel", "clean-restart")):
            text = start(tmp, image, disk, end)
            last, note = fields(text)
            assert note_bytes(text, "BEFORE_NOTE") == expected_on_card, (end, "before note")
            after = note_bytes(text, "AFTER_NOTE")
            orderly = end not in ("cut", "sysrq")
            if kind:
                assert last["kind"] == kind, (end, kind, last)
                assert note[0] == "running" and note[1] == last["boot"].strip(), (note, last)
                assert previous is None or previous in last["before"], (previous, last)
                previous = note[1]
                assert after == record(previous), (end, "after note", after)
            else:  # restarted before the collector ran: the old note must stay
                assert note[:2] == ["running", previous], (note, previous)
                assert after == expected_on_card, (end, "early changed bytes")
            # Early shutdown must not mark another boot clean. All other
            # orderly endings mark the collector's exact record clean.
            expected_on_card = record(previous, clean=orderly) if kind else after
            check = subprocess.run(["fsck.exfat", "-n", str(disk)], capture_output=True, text=True)
            if orderly:
                assert check.returncode == 0 and "clean" in check.stdout, (end, check.stdout, check.stderr)
                assert not dirty(disk), (end, "left the exFAT volume marked dirty", text[-3000:])
            else:
                print(f"note - {end} left the volume marked {'dirty' if dirty(disk) else 'clean'}")
                mark_checked(disk)
            if before in ("busy", "slow", "stubborn"):
                assert "SAVE whole" in text, (before, "the save written after TERM is not on the card")
            before = end
            if orderly:
                off = steps(text)
                marks = ["end everything"] + ["not all ended, kill"] * (end == "stubborn") + STEPS
                if end in ("beside", "stuckpanel"):
                    slept = "panel asleep" if end == "beside" else "panel not asleep"
                    marks = marks[:2] + ["panel told to sleep"] + marks[2:] + [slept]
                assert list(off) == marks, (end, off)
                # A program the panel holds keeps the card waiting. PID 1's own
                # sleep of the panel does not: the card is put away beside it.
                assert end != "held" or 0.05 <= off["all ended"] < 1, off
                if end == "stuckpanel":
                    assert 1 <= off["panel not asleep"] - off["panel told to sleep"] < 2, off
                if end == "beside":
                    told = off["panel told to sleep"]
                    assert off["saves on the card"] - told < 0.12 <= off["panel asleep"] - told < 1, off
                assert end != "busy" or 0.4 <= off["all ended"] < 1, off
                assert end != "slow" or 12 <= off["all ended"] < 13, off
                assert end != "stubborn" or 21 <= off["all ended"] < 22, off
                print("     ms after the end began:", ", ".join(f"{k} {v * 1000:.0f}" for k, v in off.items() if v))
            print(f"ok - start reported {kind or 'nothing, too early'}, then ended by {end}", flush=True)
        data = disk.read_bytes()
        assert b"read-only remount of /" not in data, "shutdown could not remount the volume"
        assert b"guest fault marker" in data, "kernel messages not on the card"
        if any("lkdtm" in m for m in modules):
            assert b"Internal error: Oops" in data, "oops text not on the card"
        print("ok - kernel messages after a fault are on the card")


if __name__ == "__main__":
    main()
