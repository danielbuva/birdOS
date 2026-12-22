#!/usr/bin/env python3
"""Check the existing layout-A file assembler without Docker, loopbacks or a card.

Needs Linux with clang, mtools, dosfstools, exfatprogs and sfdisk on PATH,
and FATtools in the Python environment. Images are sparse and disposable.
"""
import hashlib
import os
from pathlib import Path
import struct
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
from image import assemble_files, empty_data
from layout import geometry
from payload import run, stage_source_loader

# Deliberately not a bootable loader. No captured card data is an input.
LOADER = b"birdOS synthetic raw-loader readback\n" * 128


def fill(work, image, start, card):
    """Do what the first start does on a larger card, then check DATA alone."""
    os.truncate(image, card*512)
    run("clang", "-O1", "-DBIRD_GROW_HOST", ROOT/"launcher/bird-grow.c", "-o", work/"bird-grow")
    run(work/"bird-grow", image, "-")
    with image.open("rb") as f, (work/"grown.img").open("wb") as out:
        table = f.read(512)
        assert struct.unpack_from("<II", table, 470) == (start, card - start)
        out.truncate((card - start)*512)
        at = start*512
        while True:
            try:
                at = os.lseek(f.fileno(), at, os.SEEK_DATA)
            except OSError:  # no data left
                break
            end = os.lseek(f.fileno(), at, os.SEEK_HOLE)
            while at < end:
                block = os.pread(f.fileno(), min(1 << 20, end - at), at)
                os.pwrite(out.fileno(), block, at - start*512)
                at += len(block)
    run("fsck.exfat", "-n", work/"grown.img")


def check(parent, sectors, boot_mib, card=0):
    """card: total sectors of a larger card that a growable image must fill."""
    with tempfile.TemporaryDirectory(prefix="bird-card-image-", dir=parent) as directory:
        work = Path(directory)
        (work/"boot").mkdir()
        (work/"boot"/"notice.txt").write_text("Synthetic layout fixture only\n")
        roms = empty_data(work, "A")/"ROMS"
        # Folder names a tester sees in docs/INSTALL.md, never menu labels.
        assert all((roms/name).is_dir() for name in ("GB", "FC", "PS", "Ports", "bios"))
        assert not (roms/"GAME BOY").exists()
        parts = geometry("A", sectors, boot_mib=boot_mib)
        bird, data = parts["BIRD"], parts["DATA"]
        output = work/"fixture.img"
        raw = work/"uboot.bin"
        with raw.open("wb") as f:
            f.truncate((bird.start - 16)*512 + 1)
        try:
            assemble_files(work, parts, output, host_fs=True)
        except ValueError as e:
            if str(e) != "loader does not fit before BIRD":
                raise
        else:
            raise AssertionError("overlong loader was accepted")
        assert not (work/"data.img").exists() and not output.exists()
        raw.unlink()
        source = work/"standalone.bin"
        source.write_bytes(LOADER)
        try:
            stage_source_loader(source, "0"*64, raw, bird.start)
        except ValueError as e:
            if str(e) != "source loader SHA-256 differs":
                raise
        else:
            raise AssertionError("wrong source loader SHA-256 was accepted")
        assert not raw.exists()
        stage_source_loader(source, hashlib.sha256(LOADER).hexdigest(), raw, bird.start)
        populated = assemble_files(work, parts, output, host_fs=True, grow=bool(card))
        assert output.stat().st_size == sectors*512
        with output.open("rb") as f:
            table = f.read(512)
            assert table[510:] == b"\x55\xaa"
            assert struct.unpack_from("<II", table, 454) == (bird.start, bird.length)
            assert struct.unpack_from("<II", table, 470) == (data.start, data.length)
            # Re-read the entire raw reservation, including both untouched gaps.
            prefix = f.read(bird.start*512 - 512)
            expected = bytearray(len(prefix))
            offset = (16 - 1)*512
            expected[offset:offset + len(LOADER)] = LOADER
            assert prefix == expected
            f.seek(data.start*512 + 3)
            assert f.read(8) == b"EXFAT   "
        assert data.start + data.length == sectors
        if card:
            fill(work, output, data.start, card)
        print(f"PASS {sectors} sectors, {boot_mib} MiB BIRD, populated {populated} bytes", flush=True)


if __name__ == "__main__":
    parent = os.environ.get("BIRD_IMAGE_TEST_TMP")
    check(parent, 15_625_000 - 1, 128)
    check(parent, 500_000_000 - 2049, 192)
    check(parent, (144 + 2048)*2048, 128, card=500_170_752)
