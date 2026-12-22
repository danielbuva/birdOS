#!/usr/bin/env python3
"""Copy one explicitly identified legacy RetroArch file into a v1 profile."""
import argparse
from pathlib import Path
import re

from relocate import (CORE_FILES, check, copy_file, digest, profile, publish_copy, safe, save_kind,
                      staged_file, sync_parents)


def import_save(root, title, source, rom_sha, file_sha, *, core_file=None, core_sha=None,
                info_sha=None, state_format=1, apply=False, checkpoint=lambda: None):
    base = save_kind(source.name, Path(title).stem)
    if base == "States" or info_sha is not None:
        check(core_file is not None, "expected the target core")
        match = re.fullmatch(r"([a-zA-Z0-9_]+)_libretro\.so", core_file.name)
        check(match, "unexpected core name")
        check(CORE_FILES.get(source.suffix, match.group(1)) == match.group(1),
              "unexpected core for this save")
        base += "/"+match.group(1)
        if info_sha is not None:
            check(all(re.fullmatch("[0-9a-f]{64}", key or "") for key in (core_sha, info_sha)),
                  "expected the reviewed core and metadata digests")
            base += "_p2" + (f"_s{state_format}" if base.startswith("States") else "")
    else:
        check(core_file is None and core_sha is None, "unexpected core for sidecar")

    def verify_inputs():
        profile(root)
        rom = safe(root, "ROMS/"+title)
        check("/" in title and rom.is_file() and rom.stat().st_size > 0
              and digest(rom).hex() == rom_sha, "different game")
        check(source.is_file() and not source.is_symlink() and source.stat().st_size > 0
              and digest(source).hex() == file_sha, "missing or changed backup")
        if core_file is not None:
            check(core_file.is_file() and digest(core_file).hex() == core_sha, "different core build")
            if info_sha is not None:
                info = core_file.with_suffix(".info")
                check(not core_file.is_symlink() and core_file.stat().st_size and not info.is_symlink()
                      and info.is_file() and info.stat().st_size and digest(info).hex() == info_sha,
                      "different provider metadata")
        return safe(root, f"{base}/{title}/{source.name}")

    dest = verify_inputs()
    if dest.exists():
        check(dest.is_file() and digest(dest).hex() == file_sha, "destination conflict")
        if apply:
            sync_parents(root, dest)
        return dest
    if apply:
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Keep the unpublished file outside the title so an interrupted
        # import cannot introduce an unknown save into a later move.
        with staged_file(dest.parent.parent, ".bird-import-") as (out, staged):
            copy_file(source, out)
            checkpoint()
            verify_inputs()
            check(not staged.is_symlink() and staged.is_file() and digest(staged).hex() == file_sha,
                  "copy failed")
            publish_copy(root, staged, dest)
            check(digest(dest).hex() == file_sha, "failed readback")
    return dest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("title", help="exact path under ROMS, including the system folder")
    p.add_argument("source", type=Path, help="one verified backup file")
    p.add_argument("rom_sha", help="SHA-256 of the game at the source")
    p.add_argument("file_sha", help="SHA-256 of the save at the source")
    p.add_argument("--core-file", type=Path, help="target core for snapshots or a managed import")
    p.add_argument("--core-sha", help="SHA-256 of the reviewed core (must match the writer for snapshots)")
    p.add_argument("--info-sha", help="also require this .info SHA-256 to target the managed pair")
    p.add_argument("--state-format", type=int, default=1,
                   help="the target core's number in tools/system/state-formats.tsv")
    p.add_argument("--apply", action="store_true")
    try:
        print(import_save(**vars(p.parse_args())))
    except (OSError, ValueError) as error:
        p.exit(1, f"import_save: {error}\n")
