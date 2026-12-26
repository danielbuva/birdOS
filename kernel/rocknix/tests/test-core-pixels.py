#!/usr/bin/env python3
"""The -pixels patches write exactly what the loops they replace wrote, at every width,
and nothing outside the line."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

SYSTEM = Path(__file__).resolve().parents[3] / "tools/system"


def new_text(name):
    """The patched side of a patch."""
    return "".join(line[1:] + "\n" for line in (SYSTEM / name).read_text().splitlines()
                   if line[:1] in ("+", " ") and not line.startswith("+++"))


def between(text, first, last):
    start = text.index(first)
    return text[start:text.index(last, start)]


genesis, pce, nes = (new_text(f"{n}-pixels.patch") for n in ("genesis", "pce", "nestopia"))
merge = between(genesis, "typedef uint8_t pixels8", "\n}\n") + "\n}\n"
remap = between(genesis, "      for (; sizeof(*dst) == 2", "    }\n  }") if "    }\n  }" in genesis else between(genesis, "      for (; sizeof(*dst) == 2", "    }\n #endif")
mix = between(pce, "static INLINE uint32 MixPixel", "\n}\n\nstatic void MixBGOnly") + "\n}\n"
blit = between(nes, "static inline void BlitPixels", "\n\t\t\t}\n") + "\n}\n"
blit = blit.replace("T* NST_RESTRICT", "uint16_t* NST_RESTRICT")

PROGRAM = """
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t uint8; typedef uint16_t uint16; typedef uint32_t uint32;
typedef uint16_t word; typedef uint32_t dword; typedef unsigned int uint;
#define INLINE __attribute__((noinline))
#define NST_RESTRICT restrict
#define SPR_HPMASK 0x8000
static struct { uint16 color_table_cache[512]; } vce;
static uint16_t pixel[256];
""" + merge + mix + blit + """
static void remap(uint8 *src, uint16_t *dst, int width)
{
""" + remap + """
}
static void noise(void *to, size_t size) { for (size_t n = 0; n < size; n++) ((uint8 *)to)[n] = (uint8)(rand() >> 7); }
#define SAME(what) do { if (memcmp(want, got, size)) { printf("%s differs at width %d\\n", what, width); return 1; } } while (0)

