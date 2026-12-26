#!/usr/bin/env python3
"""Complete starts of a build with PSP as a part, where somebody rests on consoles in the menu (bird-ahead).

usage: check-emulator-ahead.py [--keep DIR] [--fill-qemu Q] QEMU KERNEL BUSYBOX BUILD STORAGE

The arguments and the emulated board are those of check-first-press.py, which also
fills the card. Its presses go through the real menu, PID 1, bird-scope and bird-ready.

  off   the first start, with Read ahead off (no Bird/state/read-ahead): resting on every console
        mounts nothing and reads nothing from the card
  on    with that file: consoles passed quickly are not read, resting on PSP mounts its
        part and reads its files, looking again reads nothing, and the menu goes on
        moving meanwhile. A PSP game chosen while its files are being read stops the
        reading. The part can then be let go, and once its file is deleted nothing
        mounts it again

One line PASS or FAIL for each, with the bytes the card gave. Times count instructions
of all four cores and say nothing about the handheld. PPSSPP runs from its part
but shows no picture here, so the check ends it.
"""
import argparse
import importlib.util
from pathlib import Path
import re
import shutil
import sys
import tempfile

spec = importlib.util.spec_from_file_location("first_press", Path(__file__).with_name("check-first-press.py"))
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
need, number = base.need, base.number
UP, DOWN = "544", "545"

HEAD, _, _ = base.REPORT.partition("wait_for 90 has")
REPORT = HEAD + r"""
DATA=/storage/bird-data SWITCH=$DATA/Bird/state/read-ahead PART=/run/bird/packs/ppsspp
PACK=$(echo $DATA/Bird/runtime/*/packs/ppsspp.birdpack)
sectors() { set -- $($B cat /sys/block/mmcblk0/stat); echo $3; }
ahead() { $B grep -c "bird-ahead start" /run/bird/log/init; }
resting() { $B cat /run/bird/ahead 2>/dev/null; }
mounted() { $B grep -q " $PART " /proc/mounts; }
idle() { ! $B pidof bird-ready bird-scope >/dev/null; }
# from_part: the programs that run from it
from_part() { $B grep -l " $PART/\| /usr/bin/ppsspp" /proc/[0-9]*/maps 2>/dev/null | $B cut -d / -f 3 | $B grep .; }
# quiet: until the card has given nothing for a second
quiet() { until s=$(sectors); $B sleep 1; [ "$s" = "$(sectors)" ]; do :; done; }
# open_consoles: from Home through Play to the list of consoles, the first row of both. Only with
# the switch does anything tell that it is open, so the second start proves it for the first.
open_consoles() { press 305; $B sleep 1; press 305; $B sleep 1; }
wait_for 90 has 'bird adopted persistent initramfs launcher' $LOG || end FAIL no shell took over
wait_for 60 [ -e /run/bird/application-contract-ready ] || end FAIL applications never ready
wait_for 120 [ -s $DATA/Bird/state/library.catalog ] || end FAIL no list of games
$B sleep 12
quiet
before=$(sectors)
open_consoles
case $CASE in
off)
	for i in 1 2 3 4 5; do press DOWN; $B sleep 1; done
	$B sleep 1
	[ ! -e /run/bird/ahead-on ] && ! resting || end FAIL asked without its file
	say read $(($(sectors) - before)) sectors, asked $($B grep -c "bird-ahead" /run/bird/log/init)
	mounted && end FAIL a part was mounted
	[ $(ahead) = 0 ] || end FAIL it ran without its file
	$B mkdir -p ${SWITCH%/*}; echo on >$SWITCH
	end OK ;;
on)
	resting >/dev/null || end FAIL no list of consoles
	# Which rows GB and PSP are on, by looking at every console once.
	psp=0 gb=
	until resting | $B grep -q /PSP/; do
		! resting | $B grep -q /GB/ || gb=$psp
		psp=$((psp + 1)); [ $psp -lt 9 ] || end FAIL no PSP; press DOWN; $B sleep 1
	done
	[ -n "$gb" ] || end FAIL no GB before PSP
	wait_for 60 idle; quiet
	say first look $(($(sectors) - before)) sectors, $(ahead) times
	mounted || end FAIL the part is not mounted
	before=$(sectors) times=$(ahead)
	for i in 1 2 3; do press UP; $B sleep 1; press DOWN; $B sleep 1; done
	# Into a list and out before a game's own rest (200 ms) is over.
	press A; $B usleep 50000; press B; $B sleep 1
	say looked again $(($(sectors) - before)) sectors, $(($(ahead) - times)) times
	$B umount $PART || end FAIL the part is held
	$B grep -q ppsspp.birdpack /sys/block/loop*/loop/backing_file && end FAIL its file is held
	# A game on GB and back: a new menu, that asks again. Then nothing in memory.
	for i in $($B seq $gb $((psp - 1))); do press UP; $B usleep 100000; done
	press A; $B sleep 1; press A
	wait_for 60 playing || end FAIL no game on GB
	$B sleep 3; press LEAVE; wait_for 60 menu || end FAIL no menu after the game
	$B sleep 4; press B; $B sleep 2; quiet
	echo 3 >/proc/sys/vm/drop_caches
	before=$(sectors) times=$(ahead)
	# Quickly past the consoles between them, and PSP's game while its files are being read.
	for i in $($B seq $gb $((psp - 1))); do press DOWN; $B usleep 100000; done
	say flicked past $((psp - gb - 1)) consoles, $(($(ahead) - times)) asked
	wait_for 5 mounted || end FAIL not mounted for the new menu
	press A; press A
	i=0; while [ -e /run/bird/ahead ]; do i=$((i + 1)); [ $i -lt 500 ] || end FAIL PSP was not chosen; $B usleep 10000; done
	i=0; until idle || [ $i = 500 ]; do i=$((i + 1)); $B usleep 1000; done
	say chosen, the reader was gone after $i looks, $(($(sectors) - before)) sectors
	wait_for 30 from_part || { $B tail -n 25 "$($B ls -t $DATA/Bird/log/stock-root-content-*-kind1.log | $B head -n 1)" >/dev/ttyS0; end FAIL PSP did not start; }
	say PSP runs from its part
	$B sleep 2; press LEAVE; $B sleep 3; for pid in $(from_part); do $B kill -9 $pid; done
	wait_for 60 menu || end FAIL no menu after PSP
	$B sleep 3; wait_for 60 idle
	i=0; while mounted && ! $B umount $PART; do i=$((i + 1)); [ $i -lt 20 ] || end FAIL the part is held; $B usleep 100000; done
	$B mv $PACK $PACK.gone; press B; $B sleep 1; press UP; $B sleep 1; press DOWN; $B sleep 2
	mounted && end FAIL a deleted part was mounted
	$B mv $PACK.gone $PACK
	end OK ;;
esac
""".replace("press B;", f"press {base.B};").replace("press A;", f"press {base.A};").replace("press A\n", f"press {base.A}\n").replace(
    "press UP", f"press {UP}").replace("press DOWN", f"press {DOWN}").replace("press LEAVE", f"press {base.LEAVE}")
