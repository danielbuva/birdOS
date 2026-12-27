/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A DS game that starts leaves its screens switched off for a moment, and DraStic shows
 * that as white: 784 ms of it in the game measured on a handheld. They stay black until
 * one of them shows anything else, once for each start (docs/EMULATORS.md).
 *
 * For drastic-touch.patch, which hooks the calls that fill a screen's texture. After the
 * first picture they only pass on what DraStic asked. */
#ifndef DRASTIC_FIRST_H
#define DRASTIC_FIRST_H
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

static struct {
    bool seen;                  /* a screen has shown a picture */
    bool white[4];              /* of the textures in screens[] */
    const void *pixels;         /* between lock and unlock */
    int pitch, w, h;
} first;

/* One color all over, and that one white. A screen's colors have five or six bits. */
static bool first_white(const uint8_t *pixels, int pitch, Uint32 format, int w, int h)
{
    uint32_t p = 0;
    int size;
    switch (format) {
    case SDL_PIXELFORMAT_RGB565: case SDL_PIXELFORMAT_BGR565:
        size = 2;
        memcpy(&p, pixels, 2);
        if ((p & 0xf7de) != 0xf7de)
            return false;
        break;
    case SDL_PIXELFORMAT_ARGB8888: case SDL_PIXELFORMAT_ABGR8888:
    case SDL_PIXELFORMAT_RGB888: case SDL_PIXELFORMAT_BGR888:
        size = 4;
        memcpy(&p, pixels, 4);
        if ((p & 0xf8f8f8) != 0xf8f8f8)
            return false;
        break;
    default:
        return false;
    }
    if (w < 1 || h < 1 || memcmp(pixels, pixels + size, (size_t)(w - 1) * size))
        return false;
    for (int y = 1; y < h; y++)
        if (memcmp(pixels, pixels + y * (ptrdiff_t)pitch, (size_t)w * size))
            return false;
    return true;
}

/* The place of a screen's texture in screens[], or -1 for any other. */
static int first_screen(SDL_Texture *texture)
{
    for (int i = 0; i < 4 && texture; i++)
        if (screens[i] == texture)
            return i;
    return -1;
}

static void first_filled(int i, SDL_Texture *texture, const void *pixels, int pitch, int w, int h)
{
    Uint32 format;
    if (SDL_QueryTexture(texture, &format, NULL, NULL, NULL))
        return;
    first.white[i] = first_white(pixels, pitch, format, w, h);
    first.seen = !first.white[i];
}

int SDL_UpdateTexture(SDL_Texture *texture, const SDL_Rect *part, const void *pixels, int pitch)
{
    int i = first.seen ? -1 : first_screen(texture), w, h;
    if (i >= 0 && pixels && !SDL_QueryTexture(texture, NULL, NULL, &w, &h))
        first_filled(i, texture, pixels, pitch, part ? part->w : w, part ? part->h : h);
    return real_SDL_UpdateTexture(texture, part, pixels, pitch);
}

int SDL_LockTexture(SDL_Texture *texture, const SDL_Rect *part, void **pixels, int *pitch)
{
    int result = real_SDL_LockTexture(texture, part, pixels, pitch);
    first.pixels = NULL;
    if (!first.seen && !result && first_screen(texture) >= 0 &&
        !SDL_QueryTexture(texture, NULL, NULL, &first.w, &first.h)) {
        first.pixels = *pixels;
        first.pitch = *pitch;
        if (part)
            first.w = part->w, first.h = part->h;
    }
    return result;
}

void SDL_UnlockTexture(SDL_Texture *texture)
{
    int i = first.seen || !first.pixels ? -1 : first_screen(texture);
    if (i >= 0)
        first_filled(i, texture, first.pixels, first.pitch, first.w, first.h);
    first.pixels = NULL;
    real_SDL_UnlockTexture(texture);
}

/* True when a black screen went there instead. */
static bool first_black(SDL_Renderer *r, SDL_Texture *texture, const SDL_Rect *place)
{
    int i = first.seen ? -1 : first_screen(texture);
    Uint8 red, green, blue, alpha;
    if (i < 0 || !first.white[i] || SDL_GetRenderDrawColor(r, &red, &green, &blue, &alpha))
        return false;
    SDL_SetRenderDrawColor(r, 0, 0, 0, 255);
    SDL_RenderFillRect(r, place);
    SDL_SetRenderDrawColor(r, red, green, blue, alpha);
    return true;
}
#endif
