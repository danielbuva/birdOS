# SPDX-License-Identifier: GPL-2.0-or-later
"""Read the board tree as written by dtc, after the overlays and the HDMI choice."""
import re
import struct

BEGIN, END, PROP, NOP, LAST = 1, 2, 3, 4, 9


class Node:
    def __init__(self, name):
        self.name, self.props, self.children = name, [], []

    def get(self, name):
        return dict(self.props).get(name)

    def all(self):
        yield self
        for child in self.children:
            yield from child.all()


def read(blob):
    """The root node, the reserved memory table and the boot CPU."""
    if len(blob) < 40:
        raise ValueError("short device tree")
    magic, size, at, strings, table, version, older, cpu, names, body = struct.unpack_from(">10I", blob)
    end = at + body
    if (magic != 0xd00dfeed or version != 17 or older > 17 or at % 4 or table % 8 or
            not 40 <= table < at < end <= strings <= strings + names <= size <= len(blob)):
        raise ValueError("expected a version 17 device tree")
    for stop in range(table, at - 15, 16):
        if blob[stop:stop+16] == bytes(16):
            reserved = blob[table:stop+16]
            break
    else:
        raise ValueError("reserved memory table has no end")

    open_nodes, root = [], None
    while at + 4 <= end:
        kind, = struct.unpack_from(">I", blob, at)
        at += 4
        if kind == BEGIN and len(open_nodes) < 64:
            zero = blob.index(b"\0", at, end)
            node = Node(blob[at:zero])
            at = (zero + 4) & ~3
            if open_nodes:
                open_nodes[-1].children.append(node)
            elif root is None and not node.name:
                root = node
            else:
                raise ValueError("invalid device tree root")
            open_nodes.append(node)
        elif kind == PROP and at + 8 <= end and open_nodes and not open_nodes[-1].children:
            length, offset = struct.unpack_from(">2I", blob, at)
            at += 8
            if at + length > end or offset >= names:
                raise ValueError("damaged device tree property")
            name = blob[strings+offset:blob.index(b"\0", strings+offset, strings+names)]
            open_nodes[-1].props.append((name, blob[at:at+length]))
            at += length + (-length % 4)
        elif kind == END and open_nodes:
            open_nodes.pop()
        elif kind == LAST and root is not None and not open_nodes and at == end:
            return root, reserved, cpu
        elif kind != NOP:
            break
    raise ValueError("damaged device tree")


def panel(blob):
    """The model of the single SPI panel, as bird_panel_which reads it in START."""
    if len(blob) > 256 << 10:  # tree_read, TREE_ROOM / 2
        raise ValueError("device tree too large for START")
    models = {b"anbernic,rg34xx-sp-panel": b"original", b"anbernic,rg34xx-sp-v2-panel": b"revised"}
    found = None
    for node in read(blob)[0].all():
        values = [value for name, value in node.props if name == b"compatible"]
        if not values:
            continue
        if len(values) != 1 or not values[0].endswith(b"\0"):
            raise ValueError("damaged compatible list")
        names = values[0].split(b"\0")
        if b"panel-mipi-dpi-spi" not in names:
            continue
        matches = [models[name] for name in names if name in models]
        if found or len(matches) != 1:
            raise ValueError("expected one supported panel")
        found = matches[0]
    if not found:
        raise ValueError("missing panel")
    return found


def named(selector):
    """The optional panel word, exactly once on the APPEND line or absent."""
    words = [word for word in selector.split() if word.partition(b"=")[0] == b"bird.panel"]
    if not words:
        return None
    # choice.c uses uppercase, one space and printable ASCII. It needs room
    # for a final NUL in the 1024 bytes of choice.arguments.
    lines = re.findall(rb"(?m)^ *APPEND (.*)$", selector)
    if (len(words) != 1 or len(lines) != 1 or not re.fullmatch(rb"[!-~][ -~]{0,1022}", lines[0])
            or lines[0].endswith(b" ") or b"$" in lines[0] or b"\\" in lines[0]
            or words[0] not in lines[0].split(b" ")
            or words[0] not in (b"bird.panel=original", b"bird.panel=revised")):
        raise ValueError("expected one bird.panel word on the APPEND line")
    return words[0].split(b"=")[1]
