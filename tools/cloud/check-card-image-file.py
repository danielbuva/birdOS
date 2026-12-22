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
from payload import stage_source_loader

# Deliberately not a bootable loader. No captured card data is an input.
LOADER = b"birdOS synthetic raw-loader readback\n" * 128


def check(parent, sectors, boot_mib):
    with tempfile.TemporaryDirectory(prefix="bird-card-image-", dir=parent) as directory:
        work = Path(directory)
        (work/"boot").mkdir()
        (work/"boot"/"notice.txt").write_text("Synthetic layout fixture only\n")
        empty_data(work, "A")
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
        populated = assemble_files(work, parts, output, host_fs=True)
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
        print(f"PASS {sectors} sectors, {boot_mib} MiB BIRD, populated {populated} bytes", flush=True)


if __name__ == "__main__":
    parent = os.environ.get("BIRD_IMAGE_TEST_TMP")
    check(parent, 15_625_000 - 1, 128)
    check(parent, 500_000_000 - 2049, 192)
