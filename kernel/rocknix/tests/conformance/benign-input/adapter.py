"""Complete offline CLI readers and ordinary library index entry point."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[5]


def build(work):
    cc = os.environ.get("CC") or shutil.which("cc")
    assert cc
    radio, tv = ROOT / "apps/radio", ROOT / "apps/tv"
    for name, sources in (
        ("radio", [radio / "radio-cli.c", radio / "radio-data.c", radio / "radio-player.c"]),
        ("tv", [tv / "tv-cli.c", tv / "list.c", tv / "guide.c", radio / "radio-data.c"]),
    ):
        subprocess.run([cc, "-std=gnu11", "-O2", "-I", radio, "-I", tv,
                        "-o", work / name, *sources, "-lm"], check=True, timeout=90)


def empty_readers(work, fixtures):
    a = subprocess.run([work / "radio", "parse", "stations", fixtures / "empty-stations.csv"],
                       capture_output=True, text=True, timeout=10)
    b = subprocess.run([work / "tv", "list", fixtures / "empty.m3u"],
                       capture_output=True, text=True, timeout=10)
    return (a.returncode, a.stdout), (b.returncode, b.stdout)


def catalogue(card):
    subprocess.run([sys.executable, "-B", ROOT / "bird-library-index.py",
                    "--no-normalize", "--no-patches", card], check=True,
                   capture_output=True, text=True, timeout=60)
    return card / "Bird/library/inventory.tsv"
