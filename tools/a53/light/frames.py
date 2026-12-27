#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Count every call to retro_run in qemu-user, including the first."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

SYSTEMS = {"gb": "gambatte", "gba": "mgba", "nes": "nestopia", "snes": "snes9x",
           "md": "genesis_plus_gx", "pce": "beetle_pce_fast"}

# Use the ordinary options and identical button sequence for every cartridge.
# The accuracy suite has its own options and checks the reference palette too.
EXTRA = {
    "gb": "stereo.gb",
    "gba": "switch.gba tiles.gba waits.gba work.gba game.gba",
    "nes": "sprites.nes",
    "snes": "voices.sfc math.sfc add.sfc second.sfc",
    "md": "layers.md envelopes.md",
    "pce": "layers.pce noise.pce banks.pce registers.pce modulation.pce",
}
TESTS = {
    "gb": "dmg-acid2.gb cgb-acid2.gbc daa.gb reg_f.gb tima_reload.gb blocking_bgpi_increase.gb",
    "gba": "arm.gba thumb.gba memory.gba sram.gba",
    "nes": "mmc5_multiplier_check.nes holy-mmc1.nes",
    "snes": "cputest-full.sfc cputest-basic.sfc spctest.sfc",
    "md": "m68k_opcode_sizes.bin md-pad.bin",
    "pce": "pce-pad.pce",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def programs(system, games, extra, assets):
    yield games / ("Frame." + ("sfc" if system == "snes" else system))
    for folder, names in ((extra, EXTRA), (assets, TESTS)):
        for name in names[system].split():
            yield folder / name


def counts(data, frames):
    if len(data) != 32 * frames:
        raise ValueError(f"Expected two marks per frame, found {len(data)} bytes")
    previous = 0
    result = []
    for i, (a, start, lo, b, end, hi) in enumerate(struct.iter_unpack("<IIQIIQ", data)):
        if (a, b, start, end) != (1, 2, i, i) or not previous < lo < hi:
            raise ValueError(f"Bad marks at frame {i + 1}")
        result.append(hi - lo)
        previous = hi
    return result


def measure(a, system, library, rom, tools):
    directory = a.out / rom.name
    directory.mkdir()
    command = [a.qemu.resolve(), "-cpu", "cortex-a53", "-plugin", f"{a.plugin.resolve()},out=marks",
               a.play.resolve(), library.resolve(), rom.resolve(), "each", str(a.frames)]
    run = subprocess.run(command, cwd=directory, text=True, capture_output=True, timeout=1200)
    (directory / "stderr").write_text(run.stderr)
    if run.returncode:
        raise RuntimeError(f"{rom.name} exited {run.returncode}\n{run.stderr[-1500:]}")
    series = counts((directory / "marks").read_bytes(), a.frames)
    output, = re.findall(r"^\d+ frames, \d+ pixels, \d+ stereo pairs$", run.stdout, re.M)
    if not output.startswith(f"{a.frames} frames, "):
        raise ValueError(f"{rom.name} reported a different frame count")
    peak = max(series)
    row = dict(system=system, rom=rom.name, frames=len(series), total=sum(series),
               mean=round(sum(series) / len(series), 2), maximum=peak, frame=series.index(peak) + 1,
               output=output,
               sha256=dict(tools, rom=digest(rom), core=digest(library)))
    if a.before:
        other = json.loads((a.before / rom.name / "result.json").read_text())
        for key in ("system", "rom", "frames", "output"):
            if row[key] != other[key]:
                raise ValueError(f"{rom.name} differs in {key}")
        for key in (*tools, "rom"):
            if row["sha256"][key] != other["sha256"][key]:
                raise ValueError(f"{rom.name} differs in {key} hash")
        if row["sha256"]["core"] == other["sha256"]["core"]:
            raise ValueError(f"{rom.name} compared the same library twice")
    (directory / "result.json").write_text(json.dumps(row, indent=2) + "\n")
    print(f"{rom.name}  mean {row['mean']:,.0f}  max {peak:,} on frame {row['frame']}", flush=True)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("qemu", "plugin", "play", "libraries", "games", "extra", "assets", "out"):
        p.add_argument(arg, type=Path)
    p.add_argument("--frames", type=int, default=3600)
    p.add_argument("--system", action="append", choices=SYSTEMS)
    p.add_argument("--program", action="append", help="count only this file name, repeat as needed")
    p.add_argument("--before", type=Path)
    a = p.parse_args()
    if not 1 <= a.frames <= 1000000:
        p.error("Choose 1 to 1000000 frames")
    a.out.mkdir()
    tools = {key: digest(getattr(a, key)) for key in ("qemu", "plugin", "play")}
    results = []
    for system in a.system or SYSTEMS:
        library = a.libraries / (SYSTEMS[system] + "_libretro.so")
        for game in programs(system, a.games, a.extra, a.assets):
            if a.program and game.name not in a.program:
                continue
            results.append(measure(a, system, library, game, tools))
    if a.program and {row["rom"] for row in results} != set(a.program):
        p.error("Unknown program for the requested systems")
    (a.out / "results.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
