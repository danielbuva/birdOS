#!/usr/bin/env python3
"""A DS game's screens are black, not white, until the game has switched one on
(tools/system/drastic-first.h). The header runs against pretended SDL textures, filled in
both ways a program can fill them."""
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
patch = (ROOT / "tools/system/drastic-touch.patch").read_text()
added = [line[1:] for line in patch.split("\n") if line.startswith("+") and not line.startswith("+++")]

TEST = r'''
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
typedef uint8_t Uint8;
typedef uint32_t Uint32;
typedef struct { int x, y, w, h; } SDL_Rect;
typedef struct { Uint32 format; int w, h; uint8_t *data; } SDL_Texture;
typedef struct { Uint8 color[4]; int black; SDL_Rect at; } SDL_Renderer;
enum { SDL_PIXELFORMAT_RGB565 = 1, SDL_PIXELFORMAT_BGR565, SDL_PIXELFORMAT_ARGB8888, SDL_PIXELFORMAT_ABGR8888,
       SDL_PIXELFORMAT_RGB888, SDL_PIXELFORMAT_BGR888, SDL_PIXELFORMAT_ARGB1555 };
static SDL_Texture *screens[4];
static int looks, updates, unlocks;
static int SDL_QueryTexture(SDL_Texture *t, Uint32 *format, int *access, int *w, int *h)
{
    (void)access;
    looks++;
    if (format) *format = t->format;
    if (w) *w = t->w;
    if (h) *h = t->h;
    return 0;
}
static int SDL_GetRenderDrawColor(SDL_Renderer *r, Uint8 *a, Uint8 *b, Uint8 *c, Uint8 *d)
{
    *a = r->color[0], *b = r->color[1], *c = r->color[2], *d = r->color[3];
    return 0;
}
static int SDL_SetRenderDrawColor(SDL_Renderer *r, Uint8 a, Uint8 b, Uint8 c, Uint8 d)
{
    r->color[0] = a, r->color[1] = b, r->color[2] = c, r->color[3] = d;
    return 0;
}
static int SDL_RenderFillRect(SDL_Renderer *r, const SDL_Rect *at)
{
    assert(!r->color[0] && !r->color[1] && !r->color[2] && r->color[3] == 255);
    r->black++;
    r->at = *at;
    return 0;
}
static int real_SDL_UpdateTexture(SDL_Texture *t, const SDL_Rect *p, const void *d, int n)
{
    (void)t, (void)p, (void)d, (void)n;
    updates++;
    return 0;
}
static int size_of(Uint32 format) { return format >= SDL_PIXELFORMAT_ARGB8888 && format <= SDL_PIXELFORMAT_BGR888 ? 4 : 2; }
static int real_SDL_LockTexture(SDL_Texture *t, const SDL_Rect *p, void **d, int *n)
{
    (void)p;
    *d = t->data;
    *n = t->w * size_of(t->format) + 32; /* a gap behind each row, never to be looked at */
    return 0;
}
static void real_SDL_UnlockTexture(SDL_Texture *t) { (void)t; unlocks++; }
#include "drastic-first.h"

static void fill(SDL_Texture *t, uint32_t color)
{
    int size = size_of(t->format), pitch = t->w * size + 32;
    memset(t->data, 0x5a, (size_t)pitch * t->h);
    for (int y = 0; y < t->h; y++)
        for (int x = 0; x < t->w; x++)
            memcpy(t->data + y * pitch + x * size, &color, (size_t)size);
}
/* One picture on that screen. True when black was drawn for it. */
static bool picture(SDL_Texture *t, bool locks, int odd)
{
    static const SDL_Rect place = { 40, 0, 640, 480 };
    SDL_Renderer r = { .color = { 1, 2, 3, 4 } };
    int size = size_of(t->format), pitch = t->w * size + 32;
    if (odd >= 0)
        t->data[(t->h - 1) * pitch + odd * size] ^= 0x80;
    if (locks) {
        void *pixels;
        int n;
        assert(!SDL_LockTexture(t, NULL, &pixels, &n) && pixels == t->data && n == pitch);
        SDL_UnlockTexture(t);
    } else
        assert(!SDL_UpdateTexture(t, NULL, t->data, pitch));
    bool black = !first.seen && first_black(&r, t, &place);
    assert(black == (r.black == 1) && r.color[0] == 1 && r.color[3] == 4);
    assert(!black || (r.at.x == 40 && r.at.w == 640));
    return black;
}
static void start(void) { memset(&first, 0, sizeof(first)); }

int main(void)
{
    static const struct { Uint32 format; uint32_t white, other; } kinds[] = {
        { SDL_PIXELFORMAT_RGB565, 0xffff, 0x001f }, { SDL_PIXELFORMAT_RGB565, 0xffdf, 0 },
        { SDL_PIXELFORMAT_ARGB8888, 0xffffffff, 0xff000000 }, { SDL_PIXELFORMAT_ARGB8888, 0xfffbfbfb, 0xffc0c0c0 },
        { SDL_PIXELFORMAT_RGB888, 0x00f8f8f8, 0x00123456 }, { SDL_PIXELFORMAT_ABGR8888, 0xffffffff, 0xff101010 },
    };
    for (unsigned k = 0; k < sizeof(kinds) / sizeof(*kinds); k++)
        for (int locks = 0; locks < 2; locks++) {
            SDL_Texture top = { kinds[k].format, 512, 384, malloc(384 * (512 * 4 + 32)) };
            SDL_Texture bottom = top, menu = { SDL_PIXELFORMAT_ARGB8888, 32, 32, malloc(32 * (32 * 4 + 32)) };
            bottom.data = malloc(384 * (512 * 4 + 32));
            screens[0] = &top, screens[1] = &bottom;
            start();
            fill(&top, kinds[k].white), fill(&bottom, kinds[k].white), fill(&menu, 0xffffffff);
            for (int i = 0; i < 3; i++)
                assert(picture(&top, locks, -1) && picture(&bottom, locks, -1) && !first.seen);
            /* Nothing but the two screens. */
            assert(!picture(&menu, locks, -1) && !first.seen);
            /* One pixel in the last corner is a picture, on both screens from then on. */
            assert(!picture(&bottom, locks, 511) && first.seen);
            assert(!picture(&top, locks, -1));
            /* From then on nothing is looked at any more. */
            looks = updates = unlocks = 0;
            assert(!picture(&top, locks, -1) && !picture(&bottom, locks, -1));
            assert(!looks && (locks ? unlocks : updates) == 2);
            /* A game that begins with a picture of its own, gray or black included. */
            start();
            fill(&top, kinds[k].other);
            assert(!picture(&top, locks, -1) && first.seen);
            free(top.data), free(bottom.data), free(menu.data);
            screens[0] = screens[1] = NULL;
        }
    /* A kind of pixel this doesn't know: as DraStic asked. */
    SDL_Texture odd = { SDL_PIXELFORMAT_ARGB1555, 256, 192, malloc(192 * (256 * 2 + 32)) };
    screens[2] = &odd;
    start();
    fill(&odd, 0x7fff);
    assert(!picture(&odd, true, -1));
    free(odd.data);
    puts("ok - black until a screen shows something, and nothing looked at after that");
    return 0;
}
'''

copy = "\n".join(added)
for name in ("UpdateTexture", "LockTexture", "UnlockTexture"):
    assert re.search(rf'real_SDL_{name} = dlsym\(RTLD_NEXT, "SDL_{name}"\);', copy), name
assert copy.index('#include "drastic-first.h"') < copy.index("first_black(renderer, texture, dstrect)")
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp, "first.c")
    source.write_text(TEST)
    program = Path(tmp, "first")
    subprocess.run(["cc", "-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                    "-fno-sanitize-recover=all", f"-I{ROOT / 'tools/system'}", str(source), "-o", str(program)], check=True)
    subprocess.run([str(program)], check=True, timeout=60)
