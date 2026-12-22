#!/bin/bash
# The idle power-down state in a real arm64 kernel, without a handheld:
# four emulated Cortex-A53s and QEMU's own PSCI, which takes the state's number
# and waits like WFI. It checks who uses the state and counts what idle costs.
# Nothing loses power here, so it says nothing about energy or wake time.
#
#   check-cpu-idle-guest.sh IMAGE
#
# IMAGE is the default kernel with h700-cpu-idle.patch and the QEMU console
# (SERIAL_AMBA_PL011_CONSOLE). Needs dtc and fdtoverlay. A few seconds.
#
#   today   no state in the device tree, as in every build
#   state   the state from cpu-idle.dtso, off until asked for
set -euo pipefail
image=${1:?an arm64 Image}
repo=$(cd "$(dirname "$0")/../.." && pwd)
CC=${CC:-aarch64-linux-gnu-gcc}
qemu=${QEMU_AARCH64:-qemu-system-aarch64}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/cpu-idle.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
"$CC" -std=gnu11 -O2 -mcpu=cortex-a53 -Wall -Wextra -Werror -static -pthread -o "$tmp/core-wake" "$repo/tools/a53/core-wake.c"
cat >"$tmp/init.c" <<'C'
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#define CPU "/sys/devices/system/cpu/"
static void show(const char *path)
{
    char text[128] = "none";
    int fd = open(path, O_RDONLY);
    if (fd >= 0) {
        ssize_t n = read(fd, text, sizeof(text) - 1);
        text[n > 0 ? n : 0] = 0;
        text[strcspn(text, "\n")] = 0;
        close(fd);
    }
    printf("%s=%s\n", path + strlen("/sys/devices/system/"), text);
}
static void states(const char *when)
{
    char path[96];
    printf("[%s]\n", when);
    show(CPU "cpuidle/current_driver");
    for (int cpu = 0; cpu < 4; cpu++) {
        static const char *const names[] = { "name", "disable", "default_status", "usage" };
        for (int i = 0; i < 4; i++) {
            snprintf(path, sizeof(path), CPU "cpu%d/cpuidle/state1/%s", cpu, names[i]);
            show(path);
        }
    }
    show("/sys/devices/system/clockevents/broadcast/current_device");
}
static void set(int cpu, const char *value)
{
    char path[96];
    snprintf(path, sizeof(path), CPU "cpu%d/cpuidle/state1/disable", cpu);
    int fd = open(path, O_WRONLY);
    if (fd < 0 || write(fd, value, 1) != 1)
        printf("FAILED %s\n", path);
    close(fd);
}
/* A core counts a use when it wakes, and one that sleeps through a change does
 * not notice it, so let each run a moment and sleep a few times. */
