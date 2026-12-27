#!/usr/bin/env python3
"""tools/system/changed-steps.py: a changed file sends the steps that read it round again.

A step that is wrongly left out signs an old program, so what matters most here is that nothing
is missed: a file by its name, by a name put together in a loop, by an include, and a file nobody names.
"""
from pathlib import Path
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("changed_steps", ROOT/"tools/system/changed-steps.py")
steps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(steps)

ALL = {"boot", "cores", "apps", "providers", "dsperate"}
S = "tools/system/"
CASES = {
    # A page, a test and what only the system step reads change no earlier step.
    "docs/ALPHA.md": set(), "launcher/bird-launcher.c": set(), S+"console.sh": set(), S+"release.sh": set(),
    S+"bird-scope.c": set(), S+"check-run.py": set(), S+"check-boot.py": set(), S+"card.py": set(), S+"release_inputs.py": set(), "kernel/rocknix/provision/handheld.py": set(),
    "kernel/rocknix/stock-root/supervisor.sh": set(), "kernel/rocknix/stock-root/bird-network.sh": set(), S+"kernel-source-review.json": set(),
    # By name, and the emulators' change runs the checks of saves in the apps step.
    S+"kernel.sh": {"boot"}, S+"exfat-rename.patch": {"boot"}, "kernel/uboot-fast/base.config": {"boot"},
    S+"cores.sh": {"cores", "apps"}, S+"parallel-renderer.patch": {"cores", "apps"}, S+"cores.lock": {"cores", "apps"},
    S+"apps.sh": {"apps"}, S+"bird-pipewire.patch": {"apps"}, S+"armhf.sources": {"apps"},
    S+"check-handover.py": {"apps"}, "kernel/rocknix/stock-root/bird-kiosk.c": {"apps"},
    S+"reader.patch": {"providers"}, S+"reader.sources": {"providers"}, S+"ppsspp.patch": {"providers"},
    S+"dsperate.sources": {"dsperate"}, "tools/dsperate/spans.patch": {"dsperate"},
    # A core has a patch of that name too. Then the headers a loop with {A,B} writes down.
    "tools/dsperate/first-state.patch": {"cores", "dsperate"}, S+"bird-menu-plane.h": {"apps", "dsperate"}, S+"bird-plane-find.h": {"apps", "dsperate"},
    # A name put together in a loop: $core-battery.patch, saturn-nuub-$patch.patch.
    S+"pokemini-battery.patch": {"cores", "apps"}, S+"saturn-nuub-atlas.patch": {"cores", "apps"},
    # An include of programs in several steps.
    S+"bird-save.h": {"apps", "cores", "providers"},
    # What chooses the inputs of every step, and what nobody names.
    S+"build.sh": ALL, S+"compose.sh": ALL, S+"sources": ALL, S+"nobody-names-this.patch": ALL,
    # The base also has its own check, which asks for new volumes.
    S+"buildroot.patch": {"base"}, S+"rg34xx_sp_defconfig": {"base"}, S+"armhf.mk": {"base"},
}


