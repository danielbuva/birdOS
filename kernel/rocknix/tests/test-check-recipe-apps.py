#!/usr/bin/env python3
"""Trusted tiny frontend/MPV source prep; no configure, make or runtime."""
import difflib
import io
from pathlib import Path
import runpy
import shutil
import os
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CHECK = ROOT / "tools/cloud/check-recipe.py"
check = runpy.run_path(str(CHECK))
stage_app, private_source_env = check["stage_app"], check["private_source_env"]

for tool in ("tar", "patch", "sed"):
    if not shutil.which(tool):
        print(f"SKIP: needs GNU {tool}")
        sys.exit(77)
    version = subprocess.run([tool, "--version"], text=True, capture_output=True)
    if version.returncode or "GNU" not in version.stdout:
        print(f"SKIP: needs GNU {tool}")
        sys.exit(77)
if not shutil.which("git"):
    print("SKIP: needs git")
    sys.exit(77)


def diff(name, old, new):
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        fromfile="a/" + name, tofile="b/" + name))


def archive(path, members):
    with tarfile.open(path, "w:gz") as tar:
        for name, text in members.items():
            data = text.encode()
            member = tarfile.TarInfo(name)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))


# Expected ordered patch names. Changing the recipe must change the fixture.
PATCHES = """
h700-pad bird-session bird-resume bird-publish bird-exit rewind bird-media
bird-pair bird-start bird-handover bird-compress bird-load-box bird-refresh
bird-pipewire bird-sound-gate bird-pace bird-exact bird-input bird-repeat bird-leave bird-arrive
bird-lean bird-order
""".split()
HEADERS = "bird-session bird-resume bird-save bird-close bird-pair bird-sha256 bird-kept bird-slots bird-handover bird-pace bird-input bird-arrive bird-udev bird-frame bird-plane-find bird-pip bird-stats bird-stats-choice bird-recap bird-song bird-picture bird-menu bird-menu-plane bird-zoom bird-player".split()

