#!/usr/bin/env python3
"""Mock advisory-only checker results on a normal disposable FAT32 fixture.

No malformed input is presented to a filesystem tool. Only a mock repair
changes the independently extracted copy; the proof must reject extra
changes and still require a clean post-copy check.
"""
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from unittest.mock import patch

from fat_cut_check import ACCOUNTING, check_cut, digest, fsinfo_fields

if not shutil.which("mkfs.fat"):
    print("SKIP: mkfs.fat missing for normal FSInfo metadata fixture")
    raise SystemExit(77)


def reject(error_type, fn, match, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except error_type as error:
        assert match in str(error), str(error)
    else:
        raise AssertionError("accepted an unexpected accounting result")


with tempfile.TemporaryDirectory(prefix="fsinfo-proof-") as d:
    flash, data = Path(d) / "normal.fat", Path(d) / "data.fixture"
    with flash.open("xb") as f:
        f.truncate(64 << 20)
    subprocess.run(["mkfs.fat", "-F", "32", "-s", "1", flash],
                   check=True, stdout=subprocess.DEVNULL)
    # The companion check is mocked; this file is never passed to fsck.
    data.write_bytes(b"unchanged companion")
    before = digest(flash), digest(data)
    with flash.open("rb") as f:
        boot = f.read(512)
        bps = struct.unpack_from("<H", boot, 11)[0]
        primary, backup = struct.unpack_from("<HH", boot, 48)
        expected = [(primary * bps + 488, 8)]
        if backup not in (0, 0xffff):
            expected.append(((backup + primary) * bps + 488, 8))
        assert fsinfo_fields(f, flash.stat().st_size) == expected

    real_run = subprocess.run
    repairs, postchecks = [], []

    def checker(args, **kwargs):
        if args[0] == "cp":
            return real_run(args, **kwargs)
        if args[0] == "fsck.exfat":
            assert args[1:] == ["-n", data]
            return subprocess.CompletedProcess(args, 0, "", "")
        tool, mode, path = args
        assert tool == "fsck.fat"
        if path == flash:
            assert mode == "-n"
            return subprocess.CompletedProcess(args, 1, "mock advisory accounting status", "")
        assert isinstance(path, Path) and path.parent.parent == flash.parent
        assert path != flash
        if mode == "-a":
            repairs.append(path)
            assert digest(path) == before[0]
            # Synthetic correction on the scratch copy only. No real fsck
            # ever receives these test bytes; this tests the byte proof.
            if scenario != "unchanged":
                with path.open("r+b") as f:
                    for offset, count in expected:
                        f.seek(offset)
                        old = f.read(count)
                        f.seek(offset)
                        f.write(bytes([old[0] ^ 1]) + old[1:])
                    if scenario == "extra":
                        f.seek(-1, 2)
                        old = f.read(1)
                        f.seek(-1, 2)
                        f.write(bytes([old[0] ^ 1]))
            return subprocess.CompletedProcess(args, 0, "", "")
        assert mode == "-n" and kwargs["check"] is True
        postchecks.append(path)
        if scenario == "postcheck-fail":
            raise subprocess.CalledProcessError(1, args)
        return subprocess.CompletedProcess(args, 0, "", "")

    scenario = "accounting"
    with patch("subprocess.run", side_effect=checker):
        reject(ValueError, check_cut, "unexpected FAT32 damage", (flash, data))
        reject(ValueError, check_cut, "observation-only", (flash, data),
               allow_fsinfo=True, normalize=True)
        assert check_cut((flash, data), allow_fsinfo=True) == ACCOUNTING
        assert len(postchecks) == 1
        for scenario in ("extra", "unchanged"):
            reject(ValueError, check_cut, "unhandled FAT32 changes", (flash, data),
                   allow_fsinfo=True)
            assert len(postchecks) == 1
        scenario = "postcheck-fail"
        reject(subprocess.CalledProcessError, check_cut, "non-zero exit status",
               (flash, data), allow_fsinfo=True)
        assert len(postchecks) == 2
    assert (digest(flash), digest(data)) == before
    assert all(not path.exists() for path in repairs)
    assert list(sorted(Path(d).iterdir())) == list(sorted((flash, data)))
print("PASS mocked FSInfo accounting-only proof; originals unchanged, extra changes and failed postcheck rejected")
