#!/usr/bin/env python3
"""Complete starts of a build with PSP as a part, where somebody rests on consoles in the menu (bird-ahead).

usage: check-emulator-ahead.py [--keep DIR] [--fill-qemu Q] QEMU KERNEL BUSYBOX BUILD STORAGE

The arguments and the emulated board are those of check-first-press.py, which also
fills the card. Its presses go through the real menu, PID 1, bird-scope and bird-ready.

  off   the first start, without Bird/dev/emulator-ahead: resting on every console
        mounts nothing and reads nothing from the card
  on    with that file: consoles passed quickly are not read, resting on PSP mounts its
        part and reads its files, looking again reads nothing, and the menu goes on
        moving meanwhile. A PSP game chosen while its files are being read stops the
        reading. The part can then be let go, and once its file is deleted nothing
        mounts it again

One line PASS or FAIL for each, with the bytes the card gave. Times count instructions
of all four cores and say nothing about the handheld. PPSSPP itself can't run here.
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
DATA=/storage/bird-data SWITCH=$DATA/Bird/dev/emulator-ahead PART=/run/bird/packs/ppsspp
PACK=$(echo $DATA/Bird/runtime/*/packs/ppsspp.birdpack)
sectors() { set -- $($B cat /sys/block/mmcblk0/stat); echo $3; }
ahead() { $B grep -c "bird-ahead start" /run/bird/log/init; }
resting() { $B cat /run/bird/ahead 2>/dev/null; }
mounted() { $B grep -q " $PART " /proc/mounts; }
idle() { ! $B pidof bird-ready bird-scope >/dev/null; }
# quiet: until the card has given nothing for a second
quiet() { until s=$(sectors); $B sleep 1; [ "$s" = "$(sectors)" ]; do :; done; }
# open_consoles: from Home through Play to the list of consoles
open_consoles() {
	press A; $B sleep 1
	for try in 1 2 3; do press A; $B sleep 1; [ ! -e /run/bird/ahead ] || return 0; press B; $B sleep 1; press DOWN; $B sleep 1; done
	end FAIL no list of consoles
}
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
	say read $(($(sectors) - before)) sectors, asked $($B grep -c "bird-ahead skipped" /run/bird/log/init)
	mounted && end FAIL a part was mounted
	[ $(ahead) = 0 ] || end FAIL it ran without its file
	$B mkdir -p ${SWITCH%/*}; : >$SWITCH
	end OK ;;
on)
	# Which row PSP is on, by looking at every console once. Then a new menu, that asks again.
	n=0; until resting | $B grep -q /PSP/; do n=$((n + 1)); [ $n -lt 9 ] || end FAIL no PSP; press DOWN; $B sleep 1; done
	wait_for 60 idle; quiet
	say first look $(($(sectors) - before)) sectors, $(ahead) times, PSP is $n down
	mounted || end FAIL the part is not mounted
	before=$(sectors) times=$(ahead)
	for i in 1 2 3; do press UP; $B sleep 1; press DOWN; $B sleep 1; done
	press A; $B sleep 1; press B; $B sleep 1
	say looked again $(($(sectors) - before)) sectors, $(($(ahead) - times)) times
	$B umount $PART || end FAIL the part is held
	$B grep -q ppsspp.birdpack /sys/block/loop*/loop/backing_file && end FAIL its file is held
	# A game of another console and back: a new menu. Everything out of memory first.
	press UP; $B sleep 1; press A; $B sleep 1; press A
	wait_for 60 playing || say another console has no game to play
	$B sleep 2; press LEAVE; wait_for 60 menu || end FAIL no menu after the game
	$B sleep 4; press B; $B sleep 1; quiet
	echo 3 >/proc/sys/vm/drop_caches
	before=$(sectors) times=$(ahead)
	press DOWN
	wait_for 5 mounted || end FAIL not mounted for the new menu
	$B usleep 50000
	say moving; press UP; press DOWN
	press A; press A
	n=0; until [ ! -e /run/bird/ahead ]; do n=$((n + 1)); [ $n -lt 500 ] || end FAIL PSP was not chosen; $B usleep 10000; done
	n=0; until idle || [ $n = 100 ]; do n=$((n + 1)); $B usleep 2000; done
	say chosen, reading ended after $n looks, $(($(sectors) - before)) sectors
	wait_for 60 menu || end FAIL no menu after PSP
	$B sleep 3; wait_for 60 idle
	n=0; while mounted && ! $B umount $PART; do n=$((n + 1)); [ $n -lt 20 ] || end FAIL the part is held; $B usleep 100000; done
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
                else:
                    need(number(r"looked again (\d+) sectors", text, "count") == 0, "a second look read the card")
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
