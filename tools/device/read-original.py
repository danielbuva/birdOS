#!/usr/bin/env python3
"""Say what an Anbernic card tells about its handheld. Opens the card for reading only.

    read-original.py IMAGE_OR_DEVICE [DIRECTORY]

Prints the partitions and, from every device tree in the first 2 GiB, the screen, its
pins, the buttons, the sticks' ADC, lid, motor, lights, sound, USB and second card slot.
With DIRECTORY it also writes each tree there, as the file and as text.
kernel/uboot-fast/check/boot0-dram.py reads the RAM settings from the same card. Work on
a copy, and start only a second copy: a system that starts writes to its own card.
"""
import hashlib
from pathlib import Path
import re
import struct
import sys

MAGIC = b"\xd0\x0d\xfe\xed"
LIMIT = 2 << 30
CHUNK = 16 << 20
# Vendor names and mainline's. "allwinner,pins" and pinctrl nodes follow the parts below.
PARTS = re.compile(r"lcd|panel|backlight|pwm|joy|adc|key|hall|lid|vib|motor|rumble|led|codec|audio|sound"
                   r"|hdmi|sdc|mmc|usbc|wlan|bt|battery|charger|axp|dcdc|dram", re.I)


def partitions(card):
    """(first sector, sectors, name) from a GPT, else from an MBR."""
    card.seek(0)
    head = card.read(1024)
    if head[512:520] == b"EFI PART":
        at, count, size = struct.unpack_from("<QII", head, 512 + 72)
        if not 128 <= size <= 4096 or count > 1024:
            return []
        card.seek(at*512)
        table = card.read((count*size + 511)//512*512)
        found = []
        for i in range(0, len(table) - size + 1, size):
            first, last = struct.unpack_from("<QQ", table, i + 32)
            if table[i:i + 16] != bytes(16) and i//size < count:
                found.append((first, last - first + 1, table[i + 56:i + 128].decode("utf-16-le", "replace").split("\0")[0]))
        return found
    if head[510:512] != b"\x55\xaa":
        return []
    found = []
    for i in range(446, 510, 16):
        kind, first, count = head[i + 4], *struct.unpack_from("<II", head, i + 8)
        if kind:
            found.append((first, count, f"type {kind:02x}"))
    return found


def trees(card, limit=LIMIT):
    """(offset, bytes) of every whole device tree. Reads whole blocks, as a raw device wants."""
    card.seek(0)
    at, kept, seen = 0, b"", set()
    while at < limit:
        block = card.read(CHUNK)
        if not block:
            break
        text, base = kept + block, at - len(kept)
        at += len(block)
        for match in re.finditer(re.escape(MAGIC), text):
            place = base + match.start()
            if place in seen:
                continue
            here = card.tell()
            card.seek(place//512*512)
            data = card.read(512*1024 + 4096)[place % 512:]
            card.seek(here)
            if len(data) < 40:
                continue
            size, nodes, strings, _, version = struct.unpack_from(">5I", data, 4)
            if version in (16, 17) and 128 <= size <= 512*1024 and nodes < size and strings < size and size <= len(data):
                seen.add(place)
                yield place, data[:size]
        kept = text[-3:]


def nodes(tree):
    """(path, [(name, value)]) in the tree's order."""
    _, _, at, strings = struct.unpack_from(">4I", tree)
    path, props, found = [], [], []
    while at + 4 <= len(tree):
        tag, = struct.unpack_from(">I", tree, at)
        at += 4
        if tag == 1:
            end = tree.index(b"\0", at)
            path.append(tree[at:end].decode("ascii", "replace"))
            at = (end + 4) & ~3
            props = []
            found.append(("/".join(path) or "/", props))
        elif tag == 2:
            path.pop()
        elif tag == 3:
            size, name = struct.unpack_from(">2I", tree, at)
            at += 8
            start = strings + name
            props.append((tree[start:tree.index(b"\0", start)].decode("ascii", "replace"), tree[at:at + size]))
            at = (at + size + 3) & ~3
        elif tag != 4:
            break
    return found


def shown(value):
    if not value:
        return ""
    parts = value.split(b"\0")
    if value.endswith(b"\0") and all(p and all(32 <= c < 127 for c in p) for p in parts[:-1]):
        return " = " + ", ".join(f'"{p.decode()}"' for p in parts[:-1])
    if len(value) % 4 == 0:
        return " = <" + " ".join(f"{x:#x}" if x > 9 else str(x) for x in struct.unpack(f">{len(value)//4}I", value)) + ">"
    return " = [" + value.hex(" ") + "]"


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    out = Path(sys.argv[2]) if len(sys.argv) == 3 else None
    if out:
        out.mkdir()
    with open(sys.argv[1], "rb", buffering=0) as card:
        print("Partitions (first sector, MiB, name):")
        for first, count, name in partitions(card):
            print(f"  {first:>10} {count/2048:>9.1f}  {name}")
        known = set()
        for place, tree in trees(card):
            digest = hashlib.sha256(tree).hexdigest()
            again = digest in known
            known.add(digest)
            print(f"\nTree at {place:#x}, {len(tree)} bytes, {digest[:16]}" + (": the same again" if again else ""))
            if again:
                continue
            try:
                found = nodes(tree)
            except (ValueError, IndexError, struct.error):
                print("  damaged")
                continue
            text = [f"{path}: {name}{shown(value)}" for path, props in found for name, value in props]
            if out:
                (out/f"{digest[:16]}.dtb").write_bytes(tree)
                (out/f"{digest[:16]}.txt").write_text("\n".join(text) + "\n")
            for line in text:
                path, _, rest = line.partition(": ")
                if path == "/" or PARTS.search(path.rsplit("/", 1)[-1]):
                    print("  " + line[:220])
        if not known:
            print("\nNo device tree in the first 2 GiB")


if __name__ == "__main__":
    main()
