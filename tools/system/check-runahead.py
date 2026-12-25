#!/usr/bin/env python3
"""Does a core play the same after save, run, restore, run? Offline lab only.

    check-runahead.py [options] CORE.so... -- PROBE...

cores.sh runs it on every core in bird-exact.patch. PROBE is the command that runs
check-runahead.c, linked with -rdynamic, for example `qemu-aarch64 ./probe`.
Each core plays its authored cartridge (tools/a53/frame_roms.py) twice, once plainly
and once with a state saved and restored around the frames, with the same buttons. The
bytes of every picture, sample, battery and RAM are compared, and those of a whole
state every few frames. The ways to restore are

    restore   save, run, restore, run the same frame again
    ahead     RetroArch's run-ahead: one hidden frame, save, one shown, restore
    preempt   RetroArch's preemptive frames: go back one frame when a button changes

A difference that CORES doesn't list fails the check. So does a listed core that has
become exact in all of them, because then its row is out of date.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

# The lab's games sit beside this recipe in the repository and in /tools in the container.
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "a53"), "/tools/a53"]
import frame_roms

KINDS = ("video", "audio", "battery", "ram", "state")
MODES = ("restore", "ahead", "preempt")
# Cartridge, the console's own buttons, and what differs at the pinned commits. The
# cores' turbo buttons are left out: they count frames outside the state.
CORES = {
    "nestopia": ("nes", 0x1fd, ()),
    "snes9x": ("snes", 0xfff, ()),
    "gambatte": ("gb", 0x1fd, ()),
    "mednafen_pce_fast": ("pce", 0x1fd, ()),
    "gearsystem": ("sms", 0x1fd, ()),
    "mgba": ("gba", 0xdfd, ("audio", "battery", "state")),
    "genesis_plus_gx": ("md", 0xfff, ("battery",)),
}
# The same with a repair that has a switch in cores.sh, for --mended. A row moves up
# to CORES when its switch goes on for good.
MENDED = {
    "mgba": ("gba", 0xdfd, ("battery",)),     # mgba_rest
}


def name_of(path):
    name = path.name.split("_libretro")[0].removesuffix(".so")
    return {"beetle_pce_fast": "mednafen_pce_fast"}.get(name, name)


def play(args, core, mode, rom):
    # Some cores write next to the game or into the current folder.
    keys = args.keys if args.keys is not None else args.table[name_of(core)][1]
    with tempfile.TemporaryDirectory(prefix="bird-runahead.") as folder:
        game = Path(folder) / ("game" + rom.suffix)
        game.write_bytes(rom.read_bytes())
        p = subprocess.run([*args.probe, core, game, mode, str(args.frames), str(args.seed),
                            str(int(not args.slow)), str(args.state_every), str(args.warm), hex(keys)],
                           cwd=folder, capture_output=True, timeout=args.timeout)
    lines = p.stdout.decode(errors="replace").splitlines()
    try:
        got = json.loads(lines[-1])
    except (IndexError, ValueError):
        got = None
    if p.returncode or not got:
        raise SystemExit(f"{name_of(core)} {mode}: the probe stopped with {p.returncode}\n"
                         + p.stderr.decode(errors="replace")[-1000:])
    return dict(got, core=name_of(core), mode=mode)


def describe(row):
    if not row["bytes"]:
        return "none"
    if not row["different"]:
        return "exact"
    return "frame {frame} byte {offset}: {plain}, not {got}".format(**row)


def problems(row, known):
    """What is wrong with one result, in words."""
    out = []
    # A game that shows, plays or asks nothing would make every core look exact.
    if min(row["pictures"], row["sounds"], row["changes"]) < row["frames"] // 20:
        out.append("the game hardly moved")
    out += [f"{kind} differs, {describe(row[kind])}" for kind in KINDS
            if row[kind]["different"] and kind not in known]
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--" not in argv:
        argv = [*argv, "--"]
    cut = argv.index("--")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cores", nargs="+", type=lambda s: Path(s).resolve())
    p.add_argument("--rom", type=Path, help="another game, for one core")
    p.add_argument("--mode", action="append", choices=("plain", *MODES))
    p.add_argument("--frames", type=int, default=2000)
    p.add_argument("--warm", type=int, default=90, help="plain frames first")
    p.add_argument("--state-every", type=int, default=20)
    p.add_argument("--seed", type=int, default=7, help="of the buttons")
    p.add_argument("--keys", type=lambda s: int(s, 0), help="mask of libretro pad buttons")
    p.add_argument("--mended", action="store_true", help="the core has the repair that cores.sh has a switch for")
    p.add_argument("--slow", action="store_true", help="ordinary states, not fast ones")
    p.add_argument("--jobs", type=int, default=os.cpu_count())
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--json", action="store_true", help="one line per run")
    args = p.parse_args(argv[:cut])
    args.probe = argv[cut + 1:]
    if not args.probe:
        p.error("the probe command goes after --")
    args.table = {**CORES, **MENDED} if args.mended else CORES
    unknown = [c.name for c in args.cores if name_of(c) not in args.table]
    if unknown and not (args.rom and args.keys is not None):
        p.error(f"{', '.join(unknown)}: give --rom and --keys")
    if args.rom and len(args.cores) > 1:
        p.error("--rom goes with one core")
    modes = args.mode or MODES
    failed = 0
    with tempfile.TemporaryDirectory(prefix="bird-roms.") as folder, ThreadPoolExecutor(args.jobs) as pool:
        roms = frame_roms.write(folder)
        jobs = [(core, mode, args.rom or roms[args.table[name_of(core)][0]]) for core in args.cores for mode in modes]
        rows = list(pool.map(lambda job: play(args, *job), jobs))
    for row in rows:
        known = () if args.rom or row["mode"] == "plain" else args.table[row["core"]][2]
        wrong = problems(row, known)
        failed += bool(wrong)
        if args.json:
            print(json.dumps(row, separators=(",", ":")))
            continue
        print(f"{row['core']} {row['mode']}, {row['frames']} frames, {row['changes']} button changes")
        for kind in KINDS:
            print(f"  {kind:8}{describe(row[kind])}, {row[kind]['different']} of {row[kind]['compared']} compared")
        for text in wrong:
            print(f"  FAIL {text}")
    if not args.rom and not args.mode:
        for core in dict.fromkeys(row["core"] for row in rows):
            seen = {kind for row in rows if row["core"] == core for kind in KINDS if row[kind]["different"]}
            if stale := set(args.table[core][2]) - seen:
                failed += 1
                print(f"FAIL {core}: {', '.join(sorted(stale))} is exact now, update CORES", file=sys.stderr)
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
