#!/usr/bin/env python3
"""Trusted tiny core sources: lock order, patch order, and recipe edits."""
import difflib
import hashlib
import io
import re
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CHECKER = ROOT / "tools/cloud/check-recipe.py"
check = runpy.run_path(str(CHECKER))
stage_vendor, stage_core = check["stage_core_vendor"], check["stage_core"]
core_selection, private_source_env = check["core_selection"], check["private_source_env"]

for tool in ("tar", "patch", "sed", "sha256sum"):
    if not shutil.which(tool):
        print(f"SKIP: needs {tool}")
        sys.exit(77)
    version = subprocess.run([tool, "--version"], text=True, capture_output=True)
    if version.returncode or "GNU" not in version.stdout:
        print(f"SKIP: needs GNU {tool}")
        sys.exit(77)


def diff(name, old, new):
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        fromfile="a/" + name, tofile="b/" + name))


def archive(path, files):
    with tarfile.open(path, "w:gz") as tar:
        for name, data in files.items():
            if isinstance(data, str):
                data = data.encode()
            member = tarfile.TarInfo("fixture/" + name)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))


lock = [line.split() for line in (ROOT / "tools/system/cores.lock").read_text().splitlines()]
root_order = [owner for _, owner, _, slot, _, _ in lock if slot == "."]
order, required = core_selection(None)
assert order == root_order
expected = ["patches.tgz"]
for core in root_order:
    expected += ["core/" + owner + ("" if slot == "." else "-" + slot.rsplit("/", 1)[-1]) + ".tgz"
                 for _, owner, _, slot, _, _ in lock if owner == core]
