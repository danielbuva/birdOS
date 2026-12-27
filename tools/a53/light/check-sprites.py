#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Print a native differential test built from two prepared Nestopia source trees.

python3 -B check-sprites.py OLD NEW | c++ -std=c++17 -O2 -x c++ - -o check-sprites
./check-sprites

Use clean working copies of both source trees. No game or save files are read.
"""
from pathlib import Path
import re
import sys


def between(text, start, stop):
    a = text.index(start)
    return text[a:text.index(stop, a)]


def extract(root):
    path = Path(root) / "source/core"
    h = (path / "NstPpu.hpp").read_text()
    c = (path / "NstPpu.cpp").read_text()
    # Keep the data structures, evaluation phases and drawing functions in sync
    # with each tree. Supply only the inputs they get from the rest of the PPU.
    types = between(h, "struct Regs\n", "struct NameTable\n")
    constructors = between(c, "Ppu::Tiles::Tiles()", "Ppu::TileLut::TileLut()")
    methods = (between(c, "NST_FORCE_INLINE void Ppu::EvaluateSpritesEven()", "NST_FORCE_INLINE uint Ppu::OpenSprite()") +
               between(c, "NST_FORCE_INLINE void Ppu::LoadSprite(", "void Ppu::LoadExtendedSprites()") +
               between(c, "NST_FORCE_INLINE void Ppu::RenderPixel()", "NST_NO_INLINE void Ppu::Run()"))
    reset, = re.findall(r"scroll\.ResetX\(\);\s+(oam\.[^;\n]+;)\s+cycles\.hClock = 258;", c)
    if c.count(reset) != 4:
        raise ValueError("Check the four sprite list resets")
    last, = re.findall(r"HActive255:\s+FetchBgPattern1\(\);\s+EvaluateSpritesOdd\(\);\s+(RenderPixel(?:255)?\(\);)", c)
    return f"""
struct Ppu {{
    {types}
    Regs regs{{}};
    Scroll scroll{{}};
    Tiles tiles;
    Oam oam;
    int scanline = 64;
    struct {{ uint hClock; }} cycles;
    word row[256];
    Output output{{row}};
    {methods.replace('void Ppu::', 'void ')}
    void beginRow() {{ {reset} }}
    void draw() {{ if (cycles.hClock == 255) {last} else RenderPixel(); }}
}};
{constructors}
"""


def fault(core, before, after):
    if core.count(before) != 1:
        raise ValueError(f"Expected one copy of {before!r} in the candidate")
    return core.replace(before, after)


if len(sys.argv) != 3:
    raise SystemExit("Pass the original and changed Nestopia source directories")
old, new = map(extract, sys.argv[1:])
print(r"""
#include <cstdint>
#include <initializer_list>
#include <cstdio>
#include <cstdlib>
#include <cstring>
using uint = unsigned int;
using byte = std::uint8_t;
using word = std::uint16_t;
namespace Video { struct Screen { using Pixel = word; enum { WIDTH = 256 }; }; }
#define NST_FORCE_INLINE inline
#define NST_SINGLE_CALL inline
#define NST_RESTRICT __restrict__
""")
for name, text in (
    ("stock", old),
    ("trial", new),
    ("last_hit", fault(new, "clock != 255", "clock <= 255")),
    ("last_wins", fault(new, "if (color && !dst[x])", "if (color)")),
    ("no_clip", fault(new, "oam.pixels[clock] & oam.mask", "oam.pixels[clock]")),
    ("no_flip", fault(new, "(attribute & Oam::X_FLIP) ? 0 : 7", "7")),
    ("two_ticks", fault(new, "const uint clock = cycles.hClock++;",
                        "const uint clock = cycles.hClock; cycles.hClock += 2;")),
):
    print("namespace", name, "{", text, "}")

print(r"""
struct Row {
    byte ram[256];
    uint planes[64]{};
    // Mask bit 0 enables sprites. Bit 1 enables the background.
    uint left = 3, middle = 3, change = 256, right = 3, fine = 0;
    bool extended = false, holes = false;
    Row() { std::memset(ram, 0xff, sizeof(ram)); }
    void put(uint i, uint x, uint flags, uint bits) {
        ram[4*i] = 64;
        ram[4*i+1] = i;
        ram[4*i+2] = flags;
        ram[4*i+3] = x;
        planes[i] = bits;
    }
};

template<class P> void prepare(P &p, const Row &r) {
    // Run the actual evaluation clocks for 64 OAM entries. Pass only complete
    // rows to LoadSprite. The normal limit is eight and the extended limit is 32.
    auto &o = p.oam;
    std::memcpy(o.ram, r.ram, sizeof(o.ram));
    o.height = 8;
    o.mask = 0;
    o.index = o.address = 0;
    o.buffered = o.buffer;
    o.limit = o.buffer + (r.extended ? P::Oam::MAX_LINE_SPRITES : P::Oam::STD_LINE_SPRITES) * 4;
    o.spriteZeroInLine = false;
    o.phase = &P::EvaluateSpritesPhase1;
    p.regs.status = 0;
    for (p.cycles.hClock=64; p.cycles.hClock<256; ++p.cycles.hClock) {
        if (p.cycles.hClock & 1) p.EvaluateSpritesOdd();
        else p.EvaluateSpritesEven();
    }
    p.beginRow();
    for (auto b = o.buffer; b != o.buffered; b += 4) {
        if (b[1] >= 64) std::abort();
        uint planes = r.planes[b[1]];
        p.LoadSprite(planes & 255, planes >> 8, b);
    }
    o.spriteZeroInLine = false;
    o.buffered = o.buffer;
    p.cycles.hClock = 0;
    p.scroll.xFine = r.fine;
    for (uint i=0; i<16; ++i)
        p.tiles.pixels[i] = r.holes && !(i & 1) ? 0 : (5 + i % 3);
    for (uint i=0; i<32; ++i) p.output.palette[i] = i;
    p.output.target = p.row;
}

