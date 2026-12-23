#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Write the small device tree that the first stage puts behind bird-boot.

    tree.py FILE

BL31 reads it, nothing else. It looks for the power chip there, which PSCI's power off needs later,
and adds its own reserved memory. U-Boot proper's 35 KB tree has the same node
at i2c@7081400/pmic@34. bird-boot brings Linux's tree itself.
"""
import struct
import sys

NODES = ("", {"model": "Anbernic RG34XX-SP", "#address-cells": 2, "#size-cells": 2}, [
    ("i2c@7081400", {"compatible": "allwinner,sun50i-h616-i2c", "#address-cells": 1, "#size-cells": 0}, [
        ("pmic@34", {"compatible": "x-powers,axp717", "reg": 0x34}, [])])])


def tree():
    strings, out = bytearray(), bytearray()

    def padded(data):
        return data.ljust(len(data) + 3 & ~3, b"\0")

    def node(name, props, children):
        out.extend(struct.pack(">I", 1) + padded(name.encode() + b"\0"))
        for key, value in props.items():
            value = struct.pack(">I", value) if isinstance(value, int) else value.encode() + b"\0"
            key = key.encode() + b"\0"
            at = strings.find(key)
            if at < 0:
                at = len(strings)
                strings.extend(key)
            out.extend(struct.pack(">3I", 3, len(value), at) + padded(value))
        for child in children:
            node(*child)
        out.extend(struct.pack(">I", 2))

    node(*NODES)
    out.extend(struct.pack(">I", 9))
    body = 40 + 16    # header, then an empty table of reserved memory
    total = body + len(out) + len(strings)
    head = struct.pack(">10I", 0xd00dfeed, total + 3 & ~3, body, body + len(out), 40, 17, 16, 0, len(strings), len(out))
    return padded(head + bytes(16) + bytes(out) + bytes(strings))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], "wb") as file:
        file.write(tree())
