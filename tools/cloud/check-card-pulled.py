#!/usr/bin/env python3
"""The card is pulled while a finished build switches off: it has to end in off (docs/POWER_OFF.md).

usage: check-card-pulled.py [--keep DIR] [--only NAME,...] [--with NAME=FILE]... QEMU KERNEL BUSYBOX BUILD STORAGE

Starts a signed build whole on the h700-qemu.patch board, as check-first-press.py does, and
chooses Quit > Shutdown with the buttons. The light goes out at the press, so a person may
pull the card while the last things are still written. A small program that lies in memory
waits for the dark, then takes the card's driver away, which ends in the kernel as pulling
does: the disk is gone, and what was mounted from it only gives errors.

The emulator is off 0.2 s after the press. A new card takes seconds, as its first shutdown
puts the chosen look in place. A stand-in for that program does nothing for three seconds.

  whole      nobody pulls the card
  light-N    pulled N ms after the light went out
  late-N     from the dark on no program can be started from the card, and Linux takes the
             card away only N ms later. So it is on a handheld, whose slot is looked at again
             before a card counts as gone
  menu       pulled while the menu runs, then Quit > Shutdown

In each the board has to switch off within ten seconds, and the light must never come back.
--with puts another file in place of one of the build, before anything has started it:
init (PID 1) or supervisor. One line PASS or FAIL for each. The clock counts
instructions, so the times show order and not the handheld's.
"""
import argparse
from pathlib import Path
import re
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
press = runpy.run_path(str(HERE/"check-first-press.py"))
put, run, number, need = (press[name] for name in ("put", "run", "number", "need"))
UP, DOWN, A = press["UP"], "545", press["A"]
PLACES = {"init": "/usr/lib/systemd/systemd", "supervisor": "/flash/bird/supervisor.sh"}

PULL = r"""
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <time.h>
#include <unistd.h>

static int out;
static double up(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}
static void say(const char *what)
{
    char line[128];
    int n = snprintf(line, sizeof line, "\nCHECK %.3f %s\n", up(), what);
    if (write(out, line, n) != n)
        _exit(1);
}
static int dark(void)
{
    char c[8] = "";
    int fd = open("/sys/class/backlight/backlight/bl_power", O_RDONLY);
    if (fd < 0 || read(fd, c, sizeof c - 1) < 1)
        say("FAIL no light to look at");
    close(fd);
    return c[0] != '0';
}
static void pull(void)
{
    int fd = open("/sys/bus/platform/drivers/sunxi-mmc/unbind", O_WRONLY);
    say("PULL");
    if (fd < 0 || write(fd, "4020000.mmc", 11) != 11)
        say("FAIL not pulled");
    say(access("/sys/block/mmcblk0", F_OK) ? "PULLED" : "FAIL the card is still there");
}
int main(int count, char **words)
{
    int ms = count > 1 ? atoi(words[1]) : 0;
    out = open("/dev/ttyS0", O_WRONLY);
    mlockall(MCL_CURRENT | MCL_FUTURE);
    if (ms == -2)
        pull();
    say("READY");
    while (!dark())
        usleep(1000);
    say("DARK");
    if (count > 2 && mount("/dev/null", "/usr/lib/systemd/systemd", NULL, MS_BIND, NULL))
        say("FAIL programs still start");
    if (ms >= 0) {
        usleep(ms * 1000);
        pull();
    }
    for (double end = up() + 10; up() < end; usleep(5000))
        if (!dark()) {
            say("FAIL the light came back");
            break;
        }
    sleep(5);
    say("FAIL still on");
    say("END");
    for (;;)
        pause();
}
"""

