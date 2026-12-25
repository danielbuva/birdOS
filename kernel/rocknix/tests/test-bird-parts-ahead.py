#!/usr/bin/env python3
"""The mounts after apps are ready (bird-run.h): which parts, in what order, and
that a game stops them. Parts that are not on the card say they are absent. One
game has a chosen emulator, whose part is on the card and not mounted: it is the
one asked for, and the menu finds a file to offer."""
import fcntl
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]

with tempfile.TemporaryDirectory() as temporary:
    tmp = Path(temporary)
    run, data, system = tmp/"run", tmp/"data", tmp/"system"
    roms = data/"ROMS"
    for folder in (run, data/"Bird/state", data/"Bird/players/ann", data/"Bird/runtime",
                   system/"usr/bin", system/"usr/lib/libretro"):
        folder.mkdir(parents=True)
    (tmp/"cmdline").write_text("quiet bird_release=v0.1.0-alpha.1-i1234567\n")
    scope = tmp/"bird-scope"
    defines = dict(BIRD_RUN=run, DATA=data, PART_DATA=data, PROVIDERS=f"{system}/usr/lib/libretro/", ROMS=f"{roms}/", PART_SYSTEM=system, PART_CMDLINE=tmp/"cmdline")
    for name, others in (("content-tuples.h", []), ("content-others.h", ["others"])):
        table = subprocess.run(["bash", ROOT/"tools/system/content-tuples.sh",
                                ROOT/"kernel/rocknix/stock-root/run-content.sh", *others],
                               check=True, capture_output=True, text=True).stdout
        (tmp/name).write_text(table)
    subprocess.run([os.environ.get("CC", "cc"), "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                    *(f'-D{k}="{v}"' for k, v in defines.items()), f"-I{tmp}", "-o", scope,
                    ROOT/"tools/system/bird-scope.c", "-lsystemd"], check=True)

    def link(name, path):
        (system/path).symlink_to(f"{run}/packs/{name}/{path}")

    link("retroarch", "usr/bin/retroarch")
    for core in ("gambatte", "snes9x", "nestopia", "mgba", "stella", "prosystem"):
        link(f"core-{core}", f"usr/lib/libretro/{core}_libretro.so")
    link("ds", "usr/bin/drastic-part")

    def attached(recent, player=None):
        (run/"player").unlink(missing_ok=True)
        where = data/"Bird/state/recent.txt"
        if player:
            (run/"player").write_text(player + "\n")
            where = data/f"Bird/players/{player}/recent.txt"
        where.write_text("".join(f"{roms}/{game}\n" for game in recent))
        out = subprocess.run([scope, "parts"], capture_output=True, text=True, timeout=20)
        assert out.returncode == 0, out.stderr
        return re.findall(r"Bird part not attached name=(\S+) reason=absent", out.stdout)

    # What was played comes first, newest first, each part once.
    played = ["A2600/a.a26", "FC/a.nes", "SNES/a.sfc", "GB/a.gb", "GBA/a.gba", "GB/b.gb"]
    assert attached(played) == ["retroarch", "core-gambatte", "core-mgba", "core-snes9x",
                                "core-nestopia", "core-stella"]
    # Then every other system that has games, as the library lists them.
    (data/"Bird/library").mkdir()
    (data/"Bird/library/inventory.tsv").write_text(
        "section\tcategory\tdisplay_name\trelative_path\n" + "".join(
            f"PLAY\tx\tX\tROMS/{game}\tRETROARCH\tx\n"
            for game in ("A7800/one.a78", "A7800/two.a78", "GB/a.gb", "SNES/a.sfc")) +
        "LISTEN\tx\tX\tMEDIA/LISTEN/a.flac\n")
    assert attached(["SNES/a.sfc"]) == ["retroarch", "core-snes9x", "core-prosystem", "core-gambatte"]
    assert attached(["GB/a.gb"], player="ann")[:2] == ["retroarch", "core-gambatte"]
    assert attached([]) == ["retroarch", "core-prosystem", "core-gambatte", "core-snes9x"]
    # A game holds the lock, shared: nothing is mounted beside it.
    (run/"packs").mkdir(exist_ok=True)
    with open(run/"packs/.game", "a") as game:
        fcntl.flock(game, fcntl.LOCK_SH)
        assert attached(["SNES/a.sfc"]) == []
    assert attached(["SNES/a.sfc"]) != []
    # mGBA chosen for Game Boy, its part on the card, nothing mounted.
    (data/"Bird/state/save-profile").write_text("bird-saves-v1\n")
    (data/"Bird/state/play-choices").write_text("system:GB\tmgba\t-\n")
    mgba = run/"packs/core-mgba/usr/lib/libretro/mgba_libretro.so"
    assert not mgba.exists()
    packs = data/"Bird/runtime/v0.1.0-alpha.1-i1234567/packs"
    packs.mkdir(parents=True)
    (packs/"core-mgba.birdpack").write_text("x")
    out = subprocess.run([scope, "parts"], capture_output=True, text=True, timeout=20)
    said = re.findall(r"Bird part not attached name=(\S+) reason=(\S+)", out.stdout)
    assert ("core-mgba", "damaged") in said and "core-gambatte" not in dict(said), out.stdout
    # The menu opens the library through its link to offer it; the others have no part.
    assert mgba.exists() and mgba.stat().st_size == 0 and (system/"usr/lib/libretro/mgba_libretro.so").exists()
    assert not (system/"usr/lib/libretro/gambatte_libretro.so").exists()
    # Without the part's file the choice is not taken.
    (packs/"core-mgba.birdpack").unlink()
    assert "core-mgba" not in attached(["GB/a.gb"]) and "core-gambatte" in attached(["GB/a.gb"])
print("PASS: the systems with games are mounted after apps are ready, and a game stops it")
