#!/bin/bash
# Three-level page tables against four, on two kernels built from one tree
# (docs/KERNEL_SPECIALIZATION.md "Three-level page tables"). For each it asks
# for memory the way our emulators do (kernel/rocknix/tests/va39-probe.c),
# reads what page tables cost and times fork, exec and page faults.
#
#   check-va39-guest.sh IMAGE48 IMAGE39 [FOLDER]
#
# Both Images need SERIAL_AMBA_PL011_CONSOLE. FOLDER holds more programs: each
# line of its "run" file is a command, started from /extra. Its lib folder, if
# any, becomes /lib.
# Emulated times count instructions at a fixed 2 ns, so they compare work and
# not latency, and an emulator has no TLB: nothing here shows a shorter walk.
set -euo pipefail
[[ $# = 2 || $# = 3 ]] || { echo "usage: $0 IMAGE48 IMAGE39 [FOLDER]" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/../.." && pwd)
CC=${CC:-aarch64-linux-gnu-gcc}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/va39.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
root=$tmp/root
mkdir -p "$root"/{proc,sys,dev,tmp,extra}
if [[ $# = 3 ]]; then cp -a "$3/." "$root/extra/"; ln -s extra/lib "$root/lib"; fi
"$CC" -std=gnu11 -O2 -mcpu=cortex-a53 -Wall -Wextra -Werror -pthread \
    -static-pie -o "$root/va39-probe" "$repo/kernel/rocknix/tests/va39-probe.c"
cat >"$tmp/init.c" <<'C'
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/wait.h>
#include <unistd.h>
static void meminfo(const char *when)
{
    char row[128];
    FILE *f = fopen("/proc/meminfo", "r");
    while (f && fgets(row, sizeof(row), f))
        if (!strncmp(row, "MemTotal", 8) || !strncmp(row, "PageTables", 10))
            printf("MEM %s %s", when, row);
    if (f) fclose(f);
}
static void run(char *const a[])
{
    int status = 0;
    pid_t pid = fork();
    if (!pid) { execv(a[0], a); _exit(127); }
    waitpid(pid, &status, 0);
    if (status) printf("FAILED %s %x\n", a[0], status);
}
int main(void)
{
    mount("proc", "/proc", "proc", 0, 0);
    mount("sys", "/sys", "sysfs", 0, 0);
    mount("dev", "/dev", "devtmpfs", 0, 0);
    mount("tmp", "/tmp", "tmpfs", 0, 0);
    int console = open("/dev/console", O_RDWR);
    dup2(console, 0); dup2(console, 1); dup2(console, 2);
    setvbuf(stdout, NULL, _IONBF, 0);
    meminfo("start");
    pid_t idle[40];
    for (int i = 0; i < 40; i++)
        if (!(idle[i] = fork())) { execl("/va39-probe", "va39-probe", "wait", NULL); _exit(127); }
    sleep(1);
    meminfo("40-programs");
    for (int i = 0; i < 40; i++) { kill(idle[i], 9); waitpid(idle[i], NULL, 0); }
    run((char *[]){ "/va39-probe", "maps", NULL });
    run((char *[]){ "/va39-probe", "game", NULL });
    run((char *[]){ "/va39-probe", "cost", NULL });
    if (chdir("/extra")) return 1;
    char row[512];
    FILE *f = fopen("run", "r");
    while (f && fgets(row, sizeof(row), f)) {
        char *a[16] = { 0 }, *save;
        int n = 0;
        for (char *w = strtok_r(row, " \n", &save); w && n < 15; w = strtok_r(NULL, " \n", &save)) a[n++] = w;
        if (n) run(a);
    }
    printf("DONE\n");
    sync();
    reboot(RB_AUTOBOOT);
    return 0;
}
C
sed -i '1i #include <signal.h>' "$tmp/init.c"
"$CC" -O1 -Wall -Werror -static -o "$root/init" "$tmp/init.c"
(cd "$root" && find . | cpio -o -H newc 2>/dev/null | gzip -1 >"$tmp/root.gz")
boot() { # the four-level kernel first
    timeout "${BIRD_GUEST_SECONDS:-300}" "${QEMU_AARCH64:-qemu-system-aarch64}" -M virt,gic-version=2 \
        -cpu cortex-a53 -smp 1 -m 2048 -icount shift=1,sleep=off -nographic -no-reboot \
        -kernel "$1" -initrd "$tmp/root.gz" -append "console=ttyAMA0 panic=1 quiet" </dev/null >"$2" 2>&1 || true
}
boot "$1" "$tmp/48" & boot "$2" "$tmp/39" & wait
if [[ -n ${BIRD_GUEST_LOGS:-} ]]; then cp "$tmp/48" "$tmp/39" "$BIRD_GUEST_LOGS/"; fi
python3 - "$tmp/48" "$tmp/39" <<'P'
import re, sys
found = {}
for path, width in ((sys.argv[1], 48), (sys.argv[2], 39)):
    text = open(path, errors="replace").read()
    assert "DONE" in text and "FAIL" not in text, f"{width}: " + text[-3000:]
    assert f"WIDTH {width}" in text, "wrong kernel in place"
    # A fixed address above 39 bits must be refused, never silently moved.
    assert ("ABOVE39 ok" in text) == (width == 48), text
    row = {f"cost {n}, ns": int(v) for n, v in re.findall(r"COST (\S+) (\d+)", text)}
    memory = {(w, n): int(v) for w, n, v in re.findall(r"MEM (\S+) (\w+):\s+(\d+)", text)}
    row["MemTotal, KiB"] = memory["start", "MemTotal"]
    row["page tables of 40 small programs, KiB"] = \
        memory["40-programs", "PageTables"] - memory["start", "PageTables"]
    row["page tables of a game, KiB"] = int(re.search(r"GAME vmpte (\d+)", text)[1])
    row["largest reservation, GiB"] = int(re.search(r"LARGEST_GIB (\d+)", text)[1])
    found[width] = row
for name in found[48]:
    a, b = found[48][name], found[39][name]
    print(f"{name:42} {a:>10} {b:>10} {b - a:>+9}")
small = "page tables of 40 small programs, KiB"
assert found[39][small] < found[48][small]
assert found[39]["page tables of a game, KiB"] < found[48]["page tables of a game, KiB"]
print("va39 guest: ok")
P
