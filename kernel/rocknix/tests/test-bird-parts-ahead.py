#!/usr/bin/env python3
"""The mount after apps are ready (bird-run.h): only the part of the game played
last. Parts that are not on the card say they are absent. One game has a chosen
emulator, whose part is on the card and not mounted: it is the one asked for, and
the menu finds a file to offer."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]

if sys.platform != "linux":
    print("SKIP: the parts helper needs Linux mount headers and libsystemd")
    sys.exit(77)

with tempfile.TemporaryDirectory() as temporary:
    tmp = Path(temporary)
    run, data, system = tmp/"run", tmp/"data", tmp/"system"
    roms = data/"ROMS"
    for folder in (run, data/"Bird/state", data/"Bird/players/ann", data/"Bird/runtime",
                   system/"usr/bin", system/"usr/lib/libretro"):
        folder.mkdir(parents=True)
    (tmp/"cmdline").write_text("quiet bird_release=v0.1.0-alpha.1-i1234567\n")
    scope = tmp/"bird-scope"
    defines = dict(BIRD_RUN=run, DATA=data, PART_DATA=data, PROVIDERS=f"{system}/usr/lib/libretro/", ROMS=f"{roms}/", PART_SYSTEM=system, PART_CMDLINE=tmp/"cmdline", DSPERATE=system/"usr/bin/dsperate",
                   BIRD_READY=tmp/"bird-ready")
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

    for core in ("gambatte", "snes9x", "nestopia", "mgba", "stella", "prosystem"):
        link(f"core-{core}", f"usr/lib/libretro/{core}_libretro.so")
    link("ds", "usr/bin/drastic-part")
    link("dsperate", "usr/bin/dsperate")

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

    # Only what was played last, whatever else was played or is on the card.
    (data/"Bird/library").mkdir()
    (data/"Bird/library/inventory.tsv").write_text(
        f"PLAY\tx\tX\tROMS/A7800/one.a78\tRETROARCH\tx\n")
    played = ["A2600/a.a26", "SNES/a.sfc", "GB/b.gb"]
    assert attached(played) == ["core-gambatte"]
    assert attached(["GB/a.gb", "SNES/a.sfc"]) == ["core-snes9x"]
    assert attached(["SNES/a.sfc"], player="ann") == ["core-snes9x"]
    assert attached([]) == []
    # A line that is no game is passed over.
    (data/"Bird/state/recent.txt").write_text(f"{roms}/GB/a.gb\n\napp:clock\n\n")
    out = subprocess.run([scope, "parts"], capture_output=True, text=True, timeout=20)
    assert re.findall(r"name=(\S+)", out.stdout) == ["core-gambatte"], out.stdout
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
    # Deleting a part has to clear those empty files first (handheld.py let_go).
    sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
    import handheld
    card = handheld.Card.__new__(handheld.Card)
    card.parts, card.loops, card.running = run/"packs", tmp/"no-loops", "v0.1.0-alpha.1-i1234567"
    # A service's own copy of the mounts still holds the part's file: not yet.
    held = card.loops/"loop7/loop/backing_file"
    held.parent.mkdir(parents=True)
    held.write_text(f"/run/bird-data/Bird/runtime/{card.running}/packs/core-mgba.birdpack\n")
    assert not card.let_go("core-mgba")
    held.unlink()
    assert card.let_go("core-mgba") and not (run/"packs/core-mgba").exists()
    # Anything with bytes in it is not ours to remove.
    (run/"packs/other/usr").mkdir(parents=True)
    (run/"packs/other/usr/file").write_text("x")
    assert not card.let_go("other") and (run/"packs/other/usr/file").exists()
    # Nor anything that is on another filesystem, which only a mount puts there.
    deeper = run/"packs/mounted/usr/elsewhere"
    deeper.mkdir(parents=True)
    (deeper/"empty").write_text("")
    real = os.lstat

    def another_device(path, *a, **k):
        info = list(real(path, *a, **k))
        if str(path).startswith(str(deeper)):
            info[2] += 1    # st_dev
        return os.stat_result(info)

    os.lstat = another_device
    try:
        assert not card.let_go("mounted") and (deeper/"empty").exists()
    finally:
        os.lstat = real
    # Without the part's file the choice is not taken.
    (packs/"core-mgba.birdpack").unlink()
    assert attached(["GB/a.gb"]) == ["core-gambatte"]
    # DSperate is a part people add. Without it a DS game is DraStic's; with it and no
    # DraStic of one's own it is DSperate's; with both, DraStic's unless chosen.
    def ds():
        out = subprocess.run([scope, "parts"], capture_output=True, text=True, timeout=20)
        said = re.findall(r"Bird part not attached name=(\S+)", out.stdout)
        return said, (system/"usr/bin/dsperate").exists()

    (data/"Bird/state/recent.txt").write_text(f"{roms}/NDS/a.nds\n")
    (data/"Bird/state/play-choices").write_text("system:NDS\tdsperate\t-\n")
    assert ds() == ([], False), ds()    # "ds" is no part in this tree
    (packs/"dsperate.birdpack").write_text("x")
    (data/"DraStic").mkdir()
    assert ds() == (["dsperate"], True), ds()
    (data/"Bird/state/play-choices").write_text("")
    assert "dsperate" not in ds()[0], ds()
    (data/"DraStic").rmdir()
    assert ds() == (["dsperate"], True), ds()
    (packs/"dsperate.birdpack").unlink()
    (run/"packs/dsperate").rename(tmp/"gone")
    # A console somebody rests on in the menu (launcher/bird-ahead.h): its part, then
    # bird-ready reads its files. A part that is not there, or a wish that is gone, ends it.
    (tmp/"bird-ready").write_text('#!/bin/sh\necho "read $*"\n')
    (tmp/"bird-ready").chmod(0o755)
    wish = run/"ahead"

    def ahead(game):
        wish.unlink(missing_ok=True)
        if game:
            wish.write_text(game)
        out = subprocess.run([scope, "ahead"], capture_output=True, text=True, timeout=20)
        assert out.returncode == 0, out.stderr
        return out.stdout.splitlines()

    (data/"Bird/state/play-choices").unlink()
    assert ahead(f"{roms}/N64/a.z64") == ["read ahead N64"], ahead(f"{roms}/N64/a.z64")
    assert ahead(f"{roms}/GB/a.gb") == ["Bird part not attached name=core-gambatte reason=absent"]
    assert ahead(None) == ahead("") == ahead(f"{roms}/a.gb") == ahead("/elsewhere/GB/a.gb") == []
    (packs/"core-gambatte.birdpack").write_text("x")
    assert ahead(f"{roms}/GB/a.gb") == ["Bird part not attached name=core-gambatte reason=damaged"]
    # Mounted already, and a chosen emulator is read in place of the usual one.
    for core in ("gambatte", "mgba"):
        (run/f"packs/core-{core}").mkdir(exist_ok=True)
        (run/f"packs/core-{core}/pack.tsv").write_text(
            f"birdpack\t1\nid\tcore-{core}\nrelease\tv0.1.0-alpha.1-i1234567\n")
    assert ahead(f"{roms}/GB/a.gb") == ["read ahead GB"]
    (packs/"core-mgba.birdpack").write_text("x")
    (data/"Bird/state/play-choices").write_text("system:GB\tmgba\t-\n")
    assert ahead(f"{roms}/GB/a.gb") == [f"read ahead GB {system}/usr/lib/libretro/mgba_libretro.so"]
    # Resting on the game itself hands its file on too, after the emulator's.
    assert ahead(f"{roms}/GB/a.gb\ngame") == [f"read ahead GB {system}/usr/lib/libretro/mgba_libretro.so {roms}/GB/a.gb"]
    (data/"Bird/state/play-choices").unlink()
    assert ahead(f"{roms}/GB/a.gb\ngame") == [f"read ahead GB - {roms}/GB/a.gb"]
print("PASS: after apps are ready only the last game's part is mounted, and the one a person rests on")
