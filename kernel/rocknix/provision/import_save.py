#!/usr/bin/env python3
"""Copy one explicitly identified legacy RetroArch file into a v1 profile."""
import argparse
import os
from pathlib import Path
import re
import shutil
import tempfile

from relocate import safe, digest, check, sync


def import_save(root, title, source, rom_sha, file_sha, *, core_file=None, core_sha=None,
                apply=False, checkpoint=lambda: None):
    check(root.is_dir() and not root.is_symlink(), "expected an exclusive DATA directory")
    check(safe(root, "Bird/state/save-profile").read_bytes() == b"bird-saves-v1\n", "wrong profile")
    rom = safe(root, "ROMS/"+title)
    check("/" in title and rom.is_file() and digest(rom).hex() == rom_sha, "different game")
    check(source.is_file() and not source.is_symlink() and source.stat().st_size > 0
          and digest(source).hex() == file_sha, "missing or changed backup")
    check(source.name.startswith(rom.stem+"."), "different title stem")
    suffix = source.name[len(rom.stem):]
    if re.fullmatch(r"\.state([0-9]+|\.auto)?", suffix):
        check(core_file is not None, "state requires the target core")
        match = re.fullmatch(r"([a-zA-Z0-9_]+)_libretro\.so", core_file.name)
        check(match and core_file.is_file() and digest(core_file).hex() == core_sha,
              "different core build")
        base = "States/"+match.group(1)
    else:
        check(suffix in (".srm", ".rtc") and core_file is None and core_sha is None,
              "unrecognized save format")
        base = "Saves"
    dest = safe(root, f"{base}/{title}/{source.name}")
    if dest.exists():
        check(dest.is_file() and digest(dest).hex() == file_sha, "destination conflict")
        return dest
    if apply:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as work:
            staged = Path(work)/"copy"
            with source.open("rb") as src, staged.open("xb") as out:
                shutil.copyfileobj(src, out)
                out.flush()
                os.fsync(out.fileno())
            check(digest(staged).hex() == file_sha, "failed copy")
            checkpoint()
            check(not os.path.lexists(dest), "destination changed")
            staged.rename(dest)
            sync(dest.parent)
            check(digest(dest).hex() == file_sha, "failed readback")
    return dest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("title", help="exact path under ROMS, including the system folder")
    p.add_argument("source", type=Path, help="one verified backup file")
    p.add_argument("rom_sha", help="SHA-256 of the game at the source")
    p.add_argument("file_sha", help="SHA-256 of the save at the source")
    p.add_argument("--core-file", type=Path, help="installed target core for snapshots")
    p.add_argument("--core-sha", help="SHA-256 of the source core for snapshots")
    p.add_argument("--apply", action="store_true")
    print(import_save(**vars(p.parse_args())))
