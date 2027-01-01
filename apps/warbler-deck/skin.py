#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Makes the fixed block Warbler draws from (skin.h), from our own skin or a .wsz.

  skin.py OUT [SKIN.wsz]

A .wsz is a zip of pictures that a person downloaded from somewhere, so it is
read as hostile: nothing is unpacked to the card, sizes are bounded before
anything is read, and only uncompressed or run-length BMPs are understood.
A sheet that is missing or bad keeps our own. It runs only when a skin is
chosen, never at start.
"""
import array
import os
import pathlib
import re
import signal
import struct
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))        # python3 -I leaves the script's folder out

SHEETS = [(name, int(w), int(h)) for name, w, h in
          re.findall(r"SHEET\((\w+), (\d+), (\d+)\)", (HERE / "skin.h").read_text())]
MAGIC = 0x314B5357
FILE_MAX = 4 << 20              # the .wsz
MEMBER_MAX = 2 << 20            # one file inside it
TOTAL_MAX = 8 << 20             # everything read from it
MEMBERS_MAX = 300
SIDE_MAX = 1024


def bmp(data):
    """(width, height, pixels) of a BMP, or ValueError."""
    if len(data) < 54 or data[:2] != b"BM":
        raise ValueError("not a BMP")
    start, header = struct.unpack_from("<I", data, 10)[0], struct.unpack_from("<I", data, 14)[0]
    if header < 40:
        raise ValueError("old BMP header")
    width, height, _planes, bits, packing = struct.unpack_from("<iiHHI", data, 18)
    used = struct.unpack_from("<I", data, 46)[0]
    upward, height = height > 0, abs(height)
    if not (0 < width <= SIDE_MAX and 0 < height <= SIDE_MAX):
        raise ValueError("size")
    if bits not in (1, 4, 8, 24, 32) or not (packing == 0 or (packing, bits) in ((1, 8), (3, 32))):
        raise ValueError("kind")
    palette = []
    if bits <= 8:
        count = used if 0 < used <= 1 << bits else 1 << bits
        for i in range(count):
            at = 14 + header + i * 4
            entry = data[at:at + 3]
            if len(entry) < 3:
                break
            palette.append(entry[0] | entry[1] << 8 | entry[2] << 16)
    palette += [0] * (256 - len(palette))
    pixels = array.array("I", bytes(4 * width * height))
    if packing == 1:
        x = y = 0
        at = start
        while at + 1 < len(data) and y < height:
            count, value = data[at], data[at + 1]
            at += 2
            row = height - 1 - y if upward else y
            if count:
                for i in range(min(count, width - x)):
                    pixels[row * width + x + i] = palette[value]
                x += count
            elif value == 0:
                x, y = 0, y + 1
            elif value == 1:
                break
            elif value == 2:
                if at + 1 >= len(data):
                    break
                x, y = x + data[at], y + data[at + 1]
                at += 2
            else:
                run = data[at:at + value]
                for i, index in enumerate(run[:max(0, width - x)]):
                    pixels[row * width + x + i] = palette[index]
                x += value
                at += value + (value & 1)
        return width, height, pixels
    stride = (width * bits + 31) // 32 * 4
    for y in range(height):
        row = data[start + y * stride:start + (y + 1) * stride]
        if len(row) < (width * bits + 7) // 8:
            break                       # a cut file keeps what it has
        out = (height - 1 - y if upward else y) * width
        for x in range(width):
            if bits == 24:
                color = row[x * 3] | row[x * 3 + 1] << 8 | row[x * 3 + 2] << 16
            elif bits == 32:
                color = row[x * 4] | row[x * 4 + 1] << 8 | row[x * 4 + 2] << 16
            elif bits == 8:
                color = palette[row[x]]
            else:
                color = palette[row[x * bits // 8] >> (8 - bits - x * bits % 8) & ((1 << bits) - 1)]
            pixels[out + x] = color
    return width, height, pixels


def read_archive(path):
    """The files of a .wsz that Warbler knows, by lower-case name without folders."""
    if os.path.getsize(path) > FILE_MAX:
        raise ValueError("the skin file is over 4 MB")
    wanted = {name.lower() + ".bmp" for name, _, _ in SHEETS} | {"nums_ex.bmp", "viscolor.txt", "pledit.txt"}
    found, total = {}, 0
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        if len(members) > MEMBERS_MAX:
            raise ValueError("too many files inside")
        for member in members:
            name = member.filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
            if name not in wanted or name in found:
                continue
            if member.file_size > MEMBER_MAX or member.flag_bits & 1:
                continue
            try:
                with archive.open(member) as source:
                    data = source.read(MEMBER_MAX + 1)
            except Exception:           # a broken or unknown compression: keep ours
                continue
            total += len(data)
            if len(data) > MEMBER_MAX or total > TOTAL_MAX:
                raise ValueError("unpacks to too much")
            found[name] = data
    return found


def colours(skin, files):
    text = files.get("viscolor.txt", b"").decode("latin-1")
    for i, line in enumerate(text.splitlines()[:24]):
        match = re.match(r"\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})", line)
        if match:
            r, g, b = (min(255, int(v)) for v in match.groups())
            skin["vis"][i] = r << 16 | g << 8 | b
    # Line by line: one search over the whole text took hours on a file of empty lines.
    keys = ["normal", "current", "normalbg", "selectedbg"]
    for line in files.get("pledit.txt", b"").decode("latin-1").splitlines()[:1000]:
        key, _, value = line[:200].partition("=")
        key, match = key.strip().lower(), re.match(r"\s*#?([0-9a-fA-F]{6})\b", value)
        if key in keys and match:
            skin["list"][keys.index(key)] = int(match.group(1), 16)


def load(path=None, skin=None):
    """Our own skin, with what a .wsz at path brings laid over it."""
    if skin is None:
        import own_skin
        skin = own_skin.draw()
    if path is None:
        return skin
    files = read_archive(path)
    used = 0
    for name, width, height in SHEETS:
        data = files.get(name.lower() + ".bmp")
        if name == "NUMBERS" and "nums_ex.bmp" in files:
            data = files["nums_ex.bmp"]
        if data is None:
            continue
        try:
            w, h, pixels = bmp(data)
        except (ValueError, struct.error, IndexError):
            continue
        sheet = skin["sheets"][name]
        for y in range(min(h, height)):
            n = min(w, width)
            sheet[y * width:y * width + n] = pixels[y * w:y * w + n]
        used += 1
    if not used:
        raise ValueError("no pictures of a skin in this file")
    colours(skin, files)
    return skin


def block(skin):
    pixels = sum(w * h for _, w, h in SHEETS)
    out = array.array("I", [MAGIC, pixels, *skin["vis"], *skin["list"]])
    for name, width, height in SHEETS:
        assert len(skin["sheets"][name]) == width * height, name
        out.extend(skin["sheets"][name])
    if sys.byteorder != "little":
        out.byteswap()
    return out.tobytes()


def built_in():
    """A private copy of the sheets shipped with the player, ready to change."""
    path = HERE / "own.skin"
    if sys.byteorder != "little" or not path.is_file():
        return None
    pixels = sum(w * h for _, w, h in SHEETS)
    data = bytearray(4 * (30 + pixels))
    try:
        with path.open("rb") as f:
            if f.readinto(data) != len(data) or f.read(1):
                return None
    except OSError:
        return None
    words = memoryview(data).cast("I")
    if words[0] != MAGIC or words[1] != pixels:
        return None
    sheets, at = {}, 30
    for name, w, h in SHEETS:
        sheets[name] = words[at:at + w * h]
        at += w * h
    return data, {"vis": words[2:26], "list": words[26:30], "sheets": sheets}


def write(out, source=None):
    base = built_in() if source is not None else None
    if base is None:
        data = block(load(source))
    else:
        data, skin = base
        load(source, skin)    # draw directly into the copy, including the color tables
    temporary = f"{out}.new"
    with open(temporary, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, out)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit("usage: skin.py OUT [SKIN.wsz]")
    signal.alarm(30)                # the player waits for this: a skin takes a second or two
    try:
        write(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else None)
    except Exception as error:      # anything a strange file can raise: say it, change nothing
        sys.exit(f"skin: {error}")
