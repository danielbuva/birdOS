#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Leave out of a finished device tree what Linux only reads to skip it.

    small_tree.py INPUT.dtb OUTPUT.dtb

Off until SMALL_TREE in card.py is 1. It runs last, on
the tree of one panel after every overlay and the HDMI choice, and removes:

- __symbols__, which only overlays use,
- nodes with status "disabled", with everything in them, unless a node that
  stays refers to them. A driver may follow such a reference and has to find
  "disabled" there, not nothing. The HDMI-off tree needs that,
- aliases of removed nodes.

Everything else keeps its order, names and values, so drivers find the
same devices in the same order. A reference is any 32-bit cell with the number
of a removed node, except where the property is known to hold something else
there. An unknown property can only keep a node too many. bird-boot and
U-Boot change /chosen, /memory, the panel and its supply, which are all enabled.
"""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "kernel/rocknix/provision"))
from board_tree import BEGIN, END, PROP, LAST, Node, read

DISABLED = b"disabled\0"
# Never a node's number: the standard's addresses, lines and cache sizes, and
# three drivers' own plain numbers.
PLAIN = {b"phandle", b"reg", b"ranges", b"dma-ranges", b"interrupts", b"d-cache-sets", b"i-cache-sets", b"cache-sets",
         b"playback_cma", b"capture_cma", b"tx_fifo_size", b"rx_fifo_size", b"button-adc-deadzone"}
# A node's number, then as many cells as that node says.
LISTS = {b"clocks": b"#clock-cells", b"assigned-clocks": b"#clock-cells", b"assigned-clock-parents": b"#clock-cells",
         b"resets": b"#reset-cells"}


def padded(data):
    return data + bytes(-len(data) % 4)


def write(root, reserved, cpu):
    strings, places, out = bytearray(), {}, bytearray()

    def node(item):
        out.extend(struct.pack(">I", BEGIN) + padded(item.name + b"\0"))
        for name, value in item.props:
            if name not in places:
                places[name] = len(strings)
                strings.extend(name + b"\0")
            out.extend(struct.pack(">3I", PROP, len(value), places[name]) + padded(value))
        for child in item.children:
            node(child)
        out.extend(struct.pack(">I", END))

    node(root)
    out.extend(struct.pack(">I", LAST))
    body = 40 + len(reserved)
    total = body + len(out) + len(strings)
    return struct.pack(">10I", 0xd00dfeed, total + -total % 4, body, body+len(out), 40, 17, 16, cpu, len(strings),
                       len(out)) + padded(reserved + bytes(out) + bytes(strings))


def references(name, value, numbers):
    """Every cell of a property that may be the number of a node."""
    if name in PLAIN or len(value) % 4:
        return
    cells = [cell for cell, in struct.iter_unpack(">I", value)]
    if name not in LISTS:
        yield from cells
        return
    at = 0
    while at < len(cells):
        yield cells[at]
        node = numbers.get(cells[at])
        size = node.get(LISTS[name]) if node else None
        if cells[at] and size is None:
            raise ValueError(f"cannot follow {name.decode()}")
        at += 1 + (struct.unpack(">I", size)[0] if size else 0)


def paths(node, at=b""):
    yield at or b"/", node
    for child in node.children:
        yield from paths(child, at + b"/" + child.name)


def shrink(blob):
    """The smaller tree, and the paths of the nodes that are gone."""
    root, reserved, cpu = read(blob)
    root.children = [n for n in root.children if n.name != b"__symbols__"]
    off = [n for n in root.all() if n.get(b"status") == DISABLED]
    numbers = {struct.unpack(">I", n.get(b"phandle"))[0]: n for n in root.all() if n.get(b"phandle")}
    owner = {}  # Number of a node in a disabled part: the outermost such part.
    for part in reversed(off):
        for node in part.all():
            if node.get(b"phandle"):
                owner[struct.unpack(">I", node.get(b"phandle"))[0]] = part
    gone = {id(n): n for n in off}

    def staying(node):
        yield node
        for child in node.children:
            if id(child) not in gone:
                yield from staying(child)

    changed = True
    while changed:
        changed = False
        for node in list(staying(root)):
            for name, value in node.props:
                for cell in references(name, value, numbers):
                    part = owner.get(cell)
                    if part is not None and id(part) in gone:
                        del gone[id(part)]
                        changed = True
    names = {path: node for path, node in paths(root)}
    lost = [path for path, node in names.items() if id(node) in gone]
    lost = [p for p in lost if not any(p.startswith(q + b"/") for q in lost)]
    for node in list(root.all()):
        node.children = [c for c in node.children if id(c) not in gone]
        if node.name == b"aliases":
            node.props = [(k, v) for k, v in node.props
                          if not any(v == p + b"\0" or v.startswith(p + b"/") for p in lost)]
    return write(root, reserved, cpu), [p.decode() for p in lost]


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    before = Path(sys.argv[1]).read_bytes()
    after, lost = shrink(before)
    Path(sys.argv[2]).write_bytes(after)
    print(f"{len(before)} to {len(after)} bytes, without {len(lost)} nodes: {' '.join(lost)}")
