#!/usr/bin/env python3
"""What did an N64 game last send to the graphics chip? Read from a saved position of ParaLLEl N64, for a picture that is wrong or missing.

    n64list.py STATE [--commands N] [--task K]

Prints what the TV was told to show, whether memory holds a picture there, every graphics task found in memory with the name of its graphics
program and the sums the renderers know it by, and for the newest task (or task K) its places to draw, how often it uses each command and the
first N commands. Text only, no picture."""
import argparse
from collections import Counter
from pathlib import Path
import re
import struct
import zlib

RDRAM, SIZE = 448, 0x800000
VI = ("status", "origin", "width", "interrupt line", "line", "burst", "v sync", "h sync", "leap", "h start", "v start", "v burst", "x scale", "y scale")
RDP = {0xE4: "TexRect", 0xE5: "TexRectFlip", 0xE6: "LoadSync", 0xE7: "PipeSync", 0xE8: "TileSync", 0xE9: "FullSync", 0xEA: "SetKeyGB", 0xEB: "SetKeyR", 0xEC: "SetConvert",
       0xED: "SetScissor", 0xEE: "SetPrimDepth", 0xEF: "SetOtherMode", 0xF0: "LoadTLUT", 0xF2: "SetTileSize", 0xF3: "LoadBlock", 0xF4: "LoadTile", 0xF5: "SetTile",
       0xF6: "FillRect", 0xF7: "SetFillColor", 0xF8: "SetFogColor", 0xF9: "SetBlendColor", 0xFA: "SetPrimColor", 0xFB: "SetEnvColor", 0xFC: "SetCombine",
       0xFD: "SetTexImage", 0xFE: "SetDepthImage", 0xFF: "SetColorImage"}
EX2 = {0x00: "Noop", 0x01: "Vtx", 0x02: "ModifyVtx", 0x03: "CullDL", 0x04: "BranchZ", 0x05: "Tri1", 0x06: "Tri2", 0x07: "Quad", 0x08: "Line3D", 0xD7: "Texture", 0xD8: "PopMtx",
       0xD9: "GeometryMode", 0xDA: "Mtx", 0xDB: "MoveWord", 0xDC: "MoveMem", 0xDD: "LoadUcode", 0xDE: "DL", 0xDF: "EndDL", 0xE1: "RDPHalf1", 0xE2: "OtherModeL", 0xE3: "OtherModeH", 0xF1: "RDPHalf2"}
EX1 = {0x00: "Noop", 0x01: "Mtx", 0x03: "MoveMem", 0x04: "Vtx", 0x06: "DL", 0xAF: "LoadUcode", 0xB0: "BranchZ", 0xB1: "Tri2", 0xB2: "ModifyVtx", 0xB3: "RDPHalf2", 0xB4: "RDPHalf1", 0xB5: "Line3D/Quad",
       0xB6: "ClearGeometryMode", 0xB7: "SetGeometryMode", 0xB8: "EndDL", 0xB9: "OtherModeL", 0xBA: "OtherModeH", 0xBB: "Texture", 0xBC: "MoveWord", 0xBD: "PopMtx", 0xBE: "CullDL", 0xBF: "Tri1"}


def load(path):
    data = Path(path).read_bytes()
    if data.startswith(b"#RZIPv"):          # RetroArch's own packing: size of a block, size of all, then blocks
        out, at = b"", 20
        while at < len(data):
            n = struct.unpack_from("<I", data, at)[0]
            out += zlib.decompress(data[at + 4:at + 4 + n]); at += 4 + n
        data = out
    start = data.find(b"M64+SAVE")
    if start < 0 or len(data) < start + RDRAM + SIZE + 0x2000:
        raise SystemExit("no position of ParaLLEl N64 in this file")
    return data[start:]


