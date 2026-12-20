#!/usr/bin/env python3
"""Drive the crash log through every kind of ending in an AArch64 guest.

    check-crashlog-qemu.py IMAGE MODULES

IMAGE is a kernel built by kernel.sh plus SERIAL_AMBA_PL011 and its console,
the only addition QEMU's virt board needs. MODULES is that build's
lib/modules/<version> tree. The guest uses virt's DTB with crashlog.dtso
applied, so the reserved window and ramoops properties are the ones the
device gets, at the same address. One QEMU process keeps its RAM across
resets, like a warm reset on the H700. Stopping it is a power loss.

Proves the kernel side, the collector and the classification. It cannot
prove that the H700's SPL and DRAM controller keep that window intact
through a reset. That needs the device (docs/CRASH_LOG.md).
Needs qemu-system-aarch64, aarch64-linux-gnu-gcc, dtc, fdtoverlay and cpio.
"""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
CC = os.environ.get("CC", "aarch64-linux-gnu-gcc")
INIT = r'''
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

static void put(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY);
    if (fd >= 0) { write(fd, text, strlen(text)); close(fd); }
}

int main(void)
{
    mount("proc", "/proc", "proc", 0, NULL);
    mount("sysfs", "/sys", "sysfs", 0, NULL);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
    FILE *order = fopen("/m/order", "r");
    char name[256], path[300];
    while (order && fscanf(order, "%255s", name) == 1) {
        snprintf(path, sizeof path, "/m/%s", name);
        int fd = open(path, O_RDONLY);
        if (fd < 0 || syscall(SYS_finit_module, fd, "", 0))
            printf("BIRD-MODULE-FAILED %s\n", name);
        close(fd);
    }
    mkdir("/storage", 0755);
    mkdir("/storage/bird-data", 0755);
    mkdir("/storage/bird-data/Bird", 0755);
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) { execl("/bird-crashlog", "bird-crashlog", (char *)NULL); _exit(127); }
    int status = 0;
    waitpid(pid, &status, 0);
    /* Show the saved panic line, read back from the card copy. */
    DIR *crash = opendir("/storage/bird-data/Bird/log/crash");
    struct dirent *e;
    static char text[65536];
    while (crash && (e = readdir(crash))) {
        snprintf(path, sizeof path, "/storage/bird-data/Bird/log/crash/%s/dmesg-ramoops-0", e->d_name);
        int fd = open(path, O_RDONLY);
        if (fd < 0)
            continue;
        ssize_t n = read(fd, text, sizeof text - 1);
        close(fd);
        text[n > 0 ? n : 0] = 0;
        char *line = strstr(text, "Kernel panic - not syncing");
        if (line)
            printf("BIRD-SAVED %.*s\n", (int)strcspn(line, "\n"), line);
    }
    printf("BIRD-COLLECTOR %d\nBIRD-READY\n", WEXITSTATUS(status));
    fflush(stdout);
    char command[64] = "";
    if (!fgets(command, sizeof command, stdin))
        for (;;) pause();
    if (!strncmp(command, "reboot", 6)) {
        sync();
        reboot(RB_AUTOBOOT);
    } else if (!strncmp(command, "panic", 5)) {
        put("/proc/sysrq-trigger", "c");
    } else if (!strncmp(command, "sysrq-b", 7)) {
        put("/proc/sysrq-trigger", "b");
    } else if (!strncmp(command, "hang", 4)) {
        put("/dev/kmsg", "<3>bird-standby: enter\n");
        printf("BIRD-HANG\n");
        fflush(stdout);
    }
    for (;;) pause();
}
'''


def build_initramfs(tmp, modules):
    root = tmp / "root"
    for name in ("proc", "sys", "dev", "m"):
        (root / name).mkdir(parents=True)
    subprocess.run([CC, "-static", "-Os", "-w", "-o", root / "init", "-x", "c", "-"],
                   input=INIT.encode(), check=True)
    subprocess.run([CC, "-static", "-Os", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    "-o", root / "bird-crashlog", HERE / "bird-crashlog.c"], check=True)
    wanted = ["reed_solomon.ko", "ramoops.ko"]
    found = {p.name: p for p in Path(modules).rglob("*.ko")}
    order = [name for name in wanted if name in found]
    if "ramoops.ko" not in order:
        sys.exit(f"ramoops.ko not in {modules}")
    for name in order:
        shutil.copy(found[name], root / "m" / name)
    (root / "m/order").write_text("\n".join(order) + "\n")
    files = subprocess.run(["find", "."], cwd=root, capture_output=True, check=True).stdout
    archive = tmp / "initramfs.cpio"
    with open(archive, "wb") as out:
        subprocess.run(["cpio", "--quiet", "-o", "-H", "newc", "-R", "0:0"], cwd=root,
                       input=files, stdout=out, check=True)
    return archive


