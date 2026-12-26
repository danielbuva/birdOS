#!/usr/bin/env python3
"""A signed build whose big emulators are parts, on the emulated handheld (docs/CHOICES.md).

    check-parts-guest.py [--keep DIR] [--probe FILE] QEMU KERNEL BUSYBOX BUILD STORAGE

The arguments and the emulated card are those of check-first-press.py;
parts-guest-docker.sh runs it in a container. The card has every part of the build and
three games: Game Boy (its core is in SYSTEM), PSP and arcade (each a part).

  menu   the first start, up to the menu and the list of games
  all    the PSP game was played last: its part is attached at the start and no other, no
         service failed, and PPSSPP finds every library it needs. The Game Boy game runs and
         ends, then the arcade game, which attaches its part. Then handheld.py deletes the
         PSP part, as Settings > Applications does: file and mount are gone, and the PSP game
         says that it is not on this card
  gone   the next start of that card: menu, no part attached, no service failed, the PSP
         game still says so, the Game Boy game runs with its save
  lost   the arcade part's file is gone though nobody deleted it: the same for that game

RetroArch's program is a stand-in that counts how often its game was played, and the
board has no GPU: no core and no PSP game runs here. PROBE is check-ppsspp, which
system-multilib-test builds; with it PPSSPP's own code reads its texts from the attached
part. One line PASS or FAIL for each. Exit status 1 if one failed.
"""
import argparse
import importlib.util
from pathlib import Path
import re
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("first_press", HERE/"check-first-press.py")
fp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fp)
need = fp.need

GAMES = {"GB": f"GB/{fp.GAME}.gb", "PSP": "PSP/Pocket.iso", "ARCADE": "CPS1/Big.zip"}

