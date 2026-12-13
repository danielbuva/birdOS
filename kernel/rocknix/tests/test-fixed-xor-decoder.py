#!/usr/bin/env python3
"""Exercise the actual pinned U-Boot decoder across the canonical pair transition.

The shorter new frame must decode under the accepted larger bound before the
raw U-Boot sector is updated. This tests decoder behavior, not physical boot.
"""
from pathlib import Path
from importlib import import_module
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "kernel/uboot-fast"))
aligned = import_module("pack-aligned-lz4")
FIXTURE = ROOT / "kernel/rocknix/tests/fixtures/fixed-xor-decoder"
SOURCE = Path.home() / "rocknix-distribution-20260701/sources/u-boot-DDR4/u-boot-DDR4-v2026.01.tar.gz"
SOURCE_SHA = "03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654"
FRAME = Path(os.environ.get("BIRD_FIXED_XOR_FRAME", str(ROOT / "kernel/work/bird-fixed-xor-pair/KERNEL.lz4")))
KERNEL = Path(os.environ.get("BIRD_FIXED_XOR_KERNEL", str(ROOT / "kernel/work/rocknix-source-fixed-xor-a/build/Image")))
FRAME_SHA = "389491bcafc3e50e3e6ce24e3739c3c7c5c9d2a85a86bb4f5d13641a15f475b6"
KERNEL_SHA = "933a075505320a599006511005435061f494f95a369dfbdec793205393525b7a"
TRIM1_BUILD = ROOT / "kernel/work/rocknix-source-trim1-prescan-a/build"
TRIM1_AUTHORITY = ROOT / "kernel/rocknix/source-kernel-trim1-lz4.tsv"
MEMBERS = {
    "lib/lz4.c": "01670ab77447f119826efca6728f56026eafb075be621d79c4a8b9685a260862",
    "lib/lz4_wrapper.c": "a252d79509a30e0e47d8cd431453705fee69c94a69e466ff5b3346722c716ddf",
}

def exact(path, digest):
    assert path.is_file() and not path.is_symlink(), f"unsafe input: {path}"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"input changed: {path}"


def check_aligned_frame(directory, binary, environment):
    if not shutil.which("lz4") or not (TRIM1_BUILD / "lean-initramfs.cpio.zst").is_file():
        print("skip - lz4 or embedded Tier 1 archive unavailable for raw block test")
        return
    aligned.build(TRIM1_BUILD, directory)
    candidate = directory / "KERNEL.lz4"
    frame = candidate.read_bytes()
    image = (TRIM1_BUILD / "Image").read_bytes()
    archive = (TRIM1_BUILD / "lean-initramfs.cpio.zst").read_bytes()
    start = image.index(archive)
    end = start + len(archive)
    assert subprocess.check_output(["lz4", "-qdc", str(candidate)]) == image
    # Walk the independent blocks and check both addresses used by memcpy.
    cursor = len(aligned.HEADER)
    while True:
        size = int.from_bytes(frame[cursor:cursor + 4], "little")
        cursor += 4
        assert size, "missing raw archive block"
        if size & 0x80000000:
            count = size & 0x7fffffff
            offset = image.index(frame[cursor:cursor + count])
            assert cursor % 8 == offset % 8 == 0
            assert start <= offset < start + 4096 and offset + count == end & ~7
            break
        cursor += size
    subprocess.run([str(binary), str(candidate), str(TRIM1_BUILD / "Image"), "17563981"],
                   env=environment, check=True)


def main():
    for image in (b"missing", b"\x28\xb5\x2f\xfd" * 2):
        try:
            aligned.pack(image, b"\x28\xb5\x2f\xfd", b"")
        except ValueError as error:
            assert "one embedded" in str(error)
        else:
            raise AssertionError("missing or ambiguous archive accepted")
    if not all(path.is_file() for path in (SOURCE, FRAME, KERNEL)):
        print("Fixed-XOR actual U-Boot decoder: SKIP (exact artifacts unavailable)")
        return
    for path, digest in ((SOURCE, SOURCE_SHA), (FRAME, FRAME_SHA), (KERNEL, KERNEL_SHA)):
        exact(path, digest)
    with tempfile.TemporaryDirectory(prefix="bird-fixed-xor-decoder-") as temporary:
        work = Path(temporary) / "decoder"
        shutil.copytree(FIXTURE, work)
        with tarfile.open(SOURCE) as archive:
            for member, digest in MEMBERS.items():
                data = archive.extractfile("u-boot-2026.01/" + member).read()
                assert hashlib.sha256(data).hexdigest() == digest, "decoder source changed"
                (work / Path(member).name).write_bytes(data)
        binary = work / "proof"
        subprocess.run(["clang", "-O2", "-fsanitize=address,undefined", "-I" + str(work),
                        str(work / "lz4_wrapper.c"), str(work / "proof.c"), "-o", str(binary)], check=True)
        environment = os.environ.copy()
        environment["UBSAN_OPTIONS"] = "halt_on_error=1"
        environment["ASAN_OPTIONS"] = "halt_on_error=1"
        subprocess.run([str(binary), str(FRAME), str(KERNEL), "17565074"],
                       env=environment, check=True)
        if (TRIM1_BUILD / "KERNEL.lz4").is_file():
            authority = dict(line.split("\t") for line in TRIM1_AUTHORITY.read_text().splitlines())
            frame, kernel = TRIM1_BUILD / "KERNEL.lz4", TRIM1_BUILD / "Image"
            exact(frame, authority["kernel-sha256"])
            exact(kernel, authority["raw-kernel-sha256"])
            subprocess.run([str(binary), str(frame), str(kernel), "17563981"],
                           env=environment, check=True)
            check_aligned_frame(work / "aligned", binary, environment)
            patch = (ROOT / "kernel/uboot-fast/optional/0105-headroom.patch").read_bytes()
            start = patch.index(b"--- a/lib/lz4_wrapper.c")
            subprocess.run(["patch", "-p2", "-F0"], cwd=work, input=patch[start:], check=True)
            subprocess.run(["clang", "-O2", "-fsanitize=address,undefined", "-I" + str(work),
                            str(work / "lz4_wrapper.c"), str(work / "proof.c"), "-o", str(binary)], check=True)
            fixture = import_module("limit-fixture")
            limit = fixture.headroom.WINDOW
            data, packed = fixture.frame_at_size(kernel.read_bytes(), limit)
            (work / "max.frame").write_bytes(packed)
            (work / "max.Image").write_bytes(data)
            for src, reference in ((frame, kernel), (work / "max.frame", work / "max.Image")):
                subprocess.run([binary, src, reference, str(limit), str(limit)],
                               env=environment, check=True)
    print("Fixed-XOR actual U-Boot old/new bound decoder: PASS (ASan + UBSan)")

if __name__ == "__main__":
    main()
