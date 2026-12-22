"""Strict post-cut observation of disposable FAT32 and exFAT image files.

A dirty FAT flag is not a license to repair arbitrary filesystem damage.
Never pass a device or an owner image. The observed source images remain
unchanged unless the caller explicitly opts into dirty-byte normalization.
"""
import hashlib
from pathlib import Path
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
fat_duplicates = runpy.run_path(str(HERE.parents[2] / "bird-card-sync.py"))["fat_duplicates"]


def regular(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"not a regular disposable image: {path}")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_cut(disks, *, normalize=False):
    flash, data = map(Path, disks)
    regular(flash)
    regular(data)
    require(not fat_duplicates(str(flash)), "duplicate FAT short names after power cut")
    exfat = subprocess.run(["fsck.exfat", "-n", data], capture_output=True, text=True)
    require(exfat.returncode == 0, "unexpected exFAT damage: " + exfat.stdout + exfat.stderr)
    status = subprocess.run(["fsck.fat", "-n", flash], capture_output=True, text=True)
    if status.returncode == 0:
        return "clean"
    print(f"FAT read-only fsck status={status.returncode}\n{status.stdout}{status.stderr}", flush=True)
    with flash.open("rb") as f:
        prefix = f.read(66)
        require(status.returncode == 1 and len(prefix) == 66 and prefix[65] == 1 and
                prefix[22:24] == b"\0\0", "unexpected FAT32 damage: " + status.stdout + status.stderr)
        expected = hashlib.sha256(prefix[:65] + b"\0")
        for buf in iter(lambda: f.read(1 << 20), b""):
            expected.update(buf)
    # Only the separately created scratch copy may be passed to fsck -a.
    with tempfile.TemporaryDirectory(prefix="fat-dirty-check-", dir=flash.parent) as work:
        checked = Path(work) / "checked.fat"
        if sys.platform.startswith("linux"):
            subprocess.run(["cp", "--reflink=auto", "--sparse=always", flash, checked], check=True)
        else:
            shutil.copyfile(flash, checked)
        result = subprocess.run(["fsck.fat", "-a", checked], capture_output=True, text=True)
        require(result.returncode in (0, 1) and digest(checked) == expected.hexdigest(),
                "unhandled FAT32 changes after interruption: " + status.stdout + status.stderr +
                result.stdout + result.stderr)
        subprocess.run(["fsck.fat", "-n", checked], check=True, stdout=subprocess.DEVNULL)
        if normalize:
            checked.replace(flash)  # caller's explicitly disposable volume copy only
    return "FAT dirty bit only"
