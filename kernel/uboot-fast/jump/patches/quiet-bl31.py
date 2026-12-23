#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Suppress four boot notices in the pinned H616 TF-A 2.12.0 image.

Changing LOG_LEVEL would also remove diagnostics and move unrelated code.
Keep the entire reference layout and the missing-DTB notice. This is a
build step on a fresh copy of ROCKNIX's verified BL31.
"""
import hashlib
from pathlib import Path
import struct
import sys

REFERENCE = "431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673"
QUIET = "68d1d8d46f4d7bf62250fb3925ec7537156d2010a72c9b5d0e66d217d263050a"
CALLS = {
    0x1548: "bl31_main: build version",
    0x155c: "bl31_main: build date",
    0x1658: "bl31_platform_setup: SoC",
    0x16cc: "bl31_platform_setup: model",
}


def quiet(image):
    if hashlib.sha256(image).hexdigest() != REFERENCE:
        raise ValueError("quiet-bl31 needs the exact ROCKNIX 20260701 BL31")
    result = bytearray(image)
    for offset, notice in CALLS.items():
        call, = struct.unpack_from("<I", image, offset)
        if call != (0x94000000 | ((0x7d40 - offset) >> 2)):  # BL tf_log
            raise ValueError(f"unexpected BL31 call at {notice}")
        struct.pack_into("<I", result, offset, 0xd503201f)  # NOP
    if hashlib.sha256(result).hexdigest() != QUIET:
        raise ValueError("unexpected quiet BL31")
    return bytes(result)


if __name__ == "__main__":
    sys.stdout.buffer.write(quiet(Path(sys.argv[1]).read_bytes()))
