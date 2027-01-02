"""Small external adapter for the real library indexer and optional full menu."""
import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys


def run_index(repo, card):
    output = subprocess.run(
        [sys.executable, "-B", str(repo / "bird-library-index.py"),
         "--no-normalize", "--no-patches", str(card)],
        capture_output=True, text=True, encoding="utf-8", check=True, timeout=180,
    )
    inventory = card / "Bird/library/inventory.tsv"
    catalog = card / "Bird/state/library.catalog"
    with inventory.open(encoding="utf-8", newline="") as f:
        rows = tuple(csv.DictReader(f, delimiter="\t"))
    assert catalog.is_file() and catalog.stat().st_size
    return rows, inventory.read_bytes(), catalog.read_bytes(), output.stdout


GUEST_INPUTS = ("BIRD_MENU_GUEST_KERNEL", "BIRD_MENU_GUEST_MODULES",
                "BIRD_MENU_EARLY_LAUNCHER", "BIRD_MENU_LATER_LAUNCHER")


def missing_guest_inputs():
    missing = [name for name in GUEST_INPUTS
               if not os.environ.get(name) or not Path(os.environ[name]).exists()]
    missing += [name for name in ("aarch64-linux-gnu-gcc", "qemu-system-aarch64",
                                 "cpio", "mke2fs") if not shutil.which(name)]
    modules = os.environ.get("BIRD_MENU_GUEST_MODULES")
    if modules:
        missing += [name for name in ("virtio_dma_buf.ko", "virtio-gpu.ko")
                    if not (Path(modules) / name).is_file()]
    return missing


def run_menu_catalog(repo, card, out):
    """Run the existing full standalone menu guest against generated catalog.

    The guest's own three original address placeholders Apple/Banana/Cherry
    are retained for its terminal-request existence checks. It does not run
    the requested content. Other catalog addresses are not provisioned in
    this minimal guest; this is a catalog-only request/picture witness.
    """
    args = [sys.executable, "-B", str(repo / "tools/frontend/check.py")]
    args += [str(Path(os.environ[name]).resolve()) for name in GUEST_INPUTS]
    args += [str(out), "aaaa=10", "--card",
             str(card / "Bird/state/library.catalog") + ":state/library.catalog"]
    base = os.environ.get("BIRD_MENU_GUEST_BASE")
    if base:
        args += ["--with", str(Path(base).resolve())]
    subprocess.run(args, check=True, timeout=360)
    lines = (out / "log.txt").read_text(encoding="utf-8").splitlines()
    paths = [line.removeprefix("GUEST asks for ") for line in lines
             if line.startswith("GUEST asks for ")]
    assert paths == ["/storage/roms/GBA/Apple.gba"] * 2, paths
    return len(paths), tuple(sorted(out.glob("*.png")))