base.REPORT = REPORT


class Bench(base.Bench):
    def games(self, data):
        for folder, name in (("GB", "a.gb"), ("GBA", "a.gba"), ("PSP", "A.iso"), ("SNES", "a.sfc"), ("NDS", "a.nds")):
            base.put(data/f"ROMS/{folder}/{name}", bytes(64 << 10))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep", type=Path, metavar="DIR")
    parser.add_argument("--fill-qemu", default="qemu-system-aarch64")
    for name in ("qemu", "kernel", "busybox", "build", "storage"):
        parser.add_argument(name, type=lambda x: Path(x).resolve())
    options = parser.parse_args()
    failed = False
    with tempfile.TemporaryDirectory(prefix="emulator-ahead-") as temp:
        work = options.keep.resolve() if options.keep else Path(temp)
        work.mkdir(exist_ok=True)
        shutil.rmtree(work/"added", ignore_errors=True)
        bench = Bench(options, work)
        card = bench.copy("new", "ahead")
        for case in ("off", "on"):
            text = bench.start(case, card, case)
            told = re.findall(r"^CHECK \S+ ((?!OK|END|FAIL).*)$", text, re.M)
            try:
                base.fine(text)
                if case == "off":
                    need(number(r"read (\d+) sectors", text, "count") == 0, "the card was read for it")
                    need("asked 0" in text, "PID 1 was asked for it")
                else:
                    need(number(r"looked again (\d+) sectors", text, "count") == 0, "a second look read the card")
                    need(", 0 asked" in text, "a console passed quickly was read")
                    need("looked again 0 sectors, 0 times" in text, "a second look asked again")
                print(f"PASS {case}: {'; '.join(told)}", flush=True)
            except AssertionError as problem:
                print(f"FAIL {case}: {problem}; {'; '.join(told)}", *text.splitlines()[-60:], sep="\n", flush=True)
                failed = True
                break
    print("FAIL" if failed else "PASS")
    sys.exit(failed)


if __name__ == "__main__":
    main()
