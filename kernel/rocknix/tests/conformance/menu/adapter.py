"""Produce original menu catalogues and optionally run the existing external guest checker."""
import csv
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def make_card(repo, target, spec):
    """Generate the actual catalogue from dummy path fixtures, outside the launcher."""
    games = target / "ROMS" / spec["system"]
    games.mkdir(parents=True)
    for name in spec["games"]:
        (games / (name + ".gba")).write_bytes(("Original address-only fixture: " + name).encode("utf-8"))
    state = target / "Bird/state"
    state.mkdir(parents=True)
    for leaf, field in (("favorites.txt", "favorites"), ("recent.txt", "recent")):
        data = "".join(f"/storage/roms/{spec['system']}/{name}.gba\n" for name in spec[field])
        (state / leaf).write_text(data, encoding="utf-8")
    subprocess.run([sys.executable, "-B", str(repo / "bird-library-index.py"),
                    "--no-normalize", "--no-patches", str(target)],
                   check=True, capture_output=True, timeout=60)
    with (target / "Bird/library/inventory.tsv").open(encoding="utf-8") as file:
        return [r["relative_path"] for r in csv.DictReader(file, delimiter="\t")]


GUEST_INPUTS = ("BIRD_MENU_GUEST_KERNEL", "BIRD_MENU_GUEST_MODULES",
                "BIRD_MENU_EARLY_LAUNCHER", "BIRD_MENU_LATER_LAUNCHER")


def missing_guest_inputs():
    missing = [name for name in GUEST_INPUTS
               if not os.environ.get(name) or not Path(os.environ[name]).exists()]
    missing += [name for name in ("aarch64-linux-gnu-gcc", "qemu-system-aarch64", "cpio", "mke2fs")
                if not shutil.which(name)]
    module_path = os.environ.get("BIRD_MENU_GUEST_MODULES")
    if module_path:
        missing += [name for name in ("virtio_dma_buf.ko", "virtio-gpu.ko")
                    if not (Path(module_path) / name).is_file()]
    return missing


def run_terminal_requests(repo, work, cases):
    """Use the established frontend checker; only run menu, never request target."""
    selected = [c["existing_checker"] for c in cases if "existing_checker" in c]
    arguments = [sys.executable, "-B", str(repo / "tools/frontend/check.py")]
    arguments += [str(Path(os.environ[name]).resolve()) for name in GUEST_INPUTS]
    out = work / "existing-checker"
    arguments.append(str(out))
    arguments += [f"{c['keys']}={c['exit']}" for c in selected]
    base = os.environ.get("BIRD_MENU_GUEST_BASE")
    if base:
        arguments += ["--with", str(Path(base).resolve())]
    subprocess.run(arguments, check=True, timeout=360)
    lines = (out / "log.txt").read_text(encoding="utf-8").splitlines()
    observed = [line.removeprefix("GUEST asks for ") for line in lines
                if line.startswith("GUEST asks for ")]
    expected = [c["path"] for c in selected for _ in range(2)]
    assert observed == expected, (observed, expected)
    return len(observed)