static void rest(void)
{
    cpu_set_t set;
    for (int cpu = 0; cpu < 4; cpu++) {
        CPU_ZERO(&set);
        CPU_SET(cpu, &set);
        if (sched_setaffinity(0, sizeof(set), &set)) printf("FAILED pin\n");
        for (int i = 0; i < 20; i++) usleep(50000);
    }
    CPU_ZERO(&set);
    CPU_SET(0, &set);
    sched_setaffinity(0, sizeof(set), &set);
}
static void run(const char *core)
{
    int status = 0;
    if (!fork()) {
        execl("/core-wake", "core-wake", "--core", core, "--wakes", "100", NULL);
        _exit(127);
    }
    wait(&status);
    if (status) printf("FAILED core-wake %d\n", status);
}
int main(void)
{
    mkdir("/proc", 0755); mkdir("/sys", 0755); mkdir("/dev", 0755);
    if (mount("proc", "/proc", "proc", 0, 0) || mount("sys", "/sys", "sysfs", 0, 0) ||
        mount("dev", "/dev", "devtmpfs", 0, 0))
        return 1;
    int console = open("/dev/console", O_RDWR);
    dup2(console, 0); dup2(console, 1); dup2(console, 2);
    setvbuf(stdout, NULL, _IOLBF, 0);
    sleep(3);
    states("boot");
    run("1");
    states("after");
    if (!access(CPU "cpu1/cpuidle/state1/disable", F_OK)) {
        for (int cpu = 1; cpu < 4; cpu++) set(cpu, "0");
        rest();
        states("menu");
        /* What the launch owner holds for a game. */
        int hold = open("/dev/cpu_dma_latency", O_WRONLY);
        if (hold < 0 || write(hold, "\0\0\0\0", 4) != 4) printf("FAILED hold\n");
        /* The write wakes the cores that are down; each counts that use now. */
        rest();
        states("game");
        rest();
        states("game later");
        /* A dead owner's file closes by itself. */
        close(hold);
        rest();
        states("menu again");
    }
    printf("DONE\n");
    sync();
    reboot(RB_AUTOBOOT);
    return 0;
}
C
"$CC" -O1 -Wall -Werror -static -o "$tmp/init" "$tmp/init.c"
(cd "$tmp" && printf 'init\ncore-wake\n' | cpio -o -H newc 2>/dev/null | gzip -1 >root.gz)
machine=(-M virt,gic-version=2 -cpu cortex-a53 -smp 4 -m 512 -nographic -no-reboot -nodefaults -serial stdio)
"$qemu" "${machine[@]}" -M dumpdtb="$tmp/padded.dtb" >/dev/null
# QEMU pads its tree to a megabyte, which is too long for Linux once passed back.
dtc -q -I dtb -O dtb -o "$tmp/today.dtb" "$tmp/padded.dtb"
# The state as the overlay has it, on QEMU's tree, which has no labels. QEMU
# returns from a power-down as if it had been refused, and Linux then counts no
# use, so here the state's number says standby. The driver, the governor and the
# timer hand-over are the same; only saving the core's registers is left out.
{
    printf '/dts-v1/;\n/plugin/;\n&{/cpus} {\n'
    sed -n '/^\tidle-states {/,/^\t};/p' "$repo/tools/system/cpu-idle.dtso" |
        sed 's/<0x00010000>/<0x0>/'
    for cpu in 0 1 2 3; do printf 'cpu@%d { cpu-idle-states = <&cpu_sleep>; };\n' "$cpu"; done
    printf '};\n'
} >"$tmp/state.dtso"
dtc -q -@ -I dts -O dtb -o "$tmp/state.dtbo" "$tmp/state.dtso"
fdtoverlay -i "$tmp/today.dtb" -o "$tmp/state.dtb" "$tmp/state.dtbo"
# One emulated core at a time and a clock that counts instructions: the
# numbers repeat, and one instruction is one nanosecond.
for tree in today state; do
    timeout 170 "$qemu" "${machine[@]}" -accel tcg,thread=single -icount shift=0,sleep=off \
        -kernel "$image" -initrd "$tmp/root.gz" -dtb "$tmp/$tree.dtb" \
        -append "console=ttyAMA0 panic=1 quiet" </dev/null >"$tmp/$tree.out" 2>&1 || true &
done
wait
[ -z "${KEEP:-}" ] || cp "$tmp"/*.out "$KEEP"
python3 - "$tmp/today.out" "$tmp/state.out" <<'P'
import json, sys
found = {}
for name, path in zip(("today", "state"), sys.argv[1:]):
    text = open(path, errors="replace").read()
    assert "DONE" in text and "FAILED" not in text, text[-3000:]
    parts, at = {}, None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            at = parts.setdefault(line[1:-1], {})
        elif line.startswith("{"):
            parts["wake"] = json.loads(line)["arms"]
        elif at is not None and "=" in line:
            key, _, value = line.partition("=")
            at[key] = value
    found[name] = parts
today, state = found["today"], found["state"]


def usage(when):
    return [int(state[when][f"cpu/cpu{n}/cpuidle/state1/usage"]) for n in range(4)]


# Without the state nothing changed: no driver, one arm.
assert today["boot"]["cpu/cpuidle/current_driver"] == "none" and list(today["wake"]) == ["off"]
assert state["boot"]["cpu/cpuidle/current_driver"] == "psci_idle"
for n in range(4):
    cpu = f"cpu/cpu{n}/cpuidle/state1/"
    assert state["boot"][cpu + "name"] == "cpu-sleep-0"
    assert (state["boot"][cpu + "disable"], state["boot"][cpu + "default_status"]) == ("1", "disabled")
assert usage("boot") == [0] * 4, "a core used the state during the start"
wake = state["wake"]
assert wake["off"]["power_downs"] == wake["held"]["power_downs"] == 0 < wake["rest"]["power_downs"], wake
assert state["after"]["cpu/cpu1/cpuidle/state1/disable"] == "1", "core-wake left the state on"
menu, game, later, again = map(usage, ("menu", "game", "game later", "menu again"))
assert all(b > a for a, b in list(zip(usage("after"), menu))[1:]), "a core never used it at the menu"
assert later == game, "a core used the state while the game held it off"
assert all(b > a for a, b in list(zip(later, again))[1:]), "it did not come back after the game"
assert again[0] == 0, "core 0 used the state"
count = {"today": today["wake"]["off"], **wake}
print("cpu idle guest: ok. Instructions per wake:",
      ", ".join(f"{k} {v['instructions_per_wake']:.0f}" for k, v in count.items()))
# Only the core's own timer: a wake from another core would also count what that
# core does next, because QEMU runs the four in turn here.
print("From its own timer to the thread (median, instructions):",
      ", ".join(f"{k} {v['timer_us']['p50'] * 1000:.0f}" for k, v in count.items()))
P
