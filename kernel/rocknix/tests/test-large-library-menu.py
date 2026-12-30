#!/usr/bin/env python3
"""Original 14,000-entry catalogue, exact native menu row and path comparisons."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
cc = shutil.which("clang")
if not cc or sys.platform != "linux":
    print("SKIP: native large-library menu requires clang and Linux")
    sys.exit(77)

# Identical display names in different systems intentionally retain distinct
# ordinary paths. Some names exceed the visible title window but remain valid.
systems = (("GAME BOY", "GB", "gb"), ("GAME BOY ADVANCE", "GBA", "gba"),
           ("GAME BOY COLOR", "GBC", "gbc"), ("SNES", "SNES", "sfc"))
with tempfile.TemporaryDirectory(prefix="bird-large-library-menu-") as tmp:
    at = Path(tmp)
    roms = at / "roms"
    inventory = at / "inventory.tsv"
    expected = at / "expected.tsv"
    with inventory.open("w", encoding="utf-8") as inv, expected.open("w", encoding="utf-8") as exp:
        inv.write("section\tcategory\tdisplay_name\trelative_path\tlauncher\tcore\n")
        for system, folder, suffix in systems:
            exp.write(system + "\n")
            rows = []
            for i in range(3500):
                name = f"ORIGINAL STORY {i:04d}"
                if i % 11 == 0:
                    name += " A VERY LONG ORIGINAL TITLE FOR THE FICTIONAL HANDHELD LIBRARY"
                relative = f"{folder}/{name}.{suffix}"
                if i in (1, 2):
                    name = "ORIGINAL STORY SHARED TITLE"
                    relative = f"{folder}/Collection {i}/{name}.{suffix}"
                path = roms / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()  # empty path fixture, not a game or a ROM payload
                rows.append((name, relative))
            for name, relative in sorted(rows):
                inv.write(f"PLAY\t{system}\t{name}\tROMS/{relative}\t-\t-\n")
                exp.write(f"{name}\t/storage/roms/{relative}\n")
    header = at / "catalog.h"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-catalog.py",
                    "--from-inventory", inventory, "--output", header], check=True)
    scanned = at / "scanned.h"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-catalog.py",
                    roms, "--output", scanned], check=True)
    assert scanned.read_bytes() == header.read_bytes(), "directory and inventory disagree"
    exe = at / "host"
    subprocess.run([cc, "-std=gnu11", "-O1", "-w", "-ffunction-sections", "-fdata-sections",
                    "-Wl,--gc-sections", f'-DBIRD_CATALOG_HEADER="{header}"',
                    Path(__file__).with_name("large-library-menu-host.c"), "-o", exe], check=True)
    subprocess.run([exe, expected], check=True, timeout=30)