int main(void)
{
    static uint8 table[65536];
    static uint32 palette[65536];
    noise(table, sizeof(table)); noise(palette, sizeof(palette)); noise(vce.color_table_cache, sizeof(vce)); noise(pixel, sizeof(pixel));
    for (int width = 1; width <= 400; width++) {
        /* Exact allocations: the sanitizer sees one byte too many. */
        uint8 *a = malloc(width), *b = malloc(width);
        uint16_t *sprite = malloc(2 * width), *want = malloc(2 * width), *got = malloc(2 * width);
        size_t size;
        noise(a, width); noise(b, width); noise(sprite, 2 * width);
        for (int x = 0; x < width; x += 3) { b[x] &= 0xf0; sprite[x] &= 0x7fff; }

        size = 2 * width;
        for (int x = 0; x < width; x++) {
            uint32 p = b[x];
            if ((sprite[x] & SPR_HPMASK) || !(b[x] & 0x0F)) p = sprite[x];
            want[x] = vce.color_table_cache[p & 0x1FF];
        }
        MixBGSPR(width, b, sprite, got); SAME("PC Engine");
        for (int x = 0; x < width; x++) want[x] = pixel[a[x]];
        remap(a, got, width); SAME("Genesis colors");
        if (width % 8 == 0) {
            for (int x = 0; x < width; x++) want[x] = (uint16_t)palette[sprite[x]];
            BlitPixels(sprite, got, palette, width); SAME("NES");
        }
        size = width;
        for (int x = 0; x < width; x++) ((uint8 *)want)[x] = table[b[x] << 8 | a[x]];
        merge(a, b, b, table, width);           /* in place, as the renderer calls it */
        memcpy(got, b, size); SAME("Genesis layers");
        free(a); free(b); free(sprite); free(want); free(got);
    }
    return 0;
}
"""
# The SNES rows, against the loops they replace, on a small screen of depths and colors.
snes = new_text("snes9x-pixels.patch")
rows = between(snes, "	// One row of eight pixels.", "	template<class PIXEL>\n	struct DrawTile16")
backdrop = between(snes, "	template<class PIXEL>\n	struct BackdropRow", "	template<class PIXEL>\n	struct DrawBackdrop16")
SNES = """
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#if defined(__aarch64__) && !defined(__AARCH64EB__)
#include <arm_neon.h>
#endif
static struct { unsigned PaletteMask; } BG;
typedef uint8_t uint8; typedef int8_t int8; typedef uint16_t uint16; typedef int16_t int16; typedef uint32_t uint32; typedef uint64_t uint64;
#define alwaysinline inline __attribute__((always_inline))
static struct { uint16 *S, *ScreenColors; uint8 *DB, Z1, Z2; } GFX;
struct Blend_None {}; struct Other {};
template<class MATH> struct Normal1x1 {
    static void Draw(int N, int M, uint32 Offset, uint32, uint8 Pix, uint8 Z1, uint8 Z2) {
        if (Z1 > GFX.DB[Offset + N] && (M)) { GFX.S[Offset + N] = GFX.ScreenColors[Pix]; GFX.DB[Offset + N] = Z2; }
    }
};
#define DRAW_PIXEL(N, M) PIXEL::Draw(N, M, Offset, OffsetInLine, Pix, Z1, Z2)
#define Z1 GFX.Z1
#define Z2 GFX.Z2
""" + rows + """
#undef Z1
#undef Z2
#define Z1 1
#define Z2 1
#define Pix 0
""" + backdrop + """
#undef Pix
#undef Z1
#undef Z2
static void noise(void *to, size_t size) { for (size_t n = 0; n < size; n++) ((uint8 *)to)[n] = (uint8)(rand() >> 7); }
int main() {
    uint16 colors[256]; noise(colors, sizeof(colors)); GFX.ScreenColors = colors;
    for (int turn = 0; turn < 200000; turn++) {
        const int width = 1 + rand() % 40, at = rand() % 8;
        const bool tile = turn & 1, flip = turn & 2;
        const int size = tile ? at + 8 : at + width;
        uint8 *tiles = (uint8 *)malloc(8), *depth[2]; uint16 *screen[2];
        for (int n = 0; n < 2; n++) { depth[n] = (uint8 *)malloc(size); screen[n] = (uint16 *)malloc(2 * size); }
        noise(tiles, 8); noise(depth[0], size); noise(screen[0], 2 * size);
        BG.PaletteMask = turn & 4 ? 112 : 0;
        for (int n = 0; n < 8; n++) {
            if (BG.PaletteMask) tiles[n] &= 15;
            if (rand() & 64) tiles[n] = 0;
        }
        for (int n = 0; n < size; n++) if (rand() & 64) depth[0][n] = 0;
        memcpy(depth[1], depth[0], size); memcpy(screen[1], screen[0], 2 * size);
        GFX.Z1 = rand() >> 5; GFX.Z2 = rand() >> 5;
        for (int n = 0; n < 2; n++) {
            GFX.DB = depth[n]; GFX.S = screen[n];
            if (tile && n) TileRow< Normal1x1<Blend_None> >::Draw(tiles, flip, at, at);
            else if (tile) TileRow< Normal1x1<Other> >::Draw(tiles, flip, at, at);
            else if (n) BackdropRow< Normal1x1<Blend_None> >::Draw(0, width, at, at);
            else BackdropRow< Normal1x1<Other> >::Draw(0, width, at, at);
        }
        if (memcmp(depth[0], depth[1], size) || memcmp(screen[0], screen[1], 2 * size)) { printf("SNES %s differs\\n", tile ? "tile" : "backdrop"); return 1; }
        for (int n = 0; n < 2; n++) { free(depth[n]); free(screen[n]); } free(tiles);
    }
}
"""
assert re.search(r"BlitPixels\( src, dst, input\.palette, (PIXELS|WIDTH) \)", nes)
if sys.byteorder != "little":
    print("SKIP: the loops are for little-endian processors")
    raise SystemExit(77)
cc = next((c for c in ("clang", "gcc", "cc") if shutil.which(c)), None)
if not cc:
    print("SKIP: no C compiler")
    raise SystemExit(77)
with tempfile.TemporaryDirectory() as folder:
    for name, text, language in (("pixels.c", PROGRAM, ["-std=gnu11"]), ("snes.cpp", SNES, ["-std=gnu++17"])):
        source = Path(folder) / name
        source.write_text(text)
        for flags in (["-O2"], ["-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]):
            subprocess.run([cc, *language, *flags, source, "-o", source.with_suffix("")], check=True)
            subprocess.run([source.with_suffix("")], check=True)
print("PASS the Genesis, PC Engine, NES and SNES pixel loops write what the old ones wrote")
