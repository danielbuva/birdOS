#!/usr/bin/env python3
"""What did an N64 game last send to the graphics chip? Read from a saved position of ParaLLEl N64, for a picture that is wrong or missing.

    n64list.py STATE [--commands N] [--task K] [--states]

Prints what the TV was told to show, whether memory holds a picture there, every graphics task found in memory with the name of its graphics
program and the sums the renderers know it by, and for the newest task (or task K) its places to draw, how often it uses each command and the
first N commands. --states follows the matrices and prints, for all shapes drawn in the same way, how they are mixed with the picture and fog,
the alpha and the fog at their corners, and where on the screen they lie. Text only, no picture."""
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


def matrix(m, a):
    """16.16, the whole parts first"""
    whole, part = m.bytes(a, 32), m.bytes(a + 32, 32)
    v = [(h << 16 | f) / 65536 for h, f in zip(struct.unpack(">16h", whole), struct.unpack(">16H", part))]
    return [v[i:i + 4] for i in range(0, 16, 4)]


def times(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def signed(v):
    return v - 0x10000 if v & 0x8000 else v


class Group:
    def __init__(self, first):
        self.first, self.shapes, self.alpha, self.fog, self.x, self.y, self.behind = first, 0, [], [], [], [], 0


def states(m, t):
    """The shapes of a list, put together by how they are drawn"""
    name = program(m, t)[0]
    ex2 = m.word(t[12]) >> 24 in (0xDB, 0xDE, 0xD7, 0xD9, 0xE3) or "fifo 2" in name
    ex1 = "F3DEX" in name or "F3DLX" in name or "F3DLP" in name
    segments = [0] * 16
    physical = lambda a: (segments[a >> 24 & 15] + (a & 0xFFFFFF)) & 0x7FFFFF
    one = [[float(i == j) for j in range(4)] for i in range(4)]
    projection, model, kept, both = one, one, [], None  # both: set as a whole or changed in place
    mode, high, low, fog, port = 0, 0, 0, (0, 0), (160, 120, 160, 120)
    colours, combine, texture, tile, rect = {0xF8: 0, 0xF9: 0, 0xFA: 0, 0xFB: 0}, (0, 0), "off", 0, []
    corners, groups, stack, at = {}, {}, [], t[12] & 0x7FFFFF

    def add(points, step, kind):
        key = (kind, high >> 20 & 3, low, high & 0x30, mode & 0x10000 and fog, colours[0xF8], colours[0xF9], colours[0xFA], colours[0xFB], combine, texture, mode & 0x20000, target)
        g = groups.setdefault(key, Group(step)); g.shapes += 1
        for c in points:
            if c is None:
                continue
            x, y, z, w, alpha = c
            g.alpha.append(alpha)
            if kind == "shapes" and mode & 0x10000:
                g.fog.append(max(0, min(255, (z / w if w else 0) * fog[0] + fog[1])))
            if w <= 0:
                g.behind += 1; continue
            g.x.append(x / w * port[0] + port[2]); g.y.append(port[3] - y / w * port[1])

    target = 0
    for step in range(200000):
        if at + 8 > SIZE:
            break
        a, b = m.word(at), m.word(at + 4); op = a >> 24; at += 8
        if op == (0xDB if ex2 else 0xBC):
            index, offset = (a >> 16 & 0xFF, a & 0xFFFF) if ex2 else (a & 0xFF, a >> 8 & 0xFFFF)
            if index == 6:
                segments[offset >> 2 & 15] = b & 0xFFFFFF
            elif index == 8 and offset == 0:
                fog = signed(b >> 16), signed(b & 0xFFFF)
            elif index == 0x0C and ex2 and not b:
                both = None
            elif index == 0 and offset + 0x80 & 0xFFFF < 0xC0:
                both = [list(r) for r in both or times(model, projection)]
                where = offset + 0x80 & 0xFFFF
                which = both if where >= 0x80 else [projection, model][where < 0x40]
                for k, half in ((0, b >> 16), (1, b & 0xFFFF)):
                    row, column = divmod(((where & 0x1F) >> 1) + k, 4)
                    fixed = int(which[row][column] * 65536) & 0xFFFFFFFF
                    fixed = fixed & 0xFFFF0000 | half if where & 0x20 else fixed & 0xFFFF | half << 16
                    which[row][column] = (fixed - (1 << 32) if fixed >> 31 else fixed) / 65536
        elif op == (0xDC if ex2 else 0x03) and (a & 0xFF if ex2 else a >> 16 & 0xFF) == (8 if ex2 else 0x80):
            v = struct.unpack(">8h", m.bytes(physical(b), 16)); port = v[0] / 4, v[1] / 4, v[4] / 4, v[5] / 4
        elif op == 0xDC and ex2 and a & 0xFF == 0x0E:
            both = matrix(m, physical(b))
        elif op == 0x03 and not ex2 and a >> 16 & 0xFF == 0x9E:
            both = matrix(m, physical(b)); at += 24
        elif op == (0xDA if ex2 else 0x01):
            both = None
            bits = a & 0xFF if ex2 else a >> 16 & 0xFF
            push, load, proj = (not bits & 1, bits & 2, bits & 4) if ex2 else (bits & 4, bits & 2, bits & 1)
            new = matrix(m, physical(b))
            if proj:
                projection = new if load else times(new, projection)
            else:
                if push:
                    kept.append(model)
                model = new if load else times(new, model)
        elif op == (0x02 if ex2 else 0xB2) and (a >> 16 & 0xFF) == 0x18:
            v = (a & 0xFFFF) // 2; old = corners.get(v)
            if old:
                w = old[3] if old[3] > 0 else 1
                corners[v] = ((signed(b >> 16) / 4 - port[2]) / (port[0] or 1) * w, (port[3] - signed(b & 0xFFFF) / 4) / (port[1] or 1) * w, old[2], w, old[4])
        elif op == (0xD8 if ex2 else 0xBD):
            both = None
            for _ in range(b // 64 if ex2 else 1):
                model = kept.pop() if kept else model
        elif op == 0xD9 and ex2:
            mode = mode & a & 0xFFFFFF | b
        elif op == 0xB6 and not ex2:
            mode &= ~b
        elif op == 0xB7 and not ex2:
            mode |= b
        elif op in ((0xE2, 0xE3) if ex2 else (0xB9, 0xBA)):
            n = (a & 0xFF) + 1 if ex2 else a & 0xFF; shift = 32 - (a >> 8 & 0xFF) - n if ex2 else a >> 8 & 0xFF
            mask = (1 << n) - 1 << shift
            if op in (0xE2, 0xB9):
                low = low & ~mask | b & mask
            else:
                high = high & ~mask | b & mask
        elif op == 0xEF:
            high, low = a & 0xFFFFFF, b
        elif op in colours:
            colours[op] = b
        elif op == 0xFC:
            combine = a & 0xFFFFFF, b
        elif op == 0xFF:
            target = physical(b)
        elif op == (0xD7 if ex2 else 0xBB):
            on = a & (0xFE if ex2 else 0xFF); tile = a >> 8 & 7; texture = "on" if on else "off"
        elif op == (0x01 if ex2 else 0x04):
            n = a >> 12 & 0xFF if ex2 else a >> 10 & 0x3F if ex1 else (a >> 20 & 15) + 1
            first = (a >> 1 & 0x7F) - n if ex2 else a >> 17 & 0x7F if ex1 else a >> 16 & 15
            whole = both or times(model, projection)
            for k in range(n):
                x, y, z, _, _, _, _, _, _, alpha = struct.unpack(">6h4B", m.bytes(physical(b) + 16 * k & 0x7FFFF0, 16))
                corners[first + k] = tuple(x * whole[0][j] + y * whole[1][j] + z * whole[2][j] + whole[3][j] for j in range(4)) + (alpha,)
        elif op in ((0x05, 0x06, 0x07) if ex2 else (0xBF, 0xB1, 0xB5)):
            by = 2 if ex2 or ex1 else 10
            for v in ((a, b) if op in (0x06, 0x07, 0xB1) else (a,) if ex2 else (b,)):
                add([corners.get((v >> k & 0xFF) // by) for k in (16, 8, 0)], step, "shapes")
        elif op in (0xE4, 0xE5, 0xF6):
            box = [(b >> 12 & 0xFFF) / 4, (b & 0xFFF) / 4, (a >> 12 & 0xFFF) / 4, (a & 0xFFF) / 4]
            keep, port = port, (1, 1, 0, 0)
            add([(box[0], -box[1], 0, 1, 0), (box[2], -box[3], 0, 1, 0)], step, "fills" if op == 0xF6 else "textured rectangles")
            port = keep
        elif op == (0xDE if ex2 else 0x06):
            if not a >> 16 & 0xFF:
                stack.append(at)
            at = physical(b)
        elif op == (0xDF if ex2 else 0xB8):
            if not stack or len(stack) > 32:
                break
            at = stack.pop()
    span = lambda v: f"{min(v):.0f} to {max(v):.0f}" if v else "none"
    for key, g in sorted(groups.items(), key=lambda kv: kv[1].first):
        kind, cycles, low, dither, fogged, fc, bc, prim, env, combine, texture, lit, target = key
        print(f"  {g.first}: {g.shapes} {kind} to {target:06x}, {('1 cycle', '2 cycles', 'copy', 'fill')[cycles]}, mix {low:08x}, colours {combine[0]:06x} {combine[1]:08x}, texture {texture}{', lit' if lit else ''}, "
              f"fog colour {fc:08x}, blend {bc:08x}, prim {prim:08x}, env {env:08x}, "
              + (f"fog {fogged[0]} {fogged[1]} gives {span(g.fog)}" if fogged else "no fog") + f", alpha {span(g.alpha)}, x {span(g.x)}, y {span(g.y)}" + (f", {g.behind} corners behind" if g.behind else ""))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("state"); p.add_argument("--commands", type=int, default=40); p.add_argument("--task", type=int); p.add_argument("--states", action="store_true")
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
        if a.states:
            print("ways of drawing, in the order they first come:"); states(m, found[pick][1])


if __name__ == "__main__":
    main()
