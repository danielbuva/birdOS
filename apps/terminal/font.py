#!/usr/bin/env python3
"""font.py SPLEEN_FOLDER > font.h: the two sizes the terminal draws, as C."""
import pathlib
import sys

print("/* Made by font.py from Spleen, BSD-2-Clause, (c) Frederic Cambus. */")
for width, height, kind in ((8, 16, "uint8_t"), (12, 24, "uint16_t")):
    glyphs, code, rows = {}, None, None
    for line in (pathlib.Path(sys.argv[1]) / f"spleen-{width}x{height}.bdf").read_text().splitlines():
        if line.startswith("ENCODING"):
            code = int(line.split()[1])
        elif line == "BITMAP":
            rows = []
        elif line == "ENDCHAR":
            assert len(rows) == height
            if 32 <= code < 0x10000:
                glyphs[code] = rows
            rows = None
        elif rows is not None:
            rows.append(int(line, 16))
    codes = sorted(glyphs)
    # ASCII comes first and whole, so its place is known without a search.
    assert codes[:95] == list(range(32, 127))
    name = f"{width}x{height}"
    print(f"static const uint16_t code_{name}[{len(codes)}] = {{" + ",".join(map(str, codes)) + "};")
    print(f"static const {kind} glyph_{name}[{len(codes)}][{height}] = {{")
    for code in codes:
        print("{" + ",".join(map(str, glyphs[code])) + "},")
    print("};")
