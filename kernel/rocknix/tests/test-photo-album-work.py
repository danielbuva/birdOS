#!/usr/bin/env python3
"""Q6b: actual positive album name scan and allocation counts; no decoding."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: native album scan needs Linux and compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-album-work-") as tmp:
    temp = Path(tmp)
    exe = temp / "album"
    subprocess.run([CC, "-std=gnu11", "-O2", "-ffunction-sections",
                    "-fdata-sections", "-Wl,--gc-sections", "-I", ROOT / "apps/kit",
                    "-o", exe, Path(__file__).with_name("photo-album-work-host.c")], check=True)
    for n, count in ((1,4000),(1000,1)):
        folder = temp / f"case{n}"
        folder.mkdir()
        if n == 1:
            for i in range(count):
                (folder / f"Original{i:04d}.png").touch()
        else:
            for i in range(n):
                album = folder / f"Album {i:04d}"
                album.mkdir()
                (album / "Original.png").touch()
        subprocess.run([exe, folder, str(n), str(count)], check=True, timeout=20)

    # Actual discovery, with all supported image kinds and ordinary sidecars.
    folder = temp / "mixed"
    folder.mkdir()
    for n, suffix in enumerate((".JPG", ".jpeg", ".PnG", ".HEIC", ".hEiF", ".WEBP", ".gif", ".BmP",
                                ".txt", ".pdf", ".webm", ".json", ".zip", ".mp3", ".mp4")):
        (folder / f"Original album image {n:02}{suffix}").touch()
    subprocess.run([exe, folder, "1", "8"], check=True, timeout=10)

    # Legal path near this app's existing 1024-byte display/path limit;
    # one ordinary filename fits and one is longer than the app supports.
    folder = temp / "long"
    folder.mkdir()
    while len(str(folder)) < 1010:
        room = 1010 - len(str(folder))
        if room == 1:
            raise AssertionError("cannot construct exact path with empty segment")
        size = min(180, room - 1)
        if room - size == 2:
            size -= 1
        folder = folder / ("a" * size)
        folder.mkdir()
    assert len(str(folder)) == 1010
    (folder / "ok.png").touch()
    (folder / "Original descriptive picture filename.png").touch()
    subprocess.run([exe, folder, "1", "1"], check=True, timeout=10)
