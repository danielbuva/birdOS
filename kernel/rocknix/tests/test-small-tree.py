#!/usr/bin/env python3
"""small_tree.py keeps every node somebody can reach, and everything about it."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"tools/system"))
import small_tree
from small_tree import DISABLED, Node
from board_tree import named, panel, read

cells = lambda *n: struct.pack(f">{len(n)}I", *n)


def node(name, *children, **props):
    made = Node(name.encode())
    made.props = [(k.replace("_", "-").replace("NUMBER", "#").encode(), v) for k, v in props.items()]
    made.children = list(children)
    return made


off = dict(status=DISABLED)
tree = node("",
    node("aliases", serial0=b"/soc/uart@0\0", serial1=b"/soc/uart@1\0", spi0=b"/soc/bus@4/flash@0\0"),
    node("chosen", stdout_path=b"serial0\0"),
    node("soc",
        node("clock@9", phandle=cells(1), NUMBERclock_cells=cells(1)),
        # 2 to 5 are clock lines and addresses here, not nodes.
        node("uart@0", phandle=cells(20), clocks=cells(1, 2, 1, 3), reg=cells(4, 5), status=b"okay\0", odd=b"abc"),
        node("uart@1", phandle=cells(2), **off),
        node("i2c@2", node("chip@34", phandle=cells(4)), phandle=cells(3), **off),
        node("bus@4", node("flash@0", phandle=cells(5), status=b"okay\0"), **off),
        node("screen@0", port=cells(6)),
        # A screen that is switched off, but which the driver visits, and what it names itself.
        node("hdmi@6", node("port@0", phandle=cells(6), remote=cells(7)), **off),
        node("connector", node("port@0", phandle=cells(7)), **off)),
    node("__symbols__", uart0=b"/soc/uart@0\0"))
table = struct.pack(">4Q", 0x40000000, 0x1000, 0, 0)
before = small_tree.write(tree, table, 3)
assert small_tree.write(*small_tree.read(before)) == before
after, lost = small_tree.shrink(before)
assert lost == ["/soc/uart@1", "/soc/i2c@2", "/soc/bus@4"], lost
root, reserved, cpu = small_tree.read(after)
assert (reserved, cpu) == (table, 3)
old = {path: n.props for path, n in small_tree.paths(small_tree.read(before)[0])}
new = {path: n.props for path, n in small_tree.paths(root)}
assert new.pop(b"/aliases") == [(b"serial0", b"/soc/uart@0\0")]
assert all(old[path] == props for path, props in new.items())
assert [p for p in old if p in new] == list(new)
assert {p for p in old if p not in new} == {b"/aliases", b"/__symbols__", b"/soc/uart@1", b"/soc/i2c@2",
                                          b"/soc/i2c@2/chip@34", b"/soc/bus@4", b"/soc/bus@4/flash@0"}
assert small_tree.shrink(after) == (after, [])

for damaged in (b"", b"\0"*64, before[:len(before)//2]):
    try:
        small_tree.shrink(damaged)
    except (ValueError, struct.error, IndexError):
        continue
    raise AssertionError("read a damaged tree")


def refused(check, blob):
    try:
        check(blob)
    except ValueError:
        return
    raise AssertionError("accepted an ambiguous or damaged tree")


for offset, value in ((8, 0), (12, 48), (16, 0), (32, len(before)), (36, 4)):
    refused(read, before[:offset] + cells(value) + before[offset+4:])

# The actual compatible list identifies the screen. A label, an overlay
# symbol and even a compatible string on another node say nothing about it.
def board(*children):
    return small_tree.write(node("", *children), bytes(16), 0)


original, revised, bus = b"anbernic,rg34xx-sp-panel\0", b"anbernic,rg34xx-sp-v2-panel\0", b"panel-mipi-dpi-spi\0"
old = node("panel", compatible=original+bus)
new = node("screen", compatible=revised+bus)
assert panel(board(old)) == b"original"
assert panel(board(new, node("other", compatible=original))) == b"revised"
twice = node("panel", compatible=original+bus)
twice.props.append((b"compatible", revised+bus))
for blob in (board(old, new), board(twice), board(node("other", label=original+bus)),
             board(node("panel", compatible=original+revised+bus)), board(node("panel", compatible=bus)),
             board(node("panel", compatible=original+bus[:-1])), board(old)[:-2], board(new) + bytes(256 << 10)):
    refused(panel, blob)
word = b"bird.panel=original"
line = b"  APPEND x " + word
assert named(b"  APPEND quiet\n") is None
assert named(line + b"\n") == b"original"
full = b"  APPEND " + word + b" " + b"x" * (1022 - len(word))
assert named(full) == b"original"
for bad in (word, line.lower(), line+b" ", line+b"\r", line+b"\tquiet", line+b"\\", line+b" $x",
            line+b"\n"+line, line+b" "+word, full+b"x"):
    refused(named, bad)
print("small tree tests passed")
