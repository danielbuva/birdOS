#!/usr/bin/env python3
"""An original Apple II diagnostic disk: python3 apple2.py OUTPUT_DIR.

A boot sector of our own, with no Apple DOS on it. It clears the screen, says
so, and holds a tone; button 0 (RetroPad A) adds a second line and raises the
pitch. The Disk II boot ROM, from the person's own files, loads it at $0800.
"""
from pathlib import Path
import sys

ORG = 0x0801


def assemble(lines):
    """Bytes of (label, opcode, operand); a label operand is relative or absolute."""
    size = {None: 1, "imm": 2, "rel": 2, "abs": 3, "absx": 3}
    at, labels = ORG, {}
    for line in lines:
        if isinstance(line, str):
            labels[line] = at
        else:
            at += size[line[1] if len(line) > 1 else None]
    out, at = bytearray(), ORG
    for line in lines:
        if isinstance(line, str):
            continue
        op, mode, value = (line + (None, None))[:3]
        at += size[mode]
        value = labels.get(value, value)
        out.append(op)
        if mode == "imm":
            out.append(value)
        elif mode == "rel":
            out.append((value - at) & 0xFF)
        elif mode in ("abs", "absx"):
            out += bytes((value & 0xFF, value >> 8))
    return out


def program():
    home, cout, speaker, button = 0xFC58, 0xFDED, 0xC030, 0xC061
    lda_i, ldx_i, ldy_i = 0xA9, 0xA2, 0xA0
    code = [
        (0x20, "abs", home),
        (ldx_i, "imm", 0),
        "title",
        (0xBD, "absx", "text1"), (0xF0, "rel", "quiet"),
        (0x20, "abs", cout), (0xE8,), (0xD0, "rel", "title"),
        "quiet", (lda_i, "imm", 0xC0), (0x85, "imm", 0x06),
        "tone", (0xAD, "abs", speaker), (0xA6, "imm", 0x06),
        "wait", (0xCA,), (0xD0, "rel", "wait"),
        (0xAD, "abs", button), (0x10, "rel", "tone"),
        (0xA5, "imm", 0x06), (0xC9, "imm", 0x60), (0xF0, "rel", "tone"),
        (lda_i, "imm", 0x60), (0x85, "imm", 0x06),
        (ldx_i, "imm", 0),
        "again",
        (0xBD, "absx", "text2"), (0xF0, "rel", "tone"),
        (0x20, "abs", cout), (0xE8,), (0xD0, "rel", "again"),
    ]
    texts = {"text1": "BIRD APPLE II TEST\rPRESS A\r", "text2": "A RECEIVED\r"}
    for label, text in texts.items():
        code += [label] + [(ord(c) | 0x80,) for c in text] + [(0,)]
    return assemble(code)


def disk():
    """A 140 KB DOS-order image; the first byte is the sector count the ROM reads."""
    body = bytes((1,)) + program()
    assert len(body) <= 256
    return body + bytes(143360 - len(body))


def generate(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "bird.dsk"
    path.write_bytes(disk())
    return path


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        sys.exit(__doc__)
    print(generate(sys.argv[1]))