def build_dtb(tmp):
    base = tmp / "virt.dtb"
    machine = ["qemu-system-aarch64", "-machine", f"virt,dumpdtb={base}",
               "-cpu", "cortex-a53", "-smp", "2", "-m", "1024", "-display", "none"]
    subprocess.run(machine, check=True, capture_output=True)
    source = subprocess.run(["dtc", "-q", "-I", "dtb", "-O", "dts", base],
                            capture_output=True, text=True, check=True).stdout
    # virt has no /reserved-memory. Give it the H616 parent node, empty.
    source += ("/ {\n\treserved-memory {\n\t\t#address-cells = <2>;\n"
               "\t\t#size-cells = <2>;\n\t\tranges;\n\t};\n};\n")
    (tmp / "virt.dts").write_text(source)
    subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb", "-o", tmp / "parent.dtb",
                    tmp / "virt.dts"], check=True)
    subprocess.run(["dtc", "-q", "-@", "-I", "dts", "-O", "dtb", "-o", tmp / "crashlog.dtbo",
                    HERE / "crashlog.dtso"], check=True)
    subprocess.run(["fdtoverlay", "-i", tmp / "parent.dtb", "-o", tmp / "guest.dtb",
                    tmp / "crashlog.dtbo"], check=True)
    return tmp / "guest.dtb"


class Guest:
    def __init__(self, tmp, image, initramfs, dtb):
        self.monitor = tmp / "monitor.sock"
        self.log = open(tmp / "serial.log", "ab")
        self.process = subprocess.Popen(
            ["qemu-system-aarch64", "-machine", "virt", "-cpu", "cortex-a53", "-smp", "2",
             "-m", "1024", "-display", "none", "-serial", "stdio",
             "-monitor", f"unix:{self.monitor},server,nowait",
             "-kernel", image, "-initrd", initramfs, "-dtb", dtb,
             "-append", "console=ttyAMA0 panic=1 rdinit=/init"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        os.set_blocking(self.process.stdout.fileno(), False)

    def until(self, marker, timeout=120):
        text = b""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            chunk = self.process.stdout.read(65536) or b""
            if chunk:
                self.log.write(chunk)
                text += chunk
                if marker.encode() in text:
                    return text.decode(errors="replace")
            elif self.process.poll() is not None:
                break
            else:
                time.sleep(0.02)
        sys.exit(f"no {marker!r} within {timeout} s; see serial.log")

    def send(self, line):
        self.process.stdin.write(line.encode() + b"\n")

    def reset(self):
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(str(self.monitor))
            s.sendall(b"system_reset\n")
            time.sleep(0.5)

    def stop(self):
        self.process.kill()
        self.process.wait()


def boot_record(text):
    record = text[text.rfind("BIRD-READY") - 4096:]
    start = record.rfind("kind ")
    summary = record[start:record.rfind("BIRD-COLLECTOR")]
    fields = dict(line.split(" ", 1) for line in summary.splitlines() if " " in line)
    return fields


def check(text, kind, records=()):
    fields = boot_record(text)
    assert "BIRD-MODULE-FAILED" not in text, text[-2000:]
    assert "ramoops: using 0x20000@0x58000000, ecc: 16" in text, "reservation not used"
    assert fields.get("kind") == kind, (kind, fields)
    assert fields.get("backend") == "ramoops", fields
    for name in records:
        assert name in fields.get("records", ""), (name, fields)
    assert "BIRD-COLLECTOR 0" in text[text.rfind("kind "):], text[-1500:]
    print(f"ok - {kind}: {fields.get('records', '').strip() or 'no records'}")


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    image, modules = (str(Path(arg).resolve()) for arg in sys.argv[1:])
    for tool in ("qemu-system-aarch64", CC, "dtc", "fdtoverlay", "cpio"):
        if not shutil.which(tool):
            print(f"SKIP: {tool} missing")
            sys.exit(77)
    with tempfile.TemporaryDirectory(prefix="bird-crashlog-qemu.") as name:
        tmp = Path(name)
        initramfs = build_initramfs(tmp, modules)
        dtb = build_dtb(tmp)
        guest = Guest(tmp, image, initramfs, dtb)
        try:
            check(guest.until("BIRD-READY"), "no-record")
            guest.send("reboot")
            check(guest.until("BIRD-READY"), "clean-restart", ["console-ramoops-0"])
            guest.send("panic")
            text = guest.until("BIRD-READY")
            check(text, "kernel-panic", ["dmesg-ramoops-0"])
            assert "BIRD-SAVED Kernel panic - not syncing: sysrq triggered crash" in text, text[-3000:]
            guest.send("sysrq-b")
            check(guest.until("BIRD-READY"), "sysrq-reset", ["console-ramoops-0"])
            guest.send("hang")
            guest.until("BIRD-HANG")
            guest.reset()
            check(guest.until("BIRD-READY"), "reset-without-notice", ["console-ramoops-0"])
        finally:
            guest.stop()
        # Power loss: a new process starts with fresh RAM.
        guest = Guest(tmp, image, initramfs, dtb)
        try:
            check(guest.until("BIRD-READY"), "no-record")
        finally:
            guest.stop()
        log = tmp / "serial.log"
        if os.environ.get("KEEP_SERIAL"):
            shutil.copy(log, os.environ["KEEP_SERIAL"])


if __name__ == "__main__":
    main()
