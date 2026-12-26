# SPDX-License-Identifier: GPL-2.0-or-later
"""Inputs for host tours. The runner owns one empty folder per invocation."""
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import tempfile


def once(name, inputs, create):
    """Build in private. Two tours starting together see only a finished copy."""
    shared = Path(os.environ["BIRD_TEST_FIXTURES"])
    key = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
    result = shared / f"{name}-{key}"
    if not result.exists():
        with result.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not result.exists():
                with tempfile.TemporaryDirectory(dir=shared) as tmp:
                    new = Path(tmp) / "new"
                    create(new)
                    new.rename(result)
    return result


def copy_card(card, inputs, create):
    shutil.copytree(once("card", inputs, create), card, symlinks=True)


def dress(card, library):
    """Exercise the usual image decoder and table writer with generated PNG files."""
    art = Path("bird-data/Bird/app-files/scraper")

    def make_tables(base):
        from PIL import Image

        numbers = {(row["folder"], row["cover"]): i for i, row in enumerate(library.games())}

        def cover(folder, name):
            i = numbers[folder, name]
            w, h = ((160, 208), (208, 160), (208, 208))[i % 3]
            pixels = bytes(c % 256 for y in range(h) for x in range(w)
                           for c in (x + 5*i, 7*y + 13*i, (x//13 ^ y//11)*55 + i))
            out = io.BytesIO()
            Image.frombytes("RGB", (w, h), pixels).save(out, "PNG")
            return out.getvalue()

        library.dress(base, read=cover)

    tables = once("covers", (), make_tables) / art
    # A look may have added tables for other systems or an older second copy.
    shutil.copytree(tables, card / art, dirs_exist_ok=True)
    for table in tables.glob("*.a"):
        (card / art / table.with_suffix(".b").name).unlink(missing_ok=True)