class Memory:
    def __init__(self, state):
        self.words = struct.unpack_from("<%dI" % (SIZE // 4), state, RDRAM)
        self.dmem = struct.unpack_from("<1024I", state, RDRAM + SIZE)

    def word(self, a):
        return self.words[(a & 0x7FFFFF) >> 2]

    def bytes(self, a, n):
        a = (a & 0x7FFFFF) >> 2
        return struct.pack(">%dI" % (n // 4), *self.words[a:a + n // 4])


def valid(p):
    return 0 < (p & 0x1FFFFFFF) < SIZE and p >> 28 in (0, 8, 0xA) and p % 8 == 0


def tasks(m):
    """The graphics tasks the game keeps in memory, and the one at the graphics processor. (type, flags, boot, its size, program, its size, data, its size, stack, its size, output, its size, list, its size, ...)"""
    found = [("at the graphics processor", m.dmem[0xFC0 // 4:])]
    for i in range(0, len(m.words) - 16):
        if m.words[i] == 1 and valid(m.words[i + 2]) and 0x40 <= m.words[i + 3] <= 0x1000 and valid(m.words[i + 4]) and valid(m.words[i + 6]) and valid(m.words[i + 12]) and m.words[i + 7] <= 0x1000:
            found.append((f"in memory at {i * 4:06x}", m.words[i:i + 16]))
    return found


def program(m, t):
    data, code = m.bytes(t[6], 0x800), m.bytes(t[4], 0x1000)
    name = re.search(rb"RSP[ -~]{8,80}", data) or re.search(rb"[ -~]{20,80}", data)
    # by which rsp-hle, Glide64 and gln64/GLideN64 know a program
    return (name[0].decode() if name else "no name", sum(code[:0x7C0]), sum(struct.unpack(">768I", code[:3072])) & 0xFFFFFFFF,
            zlib.crc32(b"".join(struct.pack("<I", w) for w in struct.unpack(">1024I", code))))


def show(m, t, count):
    name = program(m, t)[0]
    ex2 = bool(re.search(r"F3D(L|ZEX|EX|LP|LX).*?\b2\.|fifo 2|xbus 2|F3DZEX", name)) or m.word(t[12]) >> 24 in (0xDB, 0xDE, 0xD7, 0xD9, 0xE3)
    names = {**RDP, **(EX2 if ex2 else EX1)}
    dl, end, moveword = (0xDE, 0xDF, 0xDB) if ex2 else (0x06, 0xB8, 0xBC)
    print(f"  read as {'F3DEX2' if ex2 else 'F3D or F3DEX'}")
    segments, seen, places, stack, at, lines = [0] * 16, Counter(), [], [], t[12] & 0x7FFFFF, 0
    physical = lambda a: (segments[a >> 24 & 15] + (a & 0xFFFFFF)) & 0x7FFFFF
    colour, drawn = None, Counter()
    for step in range(200000):
        if at + 8 > SIZE:
            print(f"  the list leaves memory at {at:x}"); break
        a, b = m.word(at), m.word(at + 4); op = a >> 24; at += 8
        seen[names.get(op, "?%02x" % op)] += 1
        if lines < count:
            print(f"  {at - 8:06x} {a:08x} {b:08x} {names.get(op, '?')}"); lines += 1
        if op == moveword and ((a >> 16 & 0xFF) == 6 if ex2 else (a & 0xFF) == 6):
            segments[((a & 0xFFFF) >> 2 if ex2 else (a >> 8 & 0xFFFF) >> 2) & 15] = b & 0xFFFFFF
        elif op == 0xFF:
            colour = (physical(b), (a & 0xFFF) + 1, 4 << (a >> 19 & 3)); places.append(("colour",) + colour)
        elif op == 0xFE:
            places.append(("depth", physical(b)))
        elif op == 0xED:
            places.append(("scissor", (a >> 12 & 0xFFF) / 4, (a & 0xFFF) / 4, (b >> 12 & 0xFFF) / 4, (b & 0xFFF) / 4))
        elif op == 0xF6:
            places.append(("fill", (b >> 12 & 0xFFF) / 4, (b & 0xFFF) / 4, (a >> 12 & 0xFFF) / 4, (a & 0xFFF) / 4))
        if names.get(op, "")[:3] in ("Tri", "Qua", "Lin", "Tex", "Fil") and op not in (0xD7, 0xBB):
            drawn[colour] += 1
        if op == dl:
            if not a >> 16 & 0xFF:
                stack.append(at)
            at = physical(b)
        elif op == end:
            if not stack:
                break
            at = stack.pop()
        if len(stack) > 32:
            print("  calls too deep: not this kind of list"); break
    print("  commands: " + ", ".join(f"{k} {v}" for k, v in seen.most_common()))
    print("  segments: " + " ".join(f"{i:x}={s:06x}" for i, s in enumerate(segments) if s))
    last, repeated = None, 0
    for p in places + [None]:
        if p == last:
            repeated += 1; continue
        if last:
            print("  " + " ".join(f"{x:06x}" if isinstance(x, int) and k == 1 and last[0] in ("colour", "depth") else str(x) for k, x in enumerate(last)) + (f"  ({repeated + 1} times)" if repeated else ""))
        last, repeated = p, 0
    for c, n in drawn.items():
        print("  shapes drawn to " + (f"{c[0]:06x}, {c[1]} wide, {c[2]} bits" if c else "nowhere") + f": {n}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("state"); p.add_argument("--commands", type=int, default=40); p.add_argument("--task", type=int)
    a = p.parse_args()
    state = load(a.state); m = Memory(state)
    vi = struct.unpack_from("<14I", state, 248)
    print("TV: " + ", ".join(f"{n} {v:x}" for n, v in zip(VI, vi)))
    n = max(vi[2] & 0xFFF, 1) * 240 * (4 if vi[0] & 3 == 3 else 2) & ~3
    shown = m.bytes(vi[1], n) if (vi[1] & 0xFFFFFF) + n < SIZE else b""
    print(f"memory there: {sum(x != 0 for x in shown)} of {len(shown)} bytes are not 0")
    found = tasks(m)
    for k, (where, t) in enumerate(found):
        if t[0] != 1 or not valid(t[4]) or not valid(t[6]):
            print(f"task {k}, {where}: kind {t[0]:x}, not graphics"); continue
        name, sum1, sum2, crc = program(m, t)
        print(f"task {k}, {where}: {name}\n  program {t[4]:x}, data {t[6]:x}, list {t[12]:x} ({t[13]:x} bytes), flags {t[1]:x}, sums {sum1:x} {sum2:08x} {crc:08x}")
    pick = a.task if a.task is not None else next((k for k, (_, t) in enumerate(found) if t[0] == 1 and valid(t[12])), None)
    if pick is not None:
        print(f"the list of task {pick}:"); show(m, found[pick][1], a.commands)


if __name__ == "__main__":
    main()