def git(*args):
    subprocess.run(["git", "-C", str(steps.ROOT), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, stdout=subprocess.DEVNULL)


with tempfile.TemporaryDirectory(prefix="bird-steps.") as tmp:
    steps.ROOT = Path(tmp)
    names = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], check=True, capture_output=True,
                           text=True).stdout.split("\0")
    for name in filter(None, names):
        # Large pictures and packs name nothing and only cost time.
        if (ROOT/name).is_file() and not (ROOT/name).is_symlink() and (ROOT/name).stat().st_size < 2 << 20 and \
                name.startswith(("tools/", "kernel/", "launcher/", "apps/", "configurator/build-", "docs/ALPHA", "LICENS",
                                 "site/catalog", "bird-", "generate-")):
            (steps.ROOT/name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/name, steps.ROOT/name)
    git("init", "-q")
    git("add", "-A", "-f")
    git("commit", "-qm", "one")
    first = steps.at("HEAD").commit
    assert steps.changed(first, first) == {}
    # The recipes stay the same in most cases, so one reading of the tree answers them.
    tree = steps.at(first)
    for name, wanted in CASES.items():
        found = tree.readers(name) - {"system"} if name in tree.seen else set()
        if "nobody" in name:
            tree.seen.add(name)
            found = tree.readers(name) - {"system"}
        wanted = wanted - {"apps"} if "cores" in wanted and "providers" not in wanted and name not in steps.EVERY and "nobody" not in name else wanted
        assert wanted <= found and ("base" in wanted or found == wanted), f"{name}: {sorted(found)}, not {sorted(wanted)}"

    # The whole way round with commits: a changed patch, a new one with its line, and one taken away.
    core = steps.ROOT/S/"parallel-renderer.patch"
    core.write_text(core.read_text()+"\n")
    git("commit", "-qam", "two")
    second = steps.at("HEAD").commit
    assert set(steps.changed(first, second)) == {"cores", "apps"}
    kernel = steps.ROOT/S/"kernel.sh"
    (steps.ROOT/S/"brand-new.patch").write_text("new\n")
    kernel.write_text(kernel.read_text()+'\nrecipe_patch "$recipe/brand-new.patch" -p1\n')
    (steps.ROOT/S/"reader.patch").unlink()
    git("add", "-A")
    git("commit", "-qm", "three")
    third = steps.at("HEAD").commit
    found = steps.changed(second, third)
    assert set(found) == {"boot", "providers"} and S+"brand-new.patch" in found["boot"], found
    # One emulator alone: only when nothing but its own switches differ.
    recipe = steps.ROOT/S/"cores.sh"
    plain = recipe.read_text()
    def core_after(text, more=None):
        recipe.write_text(text)
        if more:
            more.write_text(more.read_text()+"\n")
        git("commit", "-qam", "switch")
        found = steps.one_core(third, "HEAD")
        git("reset", "-q", "--hard", third)
        return found
    def flip(text, *names):
        for name in names:
            text, found = re.subn(rf"^{name}=([01])$", lambda m: f"{name}={1-int(m[1])}", text, flags=re.M)
            assert found == 1, name
        return text
    assert core_after(flip(plain, "n64_corner", "n64_translate")) == "mupen64plus_next"
    assert core_after(flip(plain, "mgba_rest")) == "mgba"
    note = "# A rectangle's texture is no larger"
    assert plain.count(note) == 1
    assert core_after(flip(plain, "n64_corner").replace(note, "# Off again")) == "mupen64plus_next"
    assert core_after(flip(plain, "n64_corner").replace(note, "true "+note)) is None
    assert core_after(flip(plain, "saturn_fast")) == "yabasanshiro"
    assert core_after(flip(plain, "n64_corner", "mgba_rest")) is None
    assert core_after(flip(plain, "n64_corner"), core) is None
    assert core_after(flip(plain, "n64_corner")+"\n") is None
    assert core_after(flip(plain, "n64_corner").replace("--fuzz=0", "--fuzz=1", 1)) is None
    assert steps.one_core(third, third) is None
    # A switch that two emulators ask for, and one outside the list of patches.
    ask = "            if (( n64_corner )); then recipe_patch"
    assert plain.count(ask) == 1
    for other in (plain.replace("        snes9x)\n", "        snes9x)\n            (( n64_corner )) || true\n", 1),
                  plain+"\necho $n64_corner\n"):
        assert other != plain and steps.switched_core(other, flip(other, "n64_corner")) is None
    # What release.sh asks before it packs a system.
    quiet = open(os.devnull, "w")
    out, sys.stdout = sys.stdout, quiet
    try:
        fine = ["--check", third, f"base={first}", f"boot={third}", f"cores={second}", f"apps={second}", f"providers={third}"]
        assert steps.main(fine) == 0
        assert steps.main([*fine[:-1], f"providers={second}"]) == 1
        assert steps.main([*fine[:-3], f"cores={first}", *fine[-2:]]) == 1
        assert steps.main([*fine[:-1], "providers="]) == 1
    finally:
        sys.stdout = out
print("changed steps: PASS")
