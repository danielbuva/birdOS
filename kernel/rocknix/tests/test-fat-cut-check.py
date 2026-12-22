#!/usr/bin/env python3
"""Real disposable clean/dirty images; reject extra normalization changes."""
import shutil
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from fat_cut_check import check_cut, digest


for tool in ("mkfs.fat", "mkfs.exfat", "fsck.fat", "fsck.exfat"):
    if not shutil.which(tool):
        print(f"SKIP: {tool} missing for disposable filesystem check")
        raise SystemExit(77)


def reject(fn, match, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except ValueError as error:
        assert match in str(error), str(error)
    else:
        raise AssertionError("accepted an unexpected normalization")


with tempfile.TemporaryDirectory(prefix="fat-cut-check-test-") as d:
    flash, data = Path(d)/"fat.img", Path(d)/"data.img"
    for path, command in ((flash, ["mkfs.fat", "-F", "32", "-s", "1"]),
                          (data, ["mkfs.exfat"])):
        with path.open("xb") as f:
            f.truncate(64 << 20)
        subprocess.run([*command, path], check=True, stdout=subprocess.DEVNULL)
    base = digest(flash), digest(data)
    assert check_cut((flash, data)) == "clean"
    assert (digest(flash), digest(data)) == base
    # Mark a freshly created disposable FAT32 image unclean. This is the
    # single known boot-sector state already handled by the guest lab.
    with flash.open("r+b") as f:
        f.seek(65)
        assert f.read(1) == b"\0"
        f.seek(65)
        f.write(b"\x01")
    dirty = digest(flash)
    assert dirty != base[0]
    assert check_cut((flash, data)) == "FAT dirty bit only"
    assert digest(flash) == dirty and digest(data) == base[1]

    real_run = subprocess.run

    def extra_change(args, **kwargs):
        result = real_run(args, **kwargs)
        if args[:2] == ["fsck.fat", "-a"]:
            # Simulate an additional repair on the second scratch copy; not
            # malformed filesystem input or a modification of the original.
            checked = Path(args[2])
            assert checked != flash
            with checked.open("r+b") as f:
                f.seek(-1, 2)
                b = f.read(1)
                f.seek(-1, 2)
                f.write(bytes([b[0] ^ 1]))
        return result

    with patch("subprocess.run", side_effect=extra_change):
        reject(check_cut, "unhandled FAT32 changes", (flash, data), normalize=True)
    assert digest(flash) == dirty and digest(data) == base[1]
    assert check_cut((flash, data), normalize=True) == "FAT dirty bit only"
    assert (digest(flash), digest(data)) == base
    link = Path(d)/"link"
    link.symlink_to(flash)
    reject(check_cut, "not a regular disposable image", (link, data))
    print("Clean and dirty-only real disposable volumes; extra changes rejected; originals retained")
