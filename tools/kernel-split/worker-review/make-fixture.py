#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Make exactly the documented single-block guest diagnostic input.
Only the exact reviewed local fixture Image is accepted. No release artifact.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess

from elftools.elf.elffile import ELFFile


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("image", "elf", "tree"):
        p.add_argument(arg, type=lambda x: Path(x).resolve())
    a = p.parse_args()
    data = a.image.read_bytes()
    assert hashlib.sha256(data).hexdigest() == "b5ed29f325698ef3a6c9a54ad2d758141c203f9cf7be28ba8bf13ff4f76911b3"
    with a.elf.open("rb") as f:
        e = ELFFile(f)
        s = {x.name: x["st_value"] for x in e.get_section_by_name(".symtab").iter_symbols()}
    off, end = s["bird_late"]-s["_text"], s["bird_late_end"]-s["_text"]
    assert 0 < off < end <= len(data) and off+131072 <= end
    raw = data[off:off+131072]
    digest = hashlib.sha256(raw).digest()
    assert digest.hex() == "a52160239a84b6a2e144fcc6d4bbeec93915b704e5ab0d26d3f180b099e44532"
    frame = subprocess.run(["zstd", "-q", "-19", "-T1", "--check", "-c"], input=raw,
                           check=True, capture_output=True).stdout
    assert len(frame) == 55061
    (a.tree/"arch/arm64/kernel/bird-entry-probe.zst").write_bytes(frame)
    header = "#define BIRD_TEST_OUTPUT_LEN 131072\nstatic const u32 bird_test_sha[8] = {" + \
             ", ".join("0x%08xu" % v for v in struct.unpack(">8I", digest)) + "};\n"
    (a.tree/"arch/arm64/mm/bird-entry-probe-data.h").write_text(header)
    print("private test block", len(raw), "packed", len(frame), "raw SHA", digest.hex())


if __name__ == "__main__":
    main()
