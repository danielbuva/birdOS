#!/usr/bin/env python3
"""Ordinary host check: each SYSTEM part names reviewed inputs or our own sources.

This is a declaration join, not a built-image license or distribution check.
"""
from pathlib import Path
import runpy
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
RECIPE = ROOT / "tools/system"
sys.path.insert(0, str(RECIPE))
import locked

parts = runpy.run_path(str(RECIPE / "alpha-parts.py"))["EVERY"]
notice = runpy.run_path(str(RECIPE / "licenses.py"))
sources = locked.entries(RECIPE)
reviews = locked.reviews(RECIPE)

# The eight direct input locks also include archives that are not selected
# into these particular parts. Only declare the owning source groups here.
core_inputs = {}
for _, owner, _, slot, _, _ in locked.rows((RECIPE / "cores.lock").read_text()):
    suffix = "" if slot == "." else "-" + slot.rsplit("/", 1)[-1]
    core_inputs.setdefault(owner, set()).add(f"core/{owner}{suffix}.tgz")
reader = {name for name, row in sources.items() if row["lock"] == "reader.sources"}
dsperate = {name for name, row in sources.items() if row["lock"] == "dsperate.sources"}
common_cores = {"patches.tgz", "source.tgz", "info.tgz"}

# The fixed owners come from alpha-parts.py. These are direct construction
# groups, not a duplicate of the transitive Buildroot dependency inventory.
external = {
    "koreader": reader,
    "compat32": {"box86.tgz", "providers/box64.tgz", "patches.tgz"},
    "portmaster-runtime": {"providers/PortMaster.zip", "providers/PortMaster-GUI.tgz", "patches.tgz",
                           "providers/gptokeyb.tgz", "providers/gptokeyb2.tgz", "providers/7zip-24.09.tar.gz",
                           "providers/sdl2imgshow.tgz"},
    "ppsspp": {"providers/ppsspp-2.0.2.tar.xz", "providers/ppsspp-sdl3-3.4.18.tar.gz",
               "providers/ppsspp-sdl3-ttf-3.2.2.tar.gz", "providers/cheat.db", "patches.tgz"},
    "retroarch": common_cores | {"assets.tgz", "overlays.tgz", "joypads.tgz", "controllers.tgz"},
    "mpv": {"mpv.tgz", "placebo.tgz", "glad.tgz", "luajit.tgz", "vulkan-headers.tgz"},
    "openbor": {"providers/openbor.tgz", "patches.tgz"},
    "arcade": common_cores | core_inputs["fbneo"] | core_inputs["mame2003_plus"],
    "scummvm": common_cores | core_inputs["scummvm"],
    "scummvm-cjk": core_inputs["scummvm"],
    "scummvm-ultima": core_inputs["scummvm"],
    # Only the wrapper, config and microphone asset are shipped. Not DraStic.
    "ds": {"patches.tgz"},
    "dsperate": dsperate,
    "save-import": set(),
}
own = {
    "ds": ("tools/system/start_drastic.sh", "tools/system/drastic-save.c",
           "tools/system/drastic-slot.c", "tools/system/drastic-start.c"),
    "save-import": ("kernel/rocknix/provision/import_screen.py",),
    "portmaster-runtime": ("tools/system/portmaster-tools.sh", "tools/system/sdl-resolution.c"),
}

# Every regular core declaration follows its root and every subsource lock.
# arq_gba remains a base-system provider, not a separate part.
for owner, inputs in core_inputs.items():
    if owner in {"fbneo", "mame2003_plus", "scummvm", "arq_gba"}:
        continue
    name = "core-" + owner.replace("_", "-")
    assert name not in external, name
    external[name] = inputs | common_cores
    if owner == "onscripter":
        external[name].add("onscripter-deps.tar.xz")

titles = dict(line.split("\t") for line in (RECIPE / "parts.tsv").read_text().splitlines())
assert parts.keys() == titles.keys() == external.keys(), "part declaration coverage"
assert set(own) <= parts.keys()
assert (ROOT / "LICENSE").is_file() and (ROOT / "LICENSING.md").is_file()

def reviewed(names):
    for name in names:
        assert name in sources and name in reviews, name
        row = reviews[name]
        assert row["sha256"] == sources[name]["sha256"], name
        assert row["license"].strip() and row["evidence"], name
        # The SYSTEM notice collector must recognize this declaration;
        # label-only exceptions remain their existing explicit category.
        assert name not in notice["SKIP"], name

for part, names in external.items():
    assert names or part in own, part
    reviewed(names)
    for path in own.get(part, ()):
        assert (ROOT / path).is_file(), path

# Retain the one explicit core group that does not have a part of its own.
reviewed(core_inputs["arq_gba"] | common_cores)
print(f"ok: {len(parts)} part declarations and the integrated arq_gba source group")
