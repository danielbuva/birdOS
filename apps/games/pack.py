#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Index the read-only Free Games catalog for this package."""
from pathlib import Path
import sys


def pack(data):
    if len(data) >= 1 << 19 or b"\0" in data:
        raise ValueError("Invalid catalog size or contents")
    shelves, records = [], []
    offsets, text = {}, bytearray()
    for line in data.split(b"\n"):
        if not line or line.startswith(b"#"):
            continue
        fields = line.split(b"\t")[:9]
        if len(fields) != 9:
            continue
        system, name = fields[:2]
        # A file belongs to its folder. Neither name can lead outside it.
        if any(not word or b"/" in word or word.startswith(b".") for word in (system, name)):
            continue
        if not shelves or shelves[-1][0] != system:
            shelves.append([system, len(records), 0])
        shelves[-1][2] += 1
        for word in fields[1:]:
            if word not in offsets:
                offsets[word] = len(text)
                text.extend(word + b"\0")
        records.append(tuple(offsets[word] for word in fields[1:]))
    if not records or len(records) > 1000 or len(shelves) > 24:
        raise ValueError("Check the number of games and systems in the catalog")
    return shelves, records, text


def literal(data):
    """Preserve every byte, even quotes and backslashes in titles."""
    return '"' + "".join(f"\\{byte:03o}" for byte in data) + '"'


def header(data):
    shelves, records, text = pack(data)
    print("static const struct shelf shelves[] = {")
    for system, start, count in shelves:
        print(f"    {{ {literal(system)}, {start}, {count} }},")
    print("};")
    print("enum { MAX_SHELF =", max(s[2] for s in shelves), "};")
    print("static const struct entry entries[] = {")
    for row in records:
        print("    {", ", ".join(map(str, row)), "},")
    print("};")
    print("static const char words[] =")
    for i in range(0, len(text), 64):
        print("    " + literal(text[i:i + 64]))
    print(";")


if __name__ == "__main__":
    header(Path(sys.argv[1]).read_bytes())
