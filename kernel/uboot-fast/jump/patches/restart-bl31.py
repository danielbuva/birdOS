#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Let a restart work while a watchdog is already running.

TF-A's sunxi_system_reset() sets the shortest timeout but never reloads the
counter, which Linux and U-Boot do. A counter already past the new limit can
miss it, and the unit stays dark. This reloads it. The five words come from
the message after a failed reset, so nothing moves. Runs after quiet-bl31.
"""
import hashlib
from pathlib import Path
import struct
import sys

QUIET = "68d1d8d46f4d7bf62250fb3925ec7537156d2010a72c9b5d0e66d217d263050a"
RESTART = "1b540370fce84d45cf0606d3cef8dc777dfd5851b1beed0cd9f6affcf8a2a79f"
SITE = 0x7cc4    # after CFG and MODE, x0 is the CFG register, 0x030090b4
BEFORE = (0x52807d00,    # mov w0, #1000
          0x97fff3c8,    # bl mdelay
          0xd0000000, 0x91270000, 0x9400001b)    # "PSCI: System reset failed"
AFTER = (0x528295e1,     # mov w1, #0x14af
         0xb81fc001,     # stur w1, [x0, #-4]: CTRL, reload
         0x52807d00,     # mov w0, #1000
         0x97fff3c6,     # bl mdelay
         0xd503201f)     # nop


def swap(image, digest, old, new):
    if hashlib.sha256(image).hexdigest() != digest:
        raise ValueError("restart-bl31 needs the BL31 that quiet-bl31 makes")
    if struct.unpack_from("<5I", image, SITE) != old:
        raise ValueError("unexpected code in sunxi_system_reset")
    result = bytearray(image)
    struct.pack_into("<5I", result, SITE, *new)
    return bytes(result)


def restart(image):
    result = swap(image, QUIET, BEFORE, AFTER)
    if hashlib.sha256(result).hexdigest() != RESTART:
        raise ValueError("unexpected BL31")
    return result


def undo(image):
    """The quiet BL31 this one was made from, for the checks written for it."""
    return swap(image, RESTART, AFTER, BEFORE)


if __name__ == "__main__":
    sys.stdout.buffer.write(restart(Path(sys.argv[1]).read_bytes()))