template<class P> bool step(P &p, uint x, uint mask) {
    p.oam.mask = mask & 1 ? 0xff : 0;
    p.tiles.mask = mask & 2 ? 0xff : 0;
    if (x == 127) for (word &color : p.output.palette) color |= 0x100;
    p.draw();
    return p.cycles.hClock == x + 1 && p.output.target == p.row + x + 1;
}

enum Kind { Equal, Pixel, Status, Timing };
struct Diff { Kind kind; uint x, oldValue, newValue; };

template<class P> Diff compare(stock::Ppu &a, P &b, const Row &r) {
    prepare(a, r);
    prepare(b, r);
    for (uint x=0; x<256; ++x) {
        uint mask = x >= r.change ? r.right : x < 8 ? r.left : r.middle;
        if (!step(a, x, mask) || !step(b, x, mask))
            return {Timing, x, a.cycles.hClock, b.cycles.hClock};
        if (a.row[x] != b.row[x]) return {Pixel, x, a.row[x], b.row[x]};
        if (a.regs.status != b.regs.status)
            return {Status, x, a.regs.status, b.regs.status};
    }
    return {Equal, 256, 0, 0};
}

int main() {
    stock::Ppu a{};
    trial::Ppu b{};
    uint rows = 0;
    auto check = [&](const Row &r) {
        Diff d = compare(a, b, r);
        if (d.kind != Equal) {
            std::fprintf(stderr, "Mismatch row=%u x=%u kind=%d old=%u new=%u\n",
                         rows, d.x, int(d.kind), d.oldValue, d.newValue);
            std::exit(1);
        }
        ++rows;
    };

    // Each physical entry gets a turn as the only eligible sprite. Bit 6
    // flips the row and bit 5 puts it behind the background.
    for (uint slot=0; slot<64; ++slot)
    for (uint x=0; x<256; ++x)
    for (uint attr=0; attr<4; ++attr)
    for (uint left=0; left<4; ++left) {
        Row r;
        r.put(slot, x, (attr << 5) | (slot & 3), 0x81d3);
        r.left = left;
        r.holes = slot & 1;
        r.fine = slot & 7;
        check(r);
    }
    // Every possible pair of bit planes, including an invisible sprite zero.
    // The second sprite shows through the transparent pixels of the first.
    for (uint flip : {0u, 64u})
    for (uint planes=0; planes<65536; ++planes) {
        Row r;
        r.put(0, 123, flip, planes);
        r.put(63, 123, 3, 0xffff);
        check(r);
    }
    // Change the masks mid-row, then follow a full row with an empty one.
    for (uint n=0; n<2048; ++n) {
        Row r;
        r.extended = n & 1;
        r.holes = true;
        r.left = (n >> 2) & 3;
        r.change = (n >> 1) & 255;
        r.right = n >> 9;
        for (uint i=0; i<64; ++i)
            r.put(i, (i*5+n) & 255, (i & 3) | ((i & 3) << 5), (0xb9e3 * (i+n+1)) & 65535);
        check(r);
        check(Row{});
    }

    // A fault must produce the expected mismatch at the exact pixel.
    auto caught = [&](auto &bad, const Row &r, Kind kind, uint x, const char *name) {
        check(r);
        Diff d = compare(a, bad, r);
        if (d.kind != kind || d.x != x) {
            std::fprintf(stderr, "Unexpected fault result for %s at x=%u kind=%d\n", name, d.x, int(d.kind));
            std::exit(2);
        }
        std::printf("Caught %s at x=%u old=%u faulty=%u\n", name, x, d.oldValue, d.newValue);
    };
    last_hit::Ppu hit{};
    last_wins::Ppu order{};
    no_clip::Ppu clip{};
    no_flip::Ppu flip{};
    two_ticks::Ppu ticks{};
    Row edge, overlap, hidden, reversed;
    edge.put(0, 255, 0, 0x80);
    overlap.put(0, 8, 0x20, 0x80);
    overlap.put(1, 8, 0, 0x8000);
    hidden.left = 2;
    hidden.put(0, 0, 0, 0x80);
    reversed.put(0, 254, 0x40, 1);
    caught(hit, edge, Status, 255, "sprite zero hit at the last pixel");
    caught(order, overlap, Pixel, 8, "wrong sprite priority");
    caught(clip, hidden, Pixel, 0, "missing left clip");
    caught(flip, reversed, Pixel, 254, "missing horizontal flip");
    caught(ticks, edge, Timing, 0, "extra clock");
    std::printf("Matched %u rows, %u pixels, status and clocks\n", rows, rows * 256);
}
""")
