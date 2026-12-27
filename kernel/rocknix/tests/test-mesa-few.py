#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Less work before a program's first shader and window (docs/MESA_FIRST.md): off, whole when switched on, every function reachable."""
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
compose = (SYSTEM / "compose.sh").read_text()
assert re.findall(r"^mesa_few=(.*)$", compose, re.M) in (["0"], ["1"])
assert compose.count("if [[ $mesa_few = 1 && $1 != *armhf ]]; then") == 2  # the fingerprint and the copy
assert "/recipe/mesa-few-{builtins,configs,steps}.patch" in compose
for name in ("few-builtins", "few-configs", "few-steps", "ready"):
    text = (SYSTEM / f"mesa-{name}.patch").read_text()
    head, _, body = text.partition("\n---\n")
    assert head and re.match(r"--- a/src/\S+\n\+\+\+ b/src/", body), name
    # A hunk whose counts are wrong is cut off by patch without a word.
    for old, new, part in re.findall(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@.*\n((?:[ +\-\\].*\n|\n)*?)(?=@@ |--- a/|\Z)", body, re.M):
        lines = part.splitlines()
        assert sum(x[:1] in ("", " ", "-") for x in lines) == int(old or 1), name
        assert sum(x[:1] in ("", " ", "+") for x in lines) == int(new or 1), name
builtins = (SYSTEM / "mesa-few-builtins.patch").read_text()
# Whoever looks for a built-in function has to go through get(), or finds nothing. get() itself looks twice.
added = [line for line in builtins.splitlines() if line.startswith("+") and "symbols->get_function(" in line]
removed = [line for line in builtins.splitlines() if line.startswith("-") and "symbols->get_function(" in line]
assert len(added) == 2 and len(removed) == 18, (len(added), len(removed))

part = compose[compose.index("    if [[ $mesa_few = 1 && $1 != *armhf ]]; then\n        cp"):compose.index("    cp /recipe/sdl2-wayland.patch")]
assert re.findall(r"^mesa_ready=(.*)$", compose, re.M) in (["0"], ["1"])
assert compose.count("if [[ $mesa_ready = 1 && $1 != *armhf ]]; then") == 2
few = ["0120-bird-few-builtins.patch", "0121-bird-few-configs.patch", "0122-bird-few-steps.patch"]
for switch, ready, side, names in (("0", "0", "system", []), ("1", "0", "system", few), ("1", "1", "system", few + ["0125-bird-ready.patch"]), ("1", "1", "armhf", [])):
    with tempfile.TemporaryDirectory() as d:
        package = Path(d) / "fresh/package/mesa3d"
        package.mkdir(parents=True)
        subprocess.run(["bash", "-euc", f"mesa_few={switch} mesa_ready={ready}\n" + part.replace("/recipe/", f"{SYSTEM}/"), "compose.sh", side], cwd=d, check=True)
        assert sorted(f.name for f in package.iterdir()) == names
# Only sets that were tested together get through.
guard = compose[compose.index("case $mesa_repairs$mesa_few$mesa_counted$mesa_ready in"):]
guard = guard[:guard.index("esac") + 4]
passed = [f"{n:04b}" for n in range(16) if not subprocess.run(["bash", "-euc", "mesa_repairs=$1 mesa_few=$2 mesa_counted=$3 mesa_ready=$4\n" + guard, "guard", *f"{n:04b}"], stderr=subprocess.DEVNULL).returncode]
assert passed == ["0000", "1000", "1111"], passed
# The lists of programs: what the core reads at a game's start, numbers and nothing else.
lines = (SYSTEM / "n64-programs/gliden64.keys").read_text().splitlines()
assert lines[0] == "0x00000005" and int(lines[2], 16) == len(lines) - 3 == len(set(lines[3:]))
assert all(re.fullmatch(r"0x[23][0-9a-f]{15}", x) for x in lines[3:])
lines = (SYSTEM / "n64-programs/gln64.keys").read_text().splitlines()
assert lines[0] == "gliden64-combiner-keys 00000002" and len(set(lines)) == len(lines)
assert all(re.fullmatch(r"00[0-9a-f]{14} [0-9a-f]", x) for x in lines[1:])
# One switch: the emulator names the files, its host is kept, and only then image.sh makes them. The names agree.
cores = (SYSTEM / "cores.sh").read_text()
assert re.findall(r"^n64_ready=(.*)$", cores, re.M) in (["0"], ["1"]) and cores.count("if (( n64_ready )); then") == 2
image, console, build = ((SYSTEM / name).read_text() for name in ("image.sh", "console.sh", "build.sh"))
assert '-o "$work/pack/n64-host"' in cores and "[[ -x /work/cores/core-mupen64plus-next/n64-host ]]" in image
assert '"$dest/n64-ready"' in image and "usr/lib/n64-ready" in console and "--tmpfs /storage" in build
patch, maker = (SYSTEM / "parallel-ready.patch").read_text(), (SYSTEM / "n64-ready.sh").read_text()
for plugin in ("gliden64", "gln64"):
    assert f'"/usr/lib/n64-ready/{plugin}"' in patch and plugin in maker.partition("for plugin in ")[2].splitlines()[0]
print("PASS: a program makes only the built-in functions it calls, and only when switched on")
