#!/bin/bash
# Run tools/a53/play-trace on a real arm64 kernel without a handheld: four
# emulated Cortex-A53s, a display from vkms and known work from
# kernel/rocknix/tests/play-trace-load.c. It checks counts, placement and
# late pictures. Emulated cycle counters also count idle time, so nothing
# here says anything about energy, caches or what tracing costs.
#
#   check-play-trace-guest.sh IMAGE
#
# IMAGE is an arm64 kernel with SMP, PERF_EVENTS, ARM_PMUV3, DEVTMPFS,
# BLK_DEV_INITRD and RD_GZIP, SERIAL_AMBA_PL011_CONSOLE and DRM_VKMS built in.
# Leave FTRACE, SCHEDSTATS and DEBUG_FS off, as on the unit. About a minute.
set -euo pipefail
image=${1:?an arm64 Image}
repo=$(cd "$(dirname "$0")/../.." && pwd)
CC=${CC:-aarch64-linux-gnu-gcc}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/play-trace.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
flags=(-std=gnu11 -O2 -mcpu=cortex-a53 -Wall -Wextra -Werror -static)
"$CC" "${flags[@]}" -o "$tmp/trace" "$repo/tools/a53/play-trace.c"
"$CC" "${flags[@]}" -pthread -o "$tmp/load" "$repo/kernel/rocknix/tests/play-trace-load.c"
cat >"$tmp/init.c" <<'C'
#include <fcntl.h>
#include <stdio.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
static void run(char *const a[])
{
    int status = 0;
    pid_t pid = fork();
    if (!pid) { execv(a[0], a); _exit(127); }
    waitpid(pid, &status, 0);
    if (status) printf("FAILED %s %d\n", a[0], status);
    fflush(stdout);
}
#define TRACE(...) run((char *[]){ "/trace", __VA_ARGS__, NULL })
int main(void)
{
    int in[2];
    mkdir("/proc", 0755); mkdir("/sys", 0755); mkdir("/dev", 0755);
    if (mount("proc", "/proc", "proc", 0, 0) || mount("sys", "/sys", "sysfs", 0, 0) ||
        mount("dev", "/dev", "devtmpfs", 0, 0) || pipe(in))
        return 1;
    int console = open("/dev/console", O_RDWR);
    dup2(console, 0); dup2(console, 1); dup2(console, 2);
    TRACE("--seconds", "1", "--label", "menu");
    if (!fork()) {
        dup2(in[0], 0);
        close(in[1]);
        /* Our own kernel recipe numbers the display card1. */
        execl("/load", "load", access("/dev/dri/card1", F_OK) ? "/dev/dri/card0" : "/dev/dri/card1", NULL);
        _exit(127);
    }
    sleep(1);
    /* Four milliseconds before the refresh: an emulated timer is late. */
    TRACE("--seconds", "6", "--lead", "4000", "--label", "play");
    TRACE("--seconds", "2", "--lead", "4000", "--label", "placed",
          "--place", "load-beat=8,fifo:2", "--place", "load=6");
    TRACE("--seconds", "2", "--lead", "4000", "--label", "after");
    TRACE("--cost");
    printf("DONE\n");
    fflush(stdout);
    sync();
    reboot(RB_AUTOBOOT);
    return 0;
}
C
"$CC" -O1 -Wall -Werror -static -o "$tmp/init" "$tmp/init.c"
(cd "$tmp" && printf 'init\ntrace\nload\n' | cpio -o -H newc 2>/dev/null | gzip -1 >root.gz)
timeout 170 "${QEMU_AARCH64:-qemu-system-aarch64}" -M virt,gic-version=2 -cpu cortex-a53 -smp 4 -m 512 \
    -nographic -no-reboot -kernel "$image" -initrd "$tmp/root.gz" \
    -append "console=ttyAMA0 panic=1 quiet" </dev/null >"$tmp/out" 2>&1 || true
python3 - "$tmp/out" <<'P'
import json, sys
text = open(sys.argv[1], errors="replace").read()
assert "DONE" in text and "FAILED" not in text, text[-3000:]
rows = [json.loads(l) for l in text.splitlines() if l.startswith("{")]
run = {r["label"]: r for r in rows if "label" in r}

def threads(label):
    return {t["name"]: t for t in run[label]["threads"]}

assert run["menu"]["pictures"] is None  # nobody has the display open
assert run["menu"]["page_tables"]["address_bits"] in (39, 48) and run["menu"]["page_tables"]["kb"] > 0
for r in run.values():
    assert r["trace"]["lost"] == r["trace"]["out_of_order"] == r["trace"]["unknown_ms"] == 0, r["trace"]
    assert r["energy_model"] is None  # no clock table here
play, t = run["play"], threads("play")
assert t["load-spin"]["cpu_pct"] > 97 and t["load-spin"]["wakes_per_s"] < 1
assert 190 < t["load-beat"]["wakes_per_s"] < 205 and 15 < t["load-beat"]["cpu_pct"] < 40
assert 4.6 < t["load-beat"]["every_ms"] < 5.4 and t["load-beat"]["burst_us_p50"] > 950
assert t["load-spin"]["mcycles"] > 0  # the A53's own counter through perf
p = play["pictures"]
assert p["client"] == "load" and 59 < p["mode_hz"] < 61 and p["refreshes"] > 340, p
# Nine pictures stay one refresh, the tenth two. The emulated display may
# also miss some, never the other way round.
assert p["usual_stay"] == 1 and p["late"] >= p["shown"] // 10 - 1, p
assert abs(sum(int(k.rstrip("+")) * n for k, n in p["stays"].items()) - p["refreshes"]) <= 9, p
placed, after = threads("placed"), threads("after")
assert placed["load-beat"]["cpus"] == "8" and placed["load-beat"]["class"] == "fifo:2"
assert placed["load-beat"]["on_cpu_pct"][3] >= 99 and placed["load-spin"]["cpus"] == "6"
assert after["load-beat"]["cpus"] == "f" and after["load-beat"]["class"] == "normal:0"
assert after["load-spin"]["cpus"] == "f"
assert rows[-1]["switch_ns"] > 0
print("play-trace guest: ok", json.dumps({k: p[k] for k in ("refreshes", "shown", "late")}),
      "emulated cost", json.dumps(rows[-1]))
P