REPORT = r"""
B=/usr/bin/busybox D=/run/bird/check
: >$D/on
say() { read -r up _ </proc/uptime; echo "CHECK $up $*" >/dev/ttyS0; }
press() { read -r up _ </proc/uptime; $D/early-press /dev/input/event4 $((${up%.*} * 1000 + 1500)) "$1"; }
n=900
until [ -e /run/bird/application-contract-ready ] && [ -s /storage/bird-data/Bird/state/library.catalog ]; do
	n=$((n - 1)); [ $n -gt 0 ] || { say FAIL applications never ready; say END; exit; }
	$B usleep 100000
done
$B sleep 5
case $($B cat $D/case) in whole) ms=-1 ;; menu) ms=-2 ;; light-*) ms=$($B sed s/light-// $D/case) ;; late-*) ms="$($B sed s/late-// $D/case) late" ;; esac
$B cp $D/early-press $D/pull /run/
echo 8 >/proc/sys/kernel/printk    # PID 1's steps on the console
# The work of a new card's first shutdown (use_start_look in supervisor.sh).
echo x >/storage/bird-data/Bird/state/start-look
printf 'import time\ntime.sleep(3)\n' >/run/themes.py
$B mount --bind /run/themes.py /flash/bird-releases/*/update/themes.py || say FAIL no stand-in for the look
# The buttons first, as with the card gone nothing else could be started.
read -r up _ </proc/uptime; t=$((${up%.*} * 1000 + 3000))
/run/early-press /dev/input/event4 $t UP $((t + 700)) A $((t + 1400)) DOWN $((t + 1800)) DOWN $((t + 2500)) A &
exec /run/pull $ms
""".replace("UP", UP).replace("DOWN", DOWN).replace(" A ", f" {A} ")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep", type=Path, required=True, metavar="DIR", help="work there; a filled card there is used again")
    parser.add_argument("--only", default="whole,light-0,light-500,light-2500,late-3300,late-4000,menu")
    parser.add_argument("--with", dest="other", action="append", default=[], metavar="NAME=FILE")
    parser.add_argument("--fill-qemu", default="qemu-system-aarch64")
    for name in ("qemu", "kernel", "busybox", "build", "storage"):
        parser.add_argument(name, type=lambda x: Path(x).resolve())
    options = parser.parse_args()
    work = options.keep.resolve()
    work.mkdir(exist_ok=True)
    shutil.rmtree(work/"added", ignore_errors=True)
    bench = press["Bench"](options, work)
    added = work/"added"
    put(added/"check/report", REPORT)
    put(work/"pull.c", PULL)
    run("aarch64-linux-gnu-gcc", "-O2", "-static", "-Wall", "-Werror", work/"pull.c", "-o", added/"check/pull")
    last, more = (added/"opt/bird/bird-hand-over").read_text(), "$B cp /check/pull /run/bird/check/\n"
    for item in options.other:
        name, file = item.split("=", 1)
        # As the build writes its own name into the supervisor.
        put(added/"check"/name, Path(file).read_bytes().replace(b"RELEASE_ID=v0.0.0-unbuilt", b"RELEASE_ID="+bench.release.encode()), 0o755)
        more += f"$B cp /check/{name} /run/bird/check/ && $B mount --bind /run/bird/check/{name} /sysroot{PLACES[name]} || echo 'CHECK FAIL no {name}' >/dev/ttyS0\n"
    mark = "$B mount --bind /run/bird/check/game"
    assert last.count(mark) == 1
    put(added/"opt/bird/bird-hand-over", last.replace(mark, more+mark), 0o755)
    if not (work/"card-ready").exists():
        # The card's first start makes its lists and more. The one after it is an ordinary one.
        text = bench.start("first", bench.copy("new", "ready"), "whole", limit=600)
        need("FAIL" not in text and " DARK" in text, "the first start did not switch off:\n"+text[-3000:])
    failed = False
    for name in options.only.split(","):
        card = bench.copy("ready", name)
        text = bench.start(name, card, name, limit=600)
        card.unlink()
        bad = re.search(r"^(CHECK (?:\S+ )?FAIL.*|.*Kernel panic.*|.*Internal error.*)$", text, re.M)
        ok = not bad and " DARK" in text and "CHECK" in text and not re.search(r"^CHECK \S+ END$", text, re.M)
        early = name != "whole" and not re.search(r" PULL(ED)?$", text, re.M)    # Off before the pull began: it says nothing.
        failed |= not ok
        marks = " / ".join(re.findall(r"^CHECK (\S+ (?:DARK|PULL|PULLED|FAIL.*))$", text, re.M))
        print("FAIL" if not ok else "SKIP" if early else "PASS", name+":", bad[1] if bad else "off", "|", marks, flush=True)
    print("FAIL" if failed else "PASS")
    sys.exit(failed)


if __name__ == "__main__":
    main()
