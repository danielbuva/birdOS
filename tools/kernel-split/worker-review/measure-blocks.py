#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure independent, checked 128 KiB frames of an exact linked late span.
Host-only read-only analysis: no generated production payload or loader input.
"""
import argparse
import hashlib
from pathlib import Path
import runpy
import subprocess

from elftools.elf.elffile import ELFFile

BLOCK = 128 * 1024


def zstd(data, *flags):
    return subprocess.run(["zstd", "-q", *flags, "-c"], input=data,
                          capture_output=True, check=True).stdout


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    p.add_argument("elf", type=Path)
    a = p.parse_args()
    with a.elf.open("rb") as f:
        elf = ELFFile(f)
        s = {x.name: x["st_value"] for x in elf.get_section_by_name(".symtab").iter_symbols()}
    start, end = s["bird_late"]-s["_text"], s["bird_late_end"]-s["_text"]
    image = a.image.read_bytes()
    assert 0 < start < end <= len(image) and not (start | end) & 4095
    raw = image[start:end]
    change = runpy.run_path(str(Path(__file__).resolve().parents[3]/"kernel/bird-boot/branch.py"))["change"]
    transformed = change(image, 1)
    print("linked raw span", len(raw), "sha256", hashlib.sha256(raw).hexdigest())
    for label, data in (("raw", raw), ("branch", transformed[start:end])):
        chunks = [data[i:i+BLOCK] for i in range(0, len(data), BLOCK)]
        frames = [zstd(i, "-19", "-T1", "--check") for i in chunks]
        decoded = []
        for chunk, frame in zip(chunks, frames):
            # Trusted expected bytes come from the exact local linked image,
            # not metadata delivered with the untrusted compressed payload.
            digest = hashlib.sha256(chunk).digest()
            out = zstd(frame, "-d")
            assert len(out) == len(chunk) and hashlib.sha256(out).digest() == digest
            assert out == chunk
            decoded.append(out)
        joined = b"".join(decoded)
        if label == "branch":
            assert change(transformed[:start]+joined+transformed[end:], -1) == image
        else:
            assert joined == raw
        total = sum(map(len, frames))
        whole = len(zstd(data, "-19", "-T1", "--check"))
        # Size-only accounting, NOT an approved wire format: two lengths and
        # one expected digest per block, plus a bound digest for the whole.
        overhead = len(frames) * (8 + 32) + 32
        print(label, "blocks", len(frames), "largest frame", max(map(len, frames)),
              "whole", whole, "independent", total, "delta", total-whole,
              "illustrative descriptors", overhead,
              "total transfer ms E", round((total+overhead)/23800, 3))


if __name__ == "__main__":
    main()
