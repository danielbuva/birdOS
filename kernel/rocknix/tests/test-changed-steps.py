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

# Thirty commits here, and all but a file or two of each are the same. What a file names
# hangs on its text, the names of all files, the mounts and the list of emulators: worked
# out once for the same four.
named, known = steps.Tree.named, {}


def named_once(tree, name, text):
    if not hasattr(tree, "alike"):
        tree.alike = hash((frozenset(tree.seen), tuple(tree.mounts.items()), tree.texts.get(S+"cores.lock")))
    key = tree.alike, name, text
    if key not in known:
        known[key] = frozenset(named(tree, name, text))
    return set(known[key])


steps.Tree.named = named_once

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
    S+"bird-gl-programs.patch": {"apps"}, S+"game-programs.py": {"apps"}, S+"check-game-programs.cpp": {"apps"},
    S+"apps.sh": {"apps"}, S+"bird-pipewire.patch": {"apps"}, S+"armhf.sources": {"apps"},
    S+"port-openal.sh": {"apps", "providers"},
    S+"check-handover.py": {"apps"}, "kernel/rocknix/stock-root/bird-kiosk.c": {"apps"},
    S+"reader.patch": {"providers"}, S+"reader.sources": {"providers"}, S+"ppsspp.patch": {"providers"},
    S+"dsperate.sources": {"dsperate"}, "tools/dsperate/spans.patch": {"dsperate"}, "tools/dsperate/lab/build.sh": set(),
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
    subprocess.run(["git", "-C", str(steps.ROOT), "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@t", *args],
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
    git("config", "core.compression", "0")  # Each commit is read back whole.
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
    # Each emulator's key changes with what goes into it, and with nothing else.
    recipe = steps.ROOT/S/"cores.sh"
    plain = recipe.read_text()
    before = steps.core_keys(third, "base")
    def rebuilt(change):
        change()
        git("add", "-A")
        git("commit", "-qm", "one change")
        now = steps.core_keys("HEAD", "base")
        git("reset", "-q", "--hard", third)
        return {core for core in before if now[core] != before[core]}
    def edit(name, old=None, new="\n"):
        path = steps.ROOT/name
        text = path.read_text()
        assert old is None or text.count(old) == 1, (name, old)
        return lambda: path.write_text(text+new if old is None else text.replace(old, new))
    def flip(*names):
        text = plain
        for name in names:
            text, found = re.subn(rf"^{name}=([01])$", lambda m: f"{name}={1-int(m[1])}", text, flags=re.M)
            assert found == 1, name
        return lambda: recipe.write_text(text)
    assert rebuilt(flip("n64_corner", "n64_translate")) == {"mupen64plus_next"}
    assert rebuilt(flip("n64_first")) == {"mupen64plus_next"}
    assert rebuilt(flip("n64_map")) == {"mupen64plus_next"}
    assert rebuilt(edit(S+"mgba-rest.patch")) == {"mgba"}
    assert rebuilt(flip("saturn_fast")) == {"yabasanshiro"}
    assert rebuilt(lambda: (flip("n64_corner")(), edit(S+"mgba-rest.patch")())) == {"mupen64plus_next", "mgba"}
    assert rebuilt(edit(S+"parallel-renderer.patch")) == {"mupen64plus_next"}
    assert rebuilt(edit(S+"snes9x-load.patch")) == {"snes9x"}
    assert rebuilt(edit(S+"cores.sh", "recipe_patch \"$recipe/mame-start.patch\" -p1 --fuzz=0",
                        "recipe_patch \"$recipe/mame-start.patch\" -p1 --fuzz=1")) == {"mame2003_plus"}
    assert rebuilt(edit(S+"cores.sh", new="\n# A word on it.\n")) == set()
    assert rebuilt(edit(S+"apps.sh")) == set()
    assert rebuilt(edit(S+"check-runahead.c")) == set(before)
    assert rebuilt(edit(S+"sources")) == set(before)
    row = next(x for x in (steps.ROOT/S/"cores.lock").read_text().splitlines() if x.split()[1] == "stella")
    assert rebuilt(edit(S+"cores.lock", row, row[:-1]+("0" if row[-1] != "0" else "1"))) == {"stella"}
    assert steps.core_keys(third, "another base")["stella"] != before["stella"]
    # A line of build.sh that is one command's arm counts for that step alone, a label for none.
    def steps_after(change):
        change()
        git("add", "-A")
        git("commit", "-qm", "one change")
        found = set(steps.changed(third, "HEAD"))
        git("reset", "-q", "--hard", third)
        return found
    arm = '    dsperate) extra+=(-v "$repo/tools/dsperate:/dsperate:ro") ;;\n'
    every = steps_after(edit(S+"build.sh", "set -euo pipefail\n", "set -euo pipefail\ntrue\n"))
    assert {"boot", "cores", "apps", "providers", "dsperate"} <= every, every
    assert steps_after(edit(S+"build.sh", arm, arm.replace("dsperate:ro", "dsperate:rw"))) == {"dsperate"}
    assert steps_after(edit(S+"build.sh", arm, arm+"    saves) extra+=(-e X=1) ;;\n")) == {"apps"}
    assert steps_after(edit(S+"build.sh", arm, arm+"    system) extra+=(-e X=1) ;;\n")) == set()
    assert steps_after(edit(S+"build.sh", arm, arm+"    other) extra+=(-e X=1) ;;\n")) == every
    assert steps_after(edit(S+"build.sh", "${BIRD_PREBUILD:+--label bird.prebuild} ", "")) == set()
    assert steps_after(edit(S+"prebuild.sh")) == set()
    # The three parts of the providers step, each alone where the others' files changed.
    def parts_after(name):
        edit(name)()
        git("commit", "-qam", "one change")
        found = {part for part in steps.PARTS if steps.part_changed(part, third, "HEAD")}
        git("reset", "-q", "--hard", third)
        return found
    assert parts_after(S+"reader.sh") == {"reader"}
    assert parts_after(S+"reader.sources") == {"reader"}
    assert parts_after(S+"port-libs.sh") == {"port-libs"}
    assert parts_after(S+"port-openal.sh") == {"port-libs"}
    assert parts_after(S+"providers.sh") == {"providers"}
    assert parts_after(S+"compat.lock") == {"port-libs"}
    assert parts_after(S+"providers.sources") == {"providers", "port-libs"}
    assert parts_after(S+"apps.sh") == set()
    assert parts_after(S+"sources") == set(steps.PARTS)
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
