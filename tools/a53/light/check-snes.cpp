// SPDX-License-Identifier: GPL-2.0-or-later
/* g++ -std=c++17 -O2 -D__LIBRETRO__ -I"$src" -I"$src/libretro/libretro-common/include" \
       -ffunction-sections -fdata-sections -Wl,--gc-sections check-snes.cpp -o check-snes */
// Compare the actual tile and backdrop rows with the single-pixel implementation.
#include "tileimpl-n1x1.cpp"
#include <cstdio>

SGFX GFX;
SBG BG;
uint8 brightness_cap[64];
static uint16 zero[65536];

static unsigned randomWord()
{
    static uint32 seed = 5;
    seed = seed * 1664525u + 1013904223u;
    return seed >> 8;
}

struct Line {
    uint16 color[48];
    uint8 depth[48];

    void select()
    {
        GFX.S = color;
        GFX.DB = depth;
    }

    bool equals(const Line &b) const
    {
        return !memcmp(color, b.color, sizeof color) && !memcmp(depth, b.depth, sizeof depth);
    }
};

template<class Math>
static bool check(const char *name)
{
    using Pixel = TileImpl::Normal1x1<Math>;
    uint16 colors[256], forced, sub[48];
    uint8 z[48];
    GFX.SubScreen = sub;
    GFX.SubZBuffer = z;
    for (unsigned test = 0; test < 65536; ++test) {
        Line want, got;
        GFX.ClipColors = test & 1;
        GFX.FixedColour = test;
        GFX.Z1 = randomWord() & 63;
        GFX.Z2 = randomWord() & 63;
        unsigned offset = randomWord() & 7;
        for (unsigned i = 0; i < 48; ++i) {
            want.color[i] = randomWord();
            want.depth[i] = (test & 4) ? randomWord() & 63 : 0;
            sub[i] = randomWord();
            z[i] = (test & 8) ? randomWord() & 63 : 0;
        }
        // Include both ends of the sprite palette and the last 2-bit palette.
        unsigned mode = (test >> 4) % 3;
        BG.PaletteMask = mode == 0 ? 0 : mode == 1 ? 28 : 112;
        unsigned base = mode == 0 ? 0 : mode == 1 ? 124 : test & 64 ? 128 : 240;
        unsigned count = mode == 0 ? 256 : mode == 1 ? 4 : 16;
        for (auto &c : colors)
            c = GFX.ClipColors ? 0 : randomWord();
        GFX.ScreenColors = colors + base;
        uint8 indices[8];
        for (auto &i : indices)
            i = randomWord() % count;
        bool flip = test & 2;
        got = want;
        want.select();
        for (unsigned i = 0; i < 8; ++i) {
            uint8 c = indices[flip ? 7 - i : i];
            Pixel::Draw(i, c, offset, 0, c, GFX.Z1, GFX.Z2);
        }
        got.select();
        TileImpl::TileRow<Pixel>::Draw(indices, flip, offset, 0);
        if (!got.equals(want)) {
            std::fprintf(stderr, "%s tile %u\n", name, test);
            return false;
        }

        forced = randomWord();
        GFX.ScreenColors = (test & 128) ? &forced : colors;
        unsigned left = randomWord() & 7, right = left + test % 34;
        want.select();
        for (unsigned i = left; i < right; ++i)
            Pixel::Draw(i, 1, offset, 0, 0, 1, 1);
        got.select();
        TileImpl::BackdropRow<Pixel>::Draw(left, right, offset, 0);
        if (!got.equals(want)) {
            std::fprintf(stderr, "%s backdrop %u\n", name, test);
            return false;
        }
        got.color[offset] ^= 1;
        if (got.equals(want)) return false;
        got.color[offset] ^= 1;
        got.depth[offset] ^= 1;
        if (got.equals(want)) return false;
    }
    std::printf("ok - %s, 65536 tiles and backdrops, color and depth faults\n", name);
    return true;
}

int main()
{
    // Construct the half-subtraction reference table by component, as in gfx.cpp.
    static_assert(MAX_RED == 31 && MAX_GREEN == 63 && MAX_BLUE == 31, "Use RGB565");
    for (unsigned c = 0; c < 65536; ++c)
        zero[c] = ((c & 0x8000) ? c & 0x7800 : 0) | ((c & 0x400) ? c & 0x3e0 : 0) |
                  ((c & 0x10) ? c & 0xf : 0);
    GFX.ZERO = zero;
    for (unsigned i = 0; i < 64; ++i)
        brightness_cap[i] = i < 26 ? i : 26;
#define TEST(mode) if (!check<TileImpl::Blend_##mode>(#mode)) return 1
    TEST(None);
    TEST(Add);
    TEST(AddF1_2);
    TEST(AddS1_2);
    TEST(Sub);
    TEST(SubF1_2);
    TEST(SubS1_2);
    TEST(AddBrightness);
    TEST(AddS1_2Brightness);
}
