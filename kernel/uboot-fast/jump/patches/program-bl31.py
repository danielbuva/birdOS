#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Let BL31 run a program that the system hands over (program-bl31.S), for deep sleep.

Nothing in BL31 moves and it doesn't grow: the code goes into 392 zero bytes that
the linker left in front of the exception vectors, and one instruction in the
handler of standard calls branches there. PSCI calls, so power off and restart,
branch away before it. Runs after restart-bl31.
"""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

RESTART = "1b540370fce84d45cf0606d3cef8dc777dfd5851b1beed0cd9f6affcf8a2a79f"
PROGRAM = "9b847da47aaabc689826be66ba4960049736568f09cea9e901100a84c769827e"
HOLE, END = 0x8680, 0x8800          # the vectors begin at END
SITE = 0x7174                       # std_svc_smc_handler: not PSCI
BEFORE = 0x529fe021                 # mov w1, #0xff01


def code(*defines):
    """The bytes of program-bl31.S."""
    cross = os.environ.get("CROSS_COMPILE", "aarch64-linux-gnu-")
    with tempfile.TemporaryDirectory() as tmp:
        made = Path(tmp) / "program"
        subprocess.run([cross + "gcc", "-c", f"-DBACK={SITE + 4 - HOLE}", *defines, "-o", f"{made}.o",
                        Path(__file__).resolve().with_suffix(".S")], check=True)
        subprocess.run([cross + "objcopy", "-O", "binary", "-j", ".text", f"{made}.o", made], check=True)
        return made.read_bytes()


def program(image, *defines):
    if hashlib.sha256(image).hexdigest() != RESTART:
        raise ValueError("program-bl31 needs the BL31 that restart-bl31 makes")
    added = code(*defines)
    if any(image[HOLE - 8:END]) or len(added) > END - HOLE or struct.unpack_from("<I", image, SITE) != (BEFORE,):
        raise ValueError("unexpected BL31 around the hole or the call")
    result = bytearray(image)
    result[HOLE:HOLE + len(added)] = added
    struct.pack_into("<I", result, SITE, 0x14000000 | (HOLE - SITE) >> 2)
    if not defines and hashlib.sha256(result).hexdigest() != PROGRAM:
        raise ValueError(f"unexpected BL31 {hashlib.sha256(result).hexdigest()}")
    return bytes(result)


def undo(image):
    """The BL31 this one was made from, for the checks written for it."""
    if hashlib.sha256(image).hexdigest() != PROGRAM:
        raise ValueError("not the BL31 that program-bl31 makes")
    result = bytearray(image)
    result[HOLE:END] = bytes(END - HOLE)
    struct.pack_into("<I", result, SITE, BEFORE)
    return bytes(result)


if __name__ == "__main__":
    sys.stdout.buffer.write(program(Path(sys.argv[1]).read_bytes()))