assert [row["file"] for row in required] == expected
for invalid in (["no_such_core"], [root_order[0], root_order[0]]):
    try:
        core_selection(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted invalid core selection")

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    inputs, recipe, vendor = [root / name for name in ("inputs", "recipe", "vendor")]
    for folder in (inputs / "core", recipe, vendor):
        folder.mkdir(parents=True)
    for name in ("cores.sh",):
        shutil.copyfile(ROOT / "tools/system" / name, recipe / name)

    rows = []

    def core_archive(owner, package, slot, files, revision):
        name = owner + ("" if slot == "." else "-" + slot.rsplit("/", 1)[-1]) + ".tgz"
        path = inputs / "core" / name
        archive(path, files)
        rows.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()} {owner} {package} {slot} fixture/repo {revision}")

    revision = "a" * 40
    base = "begin\nboard=H700\nstage=root\nend\n"
    generic = base.replace("stage=root", "stage=generic")
    arm = generic.replace("stage=generic", "stage=aarch64")
    core_archive("picodrive", "picodrive-lr", ".",
                 {"notes.txt": base, "pico/a/version": "root\n",
                  "pico/a/deeper/version": "root nested\n"}, revision)
    core_archive("picodrive", "picodrive-lr", "pico/a",
                 {"version": "outer slot\n", "deeper/version": "outer nested\n"}, "b" * 40)
    core_archive("picodrive", "picodrive-lr", "pico/a/deeper",
                 {"version": "inner slot\n"}, "c" * 40)

    pcsx = ('   {\n      "pcsx_rearmed_gpu_thread_rendering",\n'
            '      "disabled",\n   },\n   {\n      "unrelated",\n      "disabled",\n   },\n')
    core_archive("pcsx_rearmed", "pcsx_rearmed-lr", ".",
                 {"frontend/libretro_core_options.h": pcsx, "libpcsxcore/misc.c": "stage=raw\n"}, revision)
    threaded = pcsx.replace('"disabled"', '"enabled"', 1)
    (recipe / "pcsx-options.patch").write_text(diff("frontend/libretro_core_options.h", pcsx, threaded))
    (recipe / "pcsx-still.patch").write_text(diff("libpcsxcore/misc.c", "stage=raw\n", "stage=still\n"))
    (recipe / "pcsx-bios.patch").write_text(diff("libpcsxcore/misc.c", "stage=still\n", "stage=bios\n"))
    (recipe / "pcsx-fixes.patch").write_text(diff("libpcsxcore/misc.c", "stage=bios\n", "stage=fixes\n"))
    (recipe / "pcsx-thread.patch").write_text(diff("libpcsxcore/misc.c", "stage=fixes\n", "stage=thread\n"))

    # Two dependent local patches after normalization.
    before = "begin\nstage=raw\nend\n"
    sound = before.replace("stage=raw", "stage=sound")
    state = sound.replace("stage=sound", "stage=state")
    core_archive("yabasanshiro", "yabasanshiro-lr", ".",
                 {"yabause/src/yabause.c": before.replace("\n", "\r\n"), "yabause/src/vidogl.c": "old\r\n", "yabause/src/scu.c": "old\r\n"}, revision)
    (recipe / "saturn-sound.patch").write_text(diff("yabause/src/yabause.c", before, sound))
    state_file = recipe / "saturn-state.patch"
    state_file.write_text(diff("yabause/src/yabause.c", sound, state))
    started = state.replace("stage=state", "stage=start")
    (recipe / "saturn-start.patch").write_text(diff("yabause/src/yabause.c", state, started))
    pal = state.replace("stage=state", "stage=pal")
    (recipe / "saturn-pal.patch").write_text(diff("yabause/src/yabause.c", started, pal))

    # The real generator is a checked-in host tool. Here a tiny trusted
    # substitute marks its execution before the actual shared local patch.
    after_options = before.replace("stage=raw", "stage=options")
    after_state = after_options.replace("stage=options", "stage=state")
    core_archive("nestopia", "nestopia-lr", ".",
                 {f"source/core/{name}": before.replace("\n", "\r\n") for name in (
                     "NstApu.cpp", "NstVideoFilterNone.cpp", "NstCartridge.cpp", "NstCartridgeInes.cpp",
                     "NstCrc32.cpp", "NstImageDatabase.cpp", "NstImageDatabase.hpp", "NstPpu.cpp", "NstPpu.hpp",
                     "api/NstApiCartridge.cpp", "api/NstApiCartridge.hpp", "board/NstBoardNamcot163.cpp")}, revision)
    board = "source/core/board/NstBoardNamcot163.cpp"
    after_clock = before.replace("stage=raw", "stage=clock")
    (recipe / "nestopia-ram.patch").write_text(diff("source/core/NstCartridgeInes.cpp", before, after_options))
    (recipe / "nestopia-n163-rate.patch").write_text(diff(board, before, after_clock))
    (recipe / "core-options.sh").write_text('#!/bin/bash\nset -eu\n[[ $1 == nestopia ]]\nsed -i s/stage=raw/stage=options/ source/core/NstApu.cpp\n')
    (recipe / "nestopia-state.patch").write_text(diff("source/core/NstApu.cpp", after_options, after_state))
    (recipe / "nestopia-sprites.patch").write_text(diff("source/core/NstPpu.cpp", before, after_options))
    (recipe / "nestopia-pixels.patch").write_text(diff("source/core/NstVideoFilterNone.cpp", before, after_options))
    (recipe / "nestopia-start.patch").write_text("".join(
        diff(f"source/core/{name}", before, after_options) for name in ("NstCrc32.cpp", "api/NstApiCartridge.hpp")))

    core_archive("fbneo", "fbneo-lr", ".",
                 {"src/burner/libretro/Makefile": "FLAGS=-static-libgcc -static-libstdc++\n",
                  "src/dep/generated/driverlist.h": before}, revision)
    # The real one, which numbers the names in the real list, asserts 20,000 of them.
    (recipe / "fbneo-names.py").write_text(
        "import sys\nfrom pathlib import Path\nlist = Path(sys.argv[1])\n"
        "list.write_text(list.read_text().replace('stage=patched', 'stage=numbered'))\n")
    stages = [before.replace("stage=raw", f"stage={stage}") for stage in ("raw", "start", "z80", "pan", "sh2", "psikyo", "cv1k", "patched")]
    for name, old, new in zip(("start", "z80", "pan", "sh2", "psikyo", "cv1k", "vram"), stages, stages[1:]):
        (recipe / f"fbneo-{name}.patch").write_text(diff("src/dep/generated/driverlist.h", old, new))
    GLIDEN = "mupen64plus-video-gliden64/src/"
    GL_FUNCTIONS = GLIDEN + "Graphics/OpenGLContext/GLFunctions.h"
    core_archive("mupen64plus_next", "parallel-n64", ".",
                 {f"mupen64plus-{part}/part.c": "\n" for part in (
                     "core", "video-angrylion", "video-paraLLEl", "rsp-paraLLEl")}
                 | {"notes.txt": before}
                 | dict.fromkeys((GL_FUNCTIONS, GLIDEN + "PluginAPI.c"), before.replace("\n", "\r\n")), revision)
    without = before.replace("stage=raw", "stage=without")
    (recipe / "parallel-angrylion.patch").write_text(diff("notes.txt", before, without))
    started = before.replace("stage=raw", "stage=start")
    (recipe / "parallel-start.patch").write_text(diff("notes.txt", without, started))
    bright = before.replace("stage=raw", "stage=gamma")
    (recipe / "parallel-gamma.patch").write_text(diff("notes.txt", started, bright))
    again = before.replace("stage=raw", "stage=repeat")
    (recipe / "parallel-repeat.patch").write_text(diff("notes.txt", bright, again))
    known = before.replace("stage=raw", "stage=microcode")
    (recipe / "parallel-microcode.patch").write_text(diff("notes.txt", again, known))
    renderer = before.replace("stage=raw", "stage=renderer")
    (recipe / "parallel-renderer.patch").write_text(
        diff("notes.txt", known, renderer) + diff(GL_FUNCTIONS, before, renderer))
    files = before.replace("stage=raw", "stage=files")
    (recipe / "parallel-files.patch").write_text(
        diff("notes.txt", renderer, files) + diff(GLIDEN + "PluginAPI.c", before, files))
    backgrounds = before.replace("stage=raw", "stage=backgrounds")
    (recipe / "parallel-backgrounds.patch").write_text(diff("notes.txt", files, backgrounds))
    textures = before.replace("stage=raw", "stage=textures")
    (recipe / "parallel-textures.patch").write_text(diff("notes.txt", backgrounds, textures))
    commands = before.replace("stage=raw", "stage=commands")
    (recipe / "parallel-commands.patch").write_text(diff("notes.txt", textures, commands))
    drawing = before.replace("stage=raw", "stage=drawing")
    (recipe / "parallel-drawing.patch").write_text(diff("notes.txt", commands, drawing))
    lookups = before.replace("stage=raw", "stage=lookups")
    (recipe / "parallel-lookups.patch").write_text(diff("notes.txt", drawing, lookups))
    memory = before.replace("stage=raw", "stage=memory")
    (recipe / "parallel-memory.patch").write_text(diff("notes.txt", lookups, memory))
    rectangles = before.replace("stage=raw", "stage=rectangles")
    (recipe / "parallel-rectangles.patch").write_text(diff("notes.txt", memory, rectangles))
    readback = before.replace("stage=raw", "stage=readback")
    (recipe / "parallel-readback.patch").write_text(diff("notes.txt", rectangles, readback))
    programs = before.replace("stage=raw", "stage=programs")
    (recipe / "parallel-programs.patch").write_text(diff("notes.txt", readback, programs))
    colours = before.replace("stage=raw", "stage=colours")
    (recipe / "parallel-colours.patch").write_text(diff("notes.txt", programs, colours))
    direct = before.replace("stage=raw", "stage=direct")
    (recipe / "parallel-direct.patch").write_text(diff("notes.txt", colours, direct))
    aside = before.replace("stage=raw", "stage=aside")
    (recipe / "parallel-aside.patch").write_text(diff("notes.txt", direct, aside))
    small = before.replace("stage=raw", "stage=small")
    (recipe / "parallel-small.patch").write_text(diff("notes.txt", aside, small))
    screen = before.replace("stage=raw", "stage=screen")
    (recipe / "parallel-screen.patch").write_text(diff("notes.txt", small, screen))
    again = before.replace("stage=raw", "stage=again")
    (recipe / "parallel-again.patch").write_text(diff("notes.txt", screen, again))
    edges = before.replace("stage=raw", "stage=edges")
    (recipe / "parallel-edges.patch").write_text(diff("notes.txt", again, edges))
    ordinary = before.replace("stage=raw", "stage=ordinary")
    (recipe / "parallel-ordinary.patch").write_text(diff("notes.txt", edges, ordinary))
    fog = before.replace("stage=raw", "stage=fog")
    (recipe / "parallel-fog.patch").write_text(diff("notes.txt", ordinary, fog))
    (recipe / "parallel-factor5.patch").write_text(diff("factor5.txt", "", "read by GLideN64\n"))
    pixels = before.replace("stage=raw", "stage=pixels")
    (recipe / "parallel-pixels.patch").write_text(diff("notes.txt", fog, pixels))
    (recipe / "parallel-return.patch").write_text(diff("page.txt", "", "kept\n"))
    (recipe / "parallel-late.patch").write_text(diff("late.txt", "", "left alone\n"))
    for name in ("interrupts", "joined"):
        (recipe / f"parallel-{name}.patch").write_text(diff(f"{name}.txt", "", "shorter\n"))
    (recipe / "parallel-leave.patch").write_text(diff("leave.txt", "", "at once\n"))
    (recipe / "parallel-boss.patch").write_text(diff("boss.txt", "", "applied\n"))
    (recipe / "parallel-second.patch").write_text(diff("second.txt", "", "applied\n"))
    (recipe / "parallel-left.patch").write_text(diff("left.txt", "", "applied\n"))
    (recipe / "parallel-nearer.patch").write_text(diff("nearer.txt", "", "applied\n"))
    (recipe / "parallel-border.patch").write_text(diff("border.txt", "", "applied\n"))
    (recipe / "parallel-turn.patch").write_text(diff("turn.txt", "", "applied\n"))
    (recipe / "parallel-mask.patch").write_text(diff("mask.txt", "", "applied\n"))
    (recipe / "parallel-sky.patch").write_text(diff("sky.txt", "", "applied\n"))
    (recipe / "parallel-wrap.patch").write_text(diff("wrap.txt", "", "applied\n"))
    (recipe / "parallel-rows.patch").write_text(diff("rows.txt", "", "applied\n"))
    (recipe / "parallel-twice.patch").write_text(diff("twice.txt", "", "applied\n"))
    (recipe / "parallel-dots.patch").write_text(diff("dots.txt", "", "applied\n"))
    (recipe / "parallel-haze.patch").write_text(diff("haze.txt", "", "applied\n"))
    (recipe / "parallel-area.patch").write_text(diff("area.txt", "", "applied\n"))
    (recipe / "parallel-map.patch").write_text(diff("map.txt", "", "applied\n"))
    (recipe / "parallel-first.patch").write_text(diff("first.txt", "", "applied\n"))
    for name in ("translate", "corner"):
        (recipe / f"parallel-{name}.patch").write_text(diff(f"{name}.txt", "", "quicker\n"))
    (recipe / "cores.lock").write_text("\n".join(rows) + "\n")
    (recipe / "disc").mkdir()
    (recipe / "disc/disc-fast.py").write_text('import sys\nopen(sys.argv[1] + "/disc-fast", "x").close()\n')

    # The archive helper adds the distribution-test directory. Its
    # remaining path matches the production ROCKNIX extraction globs.
    prefix = "projects/ROCKNIX/packages/emulators/libretro/"
    archive(inputs / "patches.tgz", {
        prefix + "picodrive-lr/patches/0001-test.patch": diff("notes.txt", base, generic).replace("H700", "@DEVICE@"),
        prefix + "picodrive-lr/patches/aarch64/0001-test.patch": diff("notes.txt", generic, arm),
        prefix + "pcsx_rearmed-lr/patches/pcsx_rearmed-patch-enable-threaded-rendering.patch":
            "The recipe leaves this one out: the core has another drawing thread now.\n",
    })
    stage_vendor(inputs, vendor, recipe)

    def fresh(name):
        work = root / name
        work.mkdir()
        return work

    work = fresh("picodrive")
    out = subprocess.run(["bash", "-euo", "pipefail", "-c",
                          'source "$1/cores.sh"; '
                          'cores_prepare_source "$2" "$1" "$3" picodrive aarch64; '
                          'printf "%s %s\\n" "$package" "$sha"',
                          "fixture", recipe, inputs, vendor], cwd=work, env=private_source_env(work),
                         check=True, capture_output=True, text=True)
    assert out.stdout.splitlines()[-1] == "picodrive-lr " + revision
    assert "patches/0001-test.patch" in out.stderr and "patches/aarch64/0001-test.patch" in out.stderr
    assert (work / "notes.txt").read_text() == arm
    assert (work / "disc-fast").exists()
    assert (work / "pico/a/version").read_text() == "outer slot\n"
    assert (work / "pico/a/deeper/version").read_text() == "inner slot\n"

    work = fresh("pcsx")
    stage_core(inputs, work, vendor, "pcsx_rearmed", recipe)
    assert (work / "frontend/libretro_core_options.h").read_text() == threaded
    assert (work / "libpcsxcore/misc.c").read_text() == "stage=thread\n"

    work = fresh("saturn")
    stage_core(inputs, work, vendor, "yabasanshiro", recipe)
    assert (work / "yabause/src/yabause.c").read_bytes() == pal.encode()
    # Off: the recipe takes the changes in saturn_changes, in that order, only with saturn_fast=1.
    cores = recipe / "cores.sh"
    off = cores.read_text()
    assert off.count("\nsaturn_fast=0\n") == 1
    changes = re.search(r'^saturn_changes="([^"]*)"$', off, re.M)[1].replace("\\\n", " ").split()
    assert changes[:5] == ["nuub-atlas", "nuub-dirty-bitmap", "nuub-scsp-idle", "sh2", "draw"]
    assert changes[-1] == "wait-loop"
    last = pal
    for name in changes:
        following = last.replace("stage=", f"stage={name}+")
        (recipe / f"saturn-{name}.patch").write_text(diff("yabause/src/yabause.c", last, following))
        last = following
    cores.write_text(off.replace("\nsaturn_fast=0\n", "\nsaturn_fast=1\n"))
    work = fresh("saturn-fast")
    stage_core(inputs, work, vendor, "yabasanshiro", recipe)
    assert (work / "yabause/src/yabause.c").read_bytes() == last.encode()
    cores.write_text(off)
    state_file.write_text(state_file.read_text().replace(" begin", " absent"))
    work = fresh("saturn-wrong-context")
    try:
        stage_core(inputs, work, vendor, "yabasanshiro", recipe)
    except subprocess.CalledProcessError:
        pass
    else:
        raise AssertionError("wrong context accepted")
    assert (work / "yabause/src/yabause.c").read_bytes() == sound.encode()

    work = fresh("nestopia")
    stage_core(inputs, work, vendor, "nestopia", recipe)
    assert (work / "source/core/NstApu.cpp").read_bytes() == after_state.encode()
    assert (work / board).read_bytes() == after_clock.encode()
    assert (work / "source/core/NstCartridgeInes.cpp").read_bytes() == after_options.encode()
    assert not (work / "disc-fast").exists()
    assert (work / "source/core/NstVideoFilterNone.cpp").read_bytes() == after_options.encode()
    work = fresh("fbneo")
    stage_core(inputs, work, vendor, "fbneo", recipe)
    assert (work / "src/burner/libretro/Makefile").read_text() == "FLAGS=-static-libgcc\n"
    assert (work / "src/dep/generated/driverlist.h").read_text() == before.replace("stage=raw", "stage=numbered")
    work = fresh("parallel")
    stage_core(inputs, work, vendor, "mupen64plus_next", recipe)
    assert (work / "notes.txt").read_text() == pixels
    assert (work / "leave.txt").read_text() == "at once\n"
    assert (work / "factor5.txt").read_text() == "read by GLideN64\n"
    assert (work / "late.txt").read_text() == "left alone\n"
    assert (work / "border.txt").read_text() == "applied\n"
    assert (work / "turn.txt").read_text() == "applied\n"
    assert (work / "wrap.txt").read_text() == "applied\n"
    assert (work / "rows.txt").read_text() == "applied\n"
    assert (work / "twice.txt").read_text() == "applied\n"
    assert (work / "dots.txt").read_text() == "applied\n"
    assert (work / "haze.txt").read_text() == "applied\n"
    # On since build 25: the quicker translator, and textures no larger than what a rectangle reads.
    assert all((work / f"{name}.txt").read_text() == "quicker\n" for name in ("translate", "corner"))
    # Off: the repairs written after build 20, Boss's lists read by GLideN64, the picture in a position, and the
    # translator's shorter ways.
    assert (work / "first.txt").read_text() == "applied\n"
    later = ("second", "area", "sky", "mask", "nearer", "left", "boss", "map")
    assert not any((work / f"{name}.txt").exists() for name in (*later, "page", "interrupts", "joined"))
    assert off.count("\nn64_first=1\n") == 1
    on = off.replace("n64_first=1", "n64_first=0")
    for switch in (*(f"n64_{name}" for name in later), "n64_page", "n64_shorter"):
        assert off.count(f"\n{switch}=0\n") == 1
        on = on.replace(f"\n{switch}=0\n", f"\n{switch}=1\n")
    cores.write_text(on)
    work = fresh("parallel-switches")
    stage_core(inputs, work, vendor, "mupen64plus_next", recipe)
    assert not (work / "first.txt").exists()
    assert all((work / f"{name}.txt").read_text() == "applied\n" for name in later)
    assert (work / "page.txt").read_text() == "kept\n"
    assert all((work / f"{name}.txt").read_text() == "shorter\n" for name in ("interrupts", "joined"))
    assert all((work / f"{name}.txt").read_text() == "quicker\n" for name in ("translate", "corner"))
    assert (work / "notes.txt").read_text() == pixels
    cores.write_text(off)
    assert (work / GL_FUNCTIONS).read_bytes() == renderer.encode()
    assert (work / GLIDEN / "PluginAPI.c").read_bytes() == files.encode()
    assert sorted(p.name for p in work.glob("mupen64plus-*")) == [
        "mupen64plus-core", "mupen64plus-video-gliden64", "mupen64plus-video-paraLLEl"]

    # Real CLI verifies *all* selected root/submodule archives before any
    # work directory, regardless of the first missing/mismatched one.
    never = root / "never-extracted"
    reflected = subprocess.run(["python3", "-B", CHECKER, "--scope", "cores",
                                "--core", "picodrive", "--inputs", inputs,
                                "--work-parent", never], capture_output=True, text=True, timeout=15)
    _, selected_records = core_selection(["picodrive"])
    assert reflected.returncode != 0 and not never.exists()
    assert all(row["file"] in reflected.stdout + reflected.stderr for row in selected_records)
    assert "core/nestopia.tgz" not in reflected.stdout + reflected.stderr

print("PASS core lock slots, root identity, vendor/PCSX/local order, CRLF/options and preflight")