REPORT = fp.REPORT[:fp.REPORT.index("wait_for 90 has")] + r"""
UP=544 DOWN=545 A=305 BACK=304 LEAVE=314+315 DATA=/storage/bird-data
RELEASE=$($B sed 's/.*bird_release=\([^ ]*\).*/\1/' /proc/cmdline)
PACKS=$DATA/Bird/runtime/$RELEASE/packs
mounted() { say MOUNTED "$1" $($B sed -n 's|.* /run/bird/packs/\([^ ]*\) .*|\1|p' /proc/mounts | $B sort -u); }
no_failure() { bad=$(/usr/bin/systemctl list-units --failed 2>&1); [ -z "$bad" ] || end FAIL a service failed: $bad; }
row() { # NUMBER of the game in Recent, from 0
	for k in $BACK $BACK $UP $UP $UP $A; do press $k; $B sleep 1; done
	n=$1; while [ $n -gt 0 ]; do n=$((n - 1)); press $DOWN; $B sleep 1; done
}
screen() { $B grep -qa part-missing /proc/[0-9]*/cmdline 2>/dev/null; }
play() { # WHAT
	press $A; wait_for 60 playing || end FAIL "$1" did not start; $B sleep 2; mounted "$1"
	press $LEAVE; wait_for 60 over || end FAIL "$1" stayed; wait_for 60 menu || end FAIL no menu after "$1"; $B sleep 4
}
refused() {
	press $A; wait_for 60 screen || end FAIL no word about the emulator that is not there
	$B sleep 1; say REFUSED; press $BACK; $B sleep 2; ! screen || end FAIL the word stayed on the screen
	! playing || end FAIL the game started without its emulator
	wait_for 60 menu || end FAIL no menu after the word; $B sleep 3
}
last() { for g in "$@"; do echo "/storage/roms/$g"; done >$DATA/Bird/state/recent.txt; }    # newest last
wait_for 90 has 'bird adopted persistent initramfs launcher\|bird accepted completed initramfs action' $LOG || end FAIL no shell took over
wait_for 60 [ -e /run/bird/application-contract-ready ] || end FAIL applications never ready
case $CASE in
menu)
	wait_for 120 [ -s $DATA/Bird/state/library.catalog ] || end FAIL no list of games
	last ARCADE GB PSP ;;
all)
	$B sleep 5; mounted start; no_failure
	missing=$(LD_TRACE_LOADED_OBJECTS=1 /usr/bin/ppsspp 2>&1); [ $? = 0 ] || end FAIL PPSSPP does not load: $missing
	case $missing in *"not found"*) end FAIL PPSSPP lacks a library: $missing ;; esac
	if [ -e $D/probe ]; then
		$D/probe en_US en_US Settings >$D/said 2>&1 && $D/probe birdOS_missing "" Settings >$D/said 2>&1 ||
			end FAIL the PPSSPP check: $($B tail -n 1 $D/said)
		say PROBE
	fi
	row 1; play small
	row 2; play arcade
	python3 -B /flash/bird-releases/$RELEASE/update/handheld.py part delete ppsspp >$D/part 2>&1 ||
		end FAIL not deleted: $($B tail -n 1 $D/part)
	[ ! -e $PACKS/ppsspp.birdpack ] || end FAIL the deleted file stayed
	mounted deleted
	row 2; refused
	last GB PSP ;;
gone)
	$B sleep 5; mounted start; no_failure
	[ ! -e $PACKS/ppsspp.birdpack ] || end FAIL the deleted emulator came back
	row 0; refused
	row 1; play small
	last GB ARCADE; $B rm $PACKS/arcade.birdpack ;;
lost)
	$B sleep 5; mounted start; no_failure
	row 0; refused
	row 1; play small ;;
esac
menu || end FAIL no menu
[ $($B pidof bird-launcher | $B wc -w) = 1 ] || end FAIL more than one menu
end OK
"""
for name, path in GAMES.items():
    REPORT = re.sub(rf"^(\s*last .*)\b{name}\b", rf"\1{path}", REPORT, flags=re.M)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep", type=Path, metavar="DIR", help="work there, and leave the cards and consoles")
    parser.add_argument("--probe", type=lambda x: Path(x).resolve(), help="check-ppsspp of system-multilib-test")
    parser.add_argument("--fill-qemu", default="qemu-system-aarch64", help="a QEMU with the virt machine, if QEMU has none")
    for name in ("qemu", "kernel", "busybox", "build", "storage"):
        parser.add_argument(name, type=lambda x: Path(x).resolve())
    options = parser.parse_args()
    for part in ("ppsspp", "arcade"):
        if not (options.build/f"runtime/packs/{part}.birdpack").is_file():
            sys.exit(f"this build has no part {part}")
    fp.Bench.more = {f"ROMS/{path}": bytes(32 << 10) for path in GAMES.values()}
    failed = []

    with tempfile.TemporaryDirectory(prefix="parts-") as temp:
        work = options.keep.resolve() if options.keep else Path(temp)
        work.mkdir(exist_ok=True)
        shutil.rmtree(work/"added", ignore_errors=True)
        bench = fp.Bench(options, work)
        fp.put(work/"added/check/report", REPORT)
        if options.probe:
            fp.put(work/"added/check/probe", options.probe.read_bytes(), 0o755)
            last = fp.LAST.replace("/check/case ", "/check/case /check/probe ")
            need(last != fp.LAST, "no place for the probe")
            fp.put(work/"added/opt/bird/bird-hand-over", last, 0o755)

        def parts(text, when, wanted):
            found = re.search(rf"^CHECK \S+ MOUNTED {when}\b(.*)$", text, re.M)
            need(found, f"nothing said about the parts at: {when}")
            need(found[1].split() == wanted, f"parts at {when}: {found[1].split()}, not {wanted}")

        def small(text, count):
            got = fp.played(text)
            need(got == [count], f"the Game Boy game started with the saves {got}, not {[count]}")

        def refused(text):
            need(re.search(r"^CHECK \S+ REFUSED$", text, re.M), "the game without its emulator said nothing")

        def menu(text):
            return "a menu and a list of games"

        def everything(text):
            parts(text, "start", ["ppsspp"])
            parts(text, "small", ["ppsspp"])
            parts(text, "arcade", ["arcade", "ppsspp"])
            parts(text, "deleted", ["arcade"])
            small(text, fp.SAVED)
            refused(text)
            need(not options.probe or re.search(r"^CHECK \S+ PROBE$", text, re.M), "PPSSPP's check did not run")
            return "only PSP attached, both games ran, PSP deleted and its game says so" + \
                   ("" if options.probe else ", without PPSSPP's own check")

        def next_start(text, count):
            parts(text, "start", [])
            small(text, count)
            refused(text)
            return "menu, the game without its emulator says so, the Game Boy game ran with its save"

        bench.copy("new", "parts")
        for name, check in (("menu", menu), ("all", everything),
                            ("gone", lambda text: next_start(text, fp.SAVED+1)),
                            ("lost", lambda text: next_start(text, fp.SAVED+2))):
            text = bench.start(name, work/"card-parts", name)
            try:
                fp.fine(text)
                print(f"PASS {name}: {check(text)}", flush=True)
            except AssertionError as problem:
                failed.append(name)
                print(f"FAIL {name}: {problem}", flush=True)
                print(f"--- the end of {name}.console", *text.splitlines()[-40:], sep="\n", flush=True)
                break    # The next start needs this one's card.
    print("FAIL" if failed else "PASS")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