with tempfile.TemporaryDirectory() as tmp:
    checkout = Path(tmp) / "checkout"
    checkout.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=checkout, check=True)
    inputs, recipe, contract, bird = [checkout / name for name in ("inputs", "recipe", "contract", "bird")]
    for folder in (inputs, recipe, contract, bird):
        folder.mkdir()
    for name in ("apps.sh",):
        shutil.copyfile(ROOT / "tools/system" / name, recipe / name)

    # The 0004 compatibility rewrite must occur on context before git
    # apply. The raw source uses the current context, the vendor patch
    # names the corresponding old expression.
    old_expression = "g_drm_connector->modes[i].vrefresh);"
    current_expression = "drm_calc_refresh_rate(&g_drm_connector->modes[i]));"
    base = f"begin\nstage=raw\ncall({current_expression}\nend\n"
    vendor1 = base.replace("stage=raw", "stage=vendor1")
    legacy = vendor1.replace(current_expression, old_expression)
    vendor4 = vendor1.replace("stage=vendor1", "stage=vendor4")
    prefix = "distribution-test/projects/ROCKNIX/packages/"
    frontend = prefix + "emulators/libretro/retroarch/"
    archive(inputs / "source.tgz", {"source-test/notes.txt": base,
                                   "source-test/tasks/keep": "fixture\n"})
    archive(inputs / "patches.tgz", {
        frontend + "patches/0001-test.patch": diff("notes.txt", base, vendor1),
        frontend + "patches/0004-test.patch": diff("notes.txt", legacy, legacy.replace("stage=vendor1", "stage=vendor4")),
        frontend + "retroarch-joypads/gamepads/H700 Gamepad.cfg": "pad fixture\n",
        prefix + "rocknix/sources/scripts/setsettings.sh": "settings fixture\n",
        prefix + "rocknix/sources/scripts/unused": "not extracted\n",
    })

    previous = vendor4
    for name in PATCHES:
        following = previous.replace(previous.splitlines()[1], "stage=" + name)
        (recipe / (name + ".patch")).write_text(diff("notes.txt", previous, following))
        previous = following
    for name in HEADERS:
        (recipe / (name + ".h")).write_text(name + " header fixture\n")
    for name in ("start-order.awk", "retroarch-start.txt"):
        (recipe / name).write_text(name + " fixture\n")
    # The achievements app keeps its patch and headers beside its own source.
    cheevos = checkout / "cheevos"
    (cheevos / "emulator").mkdir(parents=True)
    following = previous.replace("stage=bird-order", "stage=achievements")
    (cheevos / "emulator/retroarch.patch").write_text(diff("notes.txt", previous, following))
    (cheevos / "emulator/bird-cheevos.h").write_text("cheevos fixture\n")
    (cheevos / "store.h").write_text("store fixture\n")
    previous = following
    # Applied last, on top of the achievements patch.
    following = previous.replace("stage=achievements", "stage=bird-frame")
    (recipe / "bird-frame.patch").write_text(diff("notes.txt", previous, following))
    previous = following
    following = previous.replace("stage=bird-frame", "stage=bird-stats")
    (recipe / "bird-stats.patch").write_text(diff("notes.txt", previous, following))
    previous = following
    following = previous.replace("stage=bird-stats", "stage=bird-song")
    (recipe / "bird-song.patch").write_text(diff("notes.txt", previous, following))
    previous = following
    following = previous.replace("stage=bird-song", "stage=bird-menu")
    (recipe / "bird-menu.patch").write_text(diff("notes.txt", previous, following))
    previous = following
    following = previous.replace("stage=bird-menu", "stage=bird-zoom")
    (recipe / "bird-zoom.patch").write_text(diff("notes.txt", previous, following))
    previous = following
    following = previous.replace("stage=bird-zoom", "stage=bird-local")
    (recipe / "bird-local.patch").write_text(diff("notes.txt", previous, following))
    previous = following
    following = previous.replace("stage=bird-local", "stage=bird-early")
    (recipe / "bird-early.patch").write_text(diff("notes.txt", previous, following))
    previous = following
    following = previous.replace("stage=bird-early", "stage=bird-options")
    (recipe / "bird-options.patch").write_text(diff("notes.txt", previous, following))
    previous = following
    following = previous.replace("stage=bird-options", "stage=bird-level")
    (recipe / "bird-level.patch").write_text(diff("notes.txt", previous, following))
    (recipe / "bird-level.h").write_text("level fixture\n")
    previous = following
    following = previous.replace("stage=bird-level", "stage=bird-message")
    (recipe / "bird-message.patch").write_text(diff("notes.txt", previous, following))
    (recipe / "bird-osd.h").write_text("osd fixture\n")
    (recipe / "bird-osd-words.h").write_text("osd words fixture\n")
    previous = following
    following = previous.replace("stage=bird-message", "stage=bird-kept")
    (recipe / "bird-kept.patch").write_text(diff("notes.txt", previous, following))
    previous = following
    following = previous.replace("stage=bird-kept", "stage=bird-unpack")
    (recipe / "bird-unpack.patch").write_text(diff("notes.txt", previous, following))
    unpacked = following
    previous = unpacked.replace("stage=bird-unpack", "stage=bird-unpack, bird-game-launch")
    (recipe / "bird-game-launch.patch").write_text(diff("notes.txt", unpacked, previous))
    (checkout / "bird-level-draw.h").write_text("level drawing fixture\n")
    os.environ["LEVEL_DRAW"] = str(checkout / "bird-level-draw.h")
    (checkout / "game-menu").mkdir()
    (checkout / "game-menu/game-menu.h").write_text("game menu fixture\n")
    os.environ["GAME_MENU"] = str(checkout / "game-menu")
    (checkout / "bird-label.h").write_text("label fixture\n")
    os.environ["BIRD_LABEL"] = str(checkout / "bird-label.h")
    (checkout / "bird-words.h").write_text("words fixture\n")
    os.environ["BIRD_WORDS"] = str(checkout / "bird-words.h")
    os.environ["CHEEVOS"] = str(cheevos)
    (contract / "bird-device-contract.h").write_text("contract fixture\n")
    # Trusted generator fixture verifies the input paths and the final
    # patch result. No frontend program or upstream script is executed.
    (recipe / "h700-pad.py").write_text("""
from pathlib import Path
import sys
pad, settings, contract = map(Path, sys.argv[1:])
assert pad.read_text() == 'pad fixture\\n'
assert settings.read_text() == 'settings fixture\\n'
assert contract.read_text() == 'contract fixture\\n'
assert 'stage=bird-unpack' in Path('notes.txt').read_text()
print('generated fixture')
""")

    def fresh(name):
        work = checkout / name
        work.mkdir()
        return work

    # The audit's working tree is nested in a real enclosing Git repo,
    # as kernel/work is in normal use. Git must not discover that repo.
    work = fresh("frontend-good")
    probe = work / "probe"
    probe.mkdir()
    found = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=probe,
                           env=private_source_env(work), capture_output=True)
    assert found.returncode != 0, found.stdout
    stage_app(inputs, work, "frontend", recipe, contract, bird)
    retro = work / "retroarch"
    assert (retro / "notes.txt").read_text() == previous
    assert current_expression in (work / "patches/0004-test.patch").read_text()
    assert (retro / "tasks/bird_h700.h").read_text() == "generated fixture\n"
    for name in HEADERS:
        assert (retro / (name + ".h")).read_bytes() == (recipe / (name + ".h")).read_bytes()
    assert (retro / "bird-cheevos.h").read_text() == "cheevos fixture\n"
    assert (retro / "bird-cheevos-store.h").read_text() == "store fixture\n"

    # Off, the click repair isn't even looked for. On, it comes last.
    script = (recipe / "apps.sh").read_text()
    assert script.count("\nsoft_edge=0\n") == 1
    (recipe / "apps.sh").write_text(script.replace("\nsoft_edge=0\n", "\nsoft_edge=1\n"))
    following = previous.replace("bird-game-launch", "bird-game-launch, sound-soft-edge")
    (recipe / "sound-soft-edge.patch").write_text(diff("notes.txt", previous, following))
    work = fresh("frontend-soft-edge")
    stage_app(inputs, work, "frontend", recipe, contract, bird)
    assert (work / "retroarch/notes.txt").read_text() == following
    (recipe / "apps.sh").write_text(script)

    # The launch patch follows unpacking. The control must still build without it.
    assert script.count("\ngame_launch=1\n") == 1
    (recipe / "apps.sh").write_text(script.replace("game_launch=1", "game_launch=0"))
    work = fresh("frontend-without-game-launch")
    stage_app(inputs, work, "frontend", recipe, contract, bird)
    assert (work / "retroarch/notes.txt").read_text() == unpacked
    (recipe / "apps.sh").write_text(script)

    # Stock programs can be prepared with or without the display change.
    # The source audit only applies the patch. No host compiler runs here.
    assert script.count("\ngame_programs=0\n") == 1
    for launch, before in ((0, unpacked), (1, previous)):
        on = script.replace("\ngame_programs=0\n", "\ngame_programs=1\n")
        (recipe / "apps.sh").write_text(on.replace("game_launch=1", f"game_launch={launch}"))
        programs = before.replace("stage=bird-unpack", "stage=bird-unpack, gl-programs")
        (recipe / "bird-gl-programs.patch").write_text(diff("notes.txt", before, programs))
        work = fresh(f"frontend-gl-programs-{launch}")
        stage_app(inputs, work, "frontend", recipe, contract, bird)
        assert (work / "retroarch/notes.txt").read_text() == programs
    (recipe / "apps.sh").write_text(script)

    # Bad context must fail the real shared Git patch call and stop before
    # following patches or generation. No specially crafted input beyond
    # an ordinary mismatched trusted text patch.
    broken = recipe / "bird-pair.patch"
    broken.write_text(broken.read_text().replace(" begin", " absent"))
    work = fresh("frontend-wrong-context")
    try:
        stage_app(inputs, work, "frontend", recipe, contract, bird)
    except subprocess.CalledProcessError:
        pass
    else:
        raise AssertionError("wrong context accepted")
    assert "stage=bird-media" in (work / "retroarch/notes.txt").read_text()
    assert not (work / "retroarch/tasks/bird_h700.h").exists()

    lua = "#include <lua.h>\n#include <lualib.h>\n#include <lauxlib.h>\n#include <other.h>\nold fixture\n"
    patched = lua.replace("old fixture", "new fixture")
    video = "video/out/gpu/video.c"
    archive(inputs / "mpv.tgz", {"mpv-test/player/lua.c": lua, "mpv-test/" + video: "old chroma\n"})
    (recipe / "mpv-chroma-rotation.patch").write_text(diff(video, "old chroma\n", "rotated chroma\n"))
    (recipe / "bird-mpv.patch").write_text(diff("player/lua.c", lua, patched))
    (recipe / "bird-mpv.h").write_text("player header fixture\n")
    (bird / "bird-position.h").write_text("position fixture\n")

    # MPV source patch and Lua rewrite are separate, just as they are
    # in the real recipe (the SDK adapter check lies between them).
    work = fresh("mpv-step")
    subprocess.run(["bash", "-euo", "pipefail", "-c",
                    'source "$1/apps.sh"; '
                    'apps_prepare_mpv_sources "$2" "$1" "$3"',
                    "fixture", recipe, inputs, bird], cwd=work, check=True,
                   env=private_source_env(work))
    assert (work / "mpv/player/lua.c").read_text() == patched
    assert (work / "mpv" / video).read_text() == "rotated chroma\n"
    assert (work / "mpv/player/bird-mpv.h").read_bytes() == (recipe / "bird-mpv.h").read_bytes()
    assert (work / "mpv/player/bird-position.h").read_bytes() == (bird / "bird-position.h").read_bytes()
    work = fresh("mpv-complete")
    stage_app(inputs, work, "mpv", recipe, contract, bird)
    assert (work / "mpv" / video).read_text() == "rotated chroma\n"
    assert (work / "mpv/player/lua.c").read_text() == patched.replace(
        "<lua.h>", "<luajit-2.1/lua.h>").replace(
        "<lualib.h>", "<luajit-2.1/lualib.h>").replace("<lauxlib.h>", "<luajit-2.1/lauxlib.h>")

    # The actual CLI refuses these synthetic archives, not the pinned
    # bytes, before staging anything. Selected MPV needs no frontend lock.
    never = checkout / "never-extracted"
    rejected = subprocess.run(["python3", "-B", CHECK, "--scope", "apps",
                                "--app-component", "mpv", "--inputs", inputs,
                                "--work-parent", never], capture_output=True, text=True, timeout=15)
    assert rejected.returncode != 0 and "mpv.tgz: mismatch" in rejected.stdout + rejected.stderr
    assert "source.tgz" not in rejected.stdout + rejected.stderr and not never.exists()

print("PASS apps source patch order, vendor context normalization, independent Git root, MPV steps and digest refusal")
