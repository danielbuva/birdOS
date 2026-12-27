#!/usr/bin/env python3
"""Hang a core on purpose on the emulated board and see what the hang guard does (docs/HANG_GUARD.md).

    check-hang-guard.py QEMU IMAGE DTB [NAME...]

QEMU is the emulated RG34XX-SP (README.md, h700-qemu.patch). IMAGE is a kernel built with hang_guard=1 and
hang_guard_test=1 (kernel.sh), which can hang a core when asked, DTB the board's tree. Each case is a start of
its own. NAME picks cases. The emulated chip's watchdog restarts the board as the real one does.
Needs aarch64-linux-gnu-gcc and cpio. About seven minutes, three starts at a time.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

INIT = r'''
#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static double now(void) { struct timespec t; clock_gettime(CLOCK_BOOTTIME, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static int put(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY), n = fd < 0 ? -1 : (int)write(fd, text, strlen(text));
    if (fd >= 0) close(fd);
    return n;
}
#define G "/sys/kernel/bird_hang/"
static void *spin(void *unused) { double end = now() + 40; while (now() < end) {} return NULL; }

int main(void)
{
    static char line[4096], *word;
    mount("d", "/dev", "devtmpfs", 0, 0); mount("p", "/proc", "proc", 0, 0); mount("s", "/sys", "sysfs", 0, 0);
    int c = open("/dev/console", O_RDWR); dup2(c, 0); dup2(c, 1); dup2(c, 2); setbuf(stdout, NULL);
    put("/proc/sys/kernel/panic", "5");
    int fd = open("/proc/cmdline", O_RDONLY); line[read(fd, line, sizeof(line) - 1)] = 0; close(fd);
    for (int i = 0; i < 100 && access(G "game", F_OK); i++) usleep(100000);
    printf("\nGUARD %s at %.1f\n", access(G "game", F_OK) ? "absent" : "there", now());
    word = strstr(line, "do=") + 3;
    word[strcspn(word, " \n")] = 0;
    for (char *w = strtok(word, ","); w; w = strtok(NULL, ",")) {
        char how[16]; unsigned a, b;
        printf("STEP %s %.1f\n", w, now());
        if (sscanf(w, "wait%u", &a) == 1) sleep(a);
        else if (sscanf(w, "game%u", &a) == 1) put(G "game", a ? "1" : "0");
        else if (sscanf(w, "asleep%u", &a) == 1) put(G "asleep", a ? "1" : "0");
        else if (sscanf(w, "shows-%u-%u", &a, &b) == 2) {
            char text[64]; snprintf(text, sizeof(text), "shows %x %u", a, b);
            if (put(G "test", text) < 0) printf("REFUSED\n");
        } else if (sscanf(w, "hold-%15[a-z]-%x-%u", how, &a, &b) == 3) {
            char text[64]; snprintf(text, sizeof(text), "%s %x %u", how, a, b);
            if (put(G "test", text) < 0) printf("REFUSED\n");
        } else if (sscanf(w, "core%u", &a) == 1) {
            cpu_set_t s; CPU_ZERO(&s); CPU_SET(a, &s); sched_setaffinity(0, sizeof(s), &s);
        } else if (!strcmp(w, "dirty")) {           /* what a save looks like before its fsync */
            put("/proc/sys/vm/dirty_writeback_centisecs", "0");
            fd = open("/dev/mmcblk0", O_RDWR); static char page[4096] = { 7 };
            printf("dirty %zd\n", write(fd, page, sizeof(page)));
        } else if (sscanf(w, "sync-after%u", &a) == 1) {
            if (!fork()) { cpu_set_t s; CPU_ZERO(&s); CPU_SET(0, &s); sched_setaffinity(0, sizeof(s), &s);
                sleep(a); fsync(fd); printf("SAVED %.1f\n", now()); _exit(0); }
        } else if (!strcmp(w, "busy")) {            /* a game that takes all it can, before everybody else */
            pthread_t t[4]; pthread_attr_t at; struct sched_param p = { 98 };
            put("/proc/sys/kernel/sched_rt_runtime_us", "-1");
            for (int i = 0; i < 4; i++) { cpu_set_t s; CPU_ZERO(&s); CPU_SET(i, &s); pthread_attr_init(&at);
                pthread_attr_setinheritsched(&at, PTHREAD_EXPLICIT_SCHED); pthread_attr_setschedpolicy(&at, SCHED_FIFO);
                pthread_attr_setschedparam(&at, &p); pthread_attr_setaffinity_np(&at, sizeof(s), &s);
                if (pthread_create(&t[i], &at, spin, NULL)) printf("REFUSED\n"); }
            for (int i = 0; i < 4; i++) pthread_join(t[i], NULL);
        } else if (sscanf(w, "freeze%u", &a) == 1) {
            char text[32]; snprintf(text, sizeof(text), "+%u", a);
            put("/sys/class/rtc/rtc0/wakealarm", "0");
            if (put("/sys/class/rtc/rtc0/wakealarm", text) < 0) printf("REFUSED alarm\n");
            if (put("/sys/power/state", "freeze") < 0) printf("REFUSED freeze\n");
        } else if (!strcmp(w, "reboot")) reboot(RB_AUTOBOOT);
        else printf("REFUSED\n");
    }
    printf("END %.1f\n", now());
    for (;;) pause();
}
'''
SAID = r"core {} {}, running"
# name: what to do, seconds of guest time at most, what the console has to say, what it must not, does it restart
CASES = {
    "off":         ("hold-irqs-2-40,wait45", ["END"], ["bird-hang: core"], False),
    "irqs":        ("game1,wait3,hold-irqs-2-90,wait60", [SAID.format(1, "takes no interrupts"), "core 1 hung in a game"], ["END"], True),
    "first-core":  ("game1,wait3,hold-irqs-1-90,wait60", [SAID.format(0, "takes no interrupts")], ["END"], True),
    "kernel":      ("game1,wait3,hold-kernel-4-90,wait60", [SAID.format(2, "stays in the kernel")], ["END"], True),
    "two-cores":   ("game1,wait3,hold-irqs-6-90,wait60", ["takes no interrupts"], ["END"], True),
    "all-cores":   ("game1,wait3,hold-irqs-f-90,wait60", [], ["END", "bird-hang: core"], True),
    "slow":        ("game1,wait3,hold-irqs-2-9,wait12,hold-kernel-4-15,wait20,hold-kernel-f-8,wait12", ["END"], ["bird-hang: core"], False),
    "busy":        ("game1,wait3,busy,wait3", ["END"], ["bird-hang: core", "REFUSED"], False),
    "saving":      ("game1,wait3,core3,dirty,core0,sync-after32,hold-irqs-8-90,wait60", ["card writes", "SAVED", "core 3 hung"], ["END"], True),
    "stuck-save":  ("game1,wait3,dirty,hold-irqs-8-90,wait60", ["card writes", "core 3 hung"], ["END", "SAVED"], True),
    "came-back":   ("game1,wait3,dirty,hold-irqs-8-26,wait50", ["card writes", "core 3 came back", "END"], ["hung in a game"], False),
    "asleep":      ("game1,wait3,asleep1,wait1,hold-irqs-2-40,wait45", ["END"], ["bird-hang: core"], False),
    "woken":       ("game1,wait3,asleep1,wait5,asleep0,wait1,hold-irqs-2-90,wait60", ["core 1 hung"], ["END"], True),
    "left":        ("game1,wait6,game0,wait1,hold-irqs-2-40,wait45", ["END"], ["bird-hang: core"], False),
    "goes-on":     ("game1,wait3,shows-60-60,hold-irqs-2-40,wait45", ["core 1 takes", "the game goes on", "core 1 came back", "END"], ["hung in a game"], False),
    "goes-on-slow": ("game1,wait3,shows-8-60,hold-kernel-4-40,wait45", ["core 2 stays", "the game goes on", "END"], ["hung in a game"], False),
    "stops-later": ("game1,wait3,shows-60-30,hold-irqs-2-90,wait80", ["the game goes on", "core 1 hung"], ["END"], True),
    "only-a-clock": ("game1,wait3,shows-1-60,hold-irqs-2-90,wait60", ["core 1 hung"], ["END", "goes on"], True),
    "left-hanging": ("game1,wait3,hold-irqs-8-60,wait5,game0,wait50", ["END"], ["hung in a game"], False),
    "shut-hanging": ("game1,wait3,shows-60-60,hold-irqs-8-90,wait30,reboot", ["the game goes on"], ["hung in a game", "END"], True),
    "deep-sleep":  ("game1,wait3,freeze30", ["STEP freeze"], ["bird-hang: core", "REFUSED"], False),  # nothing wakes this board
    "restart":     ("game1,wait3,reboot", [], ["REFUSED", "END"], True),
}


def case(name, qemu, image, dtb, work):
    todo, want, never, restarts = CASES[name]
    out, card = work / f"{name}.log", work / f"{name}.card"
    card.write_bytes(bytes(64 << 20))
    begun = time.monotonic()
    guest = subprocess.Popen(
        [qemu, "-M", "h700", "-m", "1G", "-display", "none", "-monitor", "none", "-serial", f"file:{out}", "-no-reboot",
         "-drive", f"if=sd,index=0,format=raw,file={card}", "-kernel", image, "-initrd", work / "initrd", "-dtb", dtb,
         "-append", f"console=ttyS0,115200 rdinit=/init loglevel=5 do={todo}"], stdin=subprocess.DEVNULL)
    text, ended = "", False
    while time.monotonic() - begun < (70 if "freeze" in todo else 200):
        time.sleep(0.5)
        text = out.read_text(errors="replace").replace("\r", "") if out.exists() else ""
        ended = guest.poll() is not None
        if ended or "\nEND" in text:
            break
    took = time.monotonic() - begun
    guest.kill()
    guest.wait()
    card.unlink()
    wrong = [f"missing: {w}" for w in want if not re.search(w, text)] + [f"said: {n}" for n in never if n in text]
    if "GUARD there" not in text:
        wrong.append("no guard in this kernel")
    if ended != restarts:
        wrong.append("it restarted" if ended else "it did not restart")
    return name, wrong, took, text


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    qemu, image, dtb, *names = sys.argv[1:]
    bad = 0
    with tempfile.TemporaryDirectory(prefix="bird-hang-") as tmp:
        work = Path(tmp)
        (work / "root/dev").mkdir(parents=True)
        for place in ("proc", "sys"):
            (work / "root" / place).mkdir()
        (work / "init.c").write_text(INIT)
        subprocess.run(["aarch64-linux-gnu-gcc", "-O2", "-Wall", "-static", "-pthread", work / "init.c", "-o", work / "root/init"], check=True)
        subprocess.run(["sh", "-c", "find . | cpio -o -H newc 2>/dev/null >../initrd"], cwd=work / "root", check=True)
        with ThreadPoolExecutor(3) as pool:
            for name, wrong, took, text in pool.map(lambda n: case(n, qemu, image, dtb, work), dict.fromkeys(names or CASES)):
                held = re.search(r"STEP hold\S+ ([\d.]+)", text)
                found = re.search(r"\[ *([\d.]+)\] bird-hang: core", text)
                died = re.search(r"\[ *([\d.]+)\] Kernel panic", text)
                times = [f"{label} {float(m[1]) - float(held[1]):.0f} s" for label, m in (("found after", found), ("restart after", died)) if m and held]
                print(f"{'FAIL' if wrong else 'ok  '} {name:12} {took:4.0f} s  {', '.join(times)}{'; '.join(wrong)}", flush=True)
                if wrong:
                    bad += 1
                    print("\n".join("     | " + line for line in text.splitlines()[-25:]))
    sys.exit(bad > 0)


main()
