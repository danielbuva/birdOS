"""Strict post-cut observation of disposable FAT32 and exFAT image files.

A dirty FAT flag is not a license to repair arbitrary filesystem damage.
Never pass a device or an owner image. The observed source images remain
unchanged unless the caller explicitly opts into dirty-byte normalization.
The optional FSInfo accounting proof is observation-only. So is allow_lost: a
cut between a file's block mark and its name leaves a block nobody owns. That
is the safe order, and birdOS's own check of BIRD at each start collects it.
"""
import hashlib
import os
from pathlib import Path
import re
import runpy
import shutil
import stat
import struct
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


DIRTY = "FAT dirty bit only"
# Accounting may include clearing the same dirty flag; DIRTY means no
# accounting fields changed.
ACCOUNTING = "FAT FSInfo accounting only"


def fsinfo_fields(source, size):
    """Return only validated FAT32 reserved-sector accounting field ranges."""
    source.seek(0)
    boot = source.read(512)
    if len(boot) != 512 or boot[510:512] != b"\x55\xaa" or boot[22:24] != b"\0\0":
        return ()
    bps = struct.unpack_from("<H", boot, 11)[0]
    reserved = struct.unpack_from("<H", boot, 14)[0]
    info, backup = struct.unpack_from("<HH", boot, 48)
    if bps not in (512, 1024, 2048, 4096) or not 0 < info < reserved or reserved * bps > size:
        return ()

    def info_offset(sector):
        source.seek(sector * bps)
        record = source.read(512)
        if (len(record) != 512 or
                record[:4] != b"RRaA" or record[484:488] != b"rrAa" or
                record[508:512] != b"\0\0\x55\xaa"):
            return None
        # The two advisory counters, not the signature or reserved bytes.
        return sector * bps + 488

    primary = info_offset(info)
    if primary is None:
        return ()
    fields = [(primary, 8)]
    if backup not in (0, 0xffff):
        # Accept a backup FSInfo only if the declared backup boot has the
        # same BPB and its distinct companion sector has the full signatures.
        if backup == info or backup + info >= reserved:
            return ()
        source.seek(backup * bps)
        copy = source.read(512)
        if len(copy) != 512 or copy[510:512] != b"\x55\xaa" or copy[11:64] != boot[11:64]:
            return ()
        secondary = info_offset(backup + info)
        if secondary is None:
            return ()
        fields.append((secondary, 8))
    return fields


def accounting_only(flash, checked, checked_digest):
    """Exact digest equivalence except known dirty byte and validated FSInfo fields."""
    size = flash.stat().st_size
    if checked.stat().st_size != size:
        return False
    with flash.open("rb") as original, checked.open("rb") as repaired:
        fields = fsinfo_fields(original, size)
        if not fields:
            return False
        original.seek(0)
        expected = hashlib.sha256()
        changed = False
        for offset, count in [(65, 1), *fields]:
            while original.tell() < offset:
                buf = original.read(min(1 << 20, offset - original.tell()))
                if not buf:
                    return False
                expected.update(buf)
            old = original.read(count)
            repaired.seek(offset)
            new = repaired.read(count)
            if len(old) != count or len(new) != count:
                return False
            if offset == 65:
                if old not in (b"\0", b"\1") or new != b"\0":
                    return False
            else:
                changed |= old != new
            expected.update(new)
        for buf in iter(lambda: original.read(1 << 20), b""):
            expected.update(buf)
    return changed and expected.hexdigest() == checked_digest


# All that fsck.fat may say about a volume that only lost track of a few blocks.
LOST_SAYS = re.compile("|".join((
    r"fsck\.fat .*",
    r"There are differences between boot sector and its backup\.",
    r"This is mostly harmless\. Differences: \(offset:original/backup\)",
    r"\s*65:01/00", r"\s*Not automatically fixing this\.",
    r"Reclaimed (\d+) unused clusters? \(\d+ bytes\)(?: in \d+ chains?)?\.",
    r"Dirty bit is set\. Fs was not properly unmounted and some data may be corrupt\.",
    r"\s*Automatically removing dirty bit\.",
    r"Free cluster summary wrong \(\d+ vs\. really \d+\)", r"\s*Auto-correcting\.",
    r"\*\*\* Filesystem was changed \*\*\*", r"Writing changes\.", r"Leaving filesystem unchanged\.",
    r".*: \d+ files, \d+/\d+ clusters", "")))
LOST_MOST = 64  # An ordinary cut loses one or two. More would add up over updates.


def fat_files(image):
    """Every file on a FAT image but what fsck.fat collected, by content."""
    with tempfile.TemporaryDirectory(dir=image.parent) as work:
        subprocess.run(["mcopy", "-s", "-n", "-i", image, "::/", work], check=True,
                       env=dict(os.environ, MTOOLS_SKIP_CHECK="1"), stdout=subprocess.DEVNULL)
        return {str(f.relative_to(work)): digest(f) for f in Path(work).rglob("*")
                if f.is_file() and not re.fullmatch(r"FSCK\d{4}\.REC", f.name, re.I)}


def lost_only(flash, checked, says):
    """How many blocks were lost, if nothing else is wrong. Otherwise 0."""
    found = [LOST_SAYS.fullmatch(line) for line in says.splitlines()]
    lost = max((int(m[1]) for m in found if m and m[1]), default=0)
    return lost if all(found) and lost <= LOST_MOST and fat_files(flash) == fat_files(checked) else 0


def check_cut(disks, *, normalize=False, allow_fsinfo=False, allow_lost=False):
    require(not (normalize and allow_lost), "lost blocks are observation-only")
    require(not (normalize and allow_fsinfo), "FSInfo accounting proof is observation-only")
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
        require(status.returncode == 1 and len(prefix) == 66 and
                (prefix[65] == 1 or (allow_fsinfo and prefix[65] == 0)) and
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
        diagnostic = ("unhandled FAT32 changes after interruption: " + status.stdout + status.stderr +
                      result.stdout + result.stderr)
        require(result.returncode in (0, 1), diagnostic)
        actual = digest(checked)
        if prefix[65] == 1 and actual == expected.hexdigest():
            classification = DIRTY
        elif allow_lost and (lost := lost_only(flash, checked, status.stdout + result.stdout)):
            classification = f"FAT dirty bit and {lost} lost cluster" + "s"*(lost > 1)
        else:
            require(allow_fsinfo and accounting_only(flash, checked, actual), diagnostic)
            classification = ACCOUNTING
        subprocess.run(["fsck.fat", "-n", checked], check=True, stdout=subprocess.DEVNULL)
        if normalize:
            checked.replace(flash)  # caller's explicitly disposable volume copy only
    return classification
