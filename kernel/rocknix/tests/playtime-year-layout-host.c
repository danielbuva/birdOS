/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Wide third cover, both today's 640-pixel art and a card with older art. */
#define main playtime_main
#include "../../../apps/playtime/screen.c"
#undef main
#include "playtime-ordinary-fixture.h"
#include <assert.h>

static struct kit_event back(int limit, void *data)
{
    (void)limit;
    (void)data;
    return (struct kit_event){ KIT_QUIT, 0 };
}

static char game[] = "/storage/roms/GBA/A game with a long original title and a second line.gba";

static void make_cover(unsigned width)
{
    struct { struct art_head h; struct art_entry e; } table = {
        .h = { .magic = ART_MAGIC, .serial = 1, .count = 1 },
        .e = { .game = art_hash(game), .picture = 1, .width = width, .height = 120, .kind = 'B' }
    };
    table.h.sum = art_sum(&table.h);
    FILE *out = fopen("GBA.a", "wb");
    assert(out && fwrite(&table, sizeof(table), 1, out) == 1 && !fclose(out));
    out = fopen("GBA.pix", "wb");
    const uint16_t red[] = { 0xf800, 0xf800, 0, 0 };
    assert(out);
    for (unsigned i = 0; i < art_bytes(width, 120); i += sizeof(red))
        assert(fwrite(red, sizeof(red), 1, out) == 1);
    assert(!fclose(out));
}

static void check_year(int width)
{
    struct kit_list list = empty_list;
    draw_view(&list, YEAR, ALL, BY_DAY, 2026, true);
    assert(played.n == 3 && !strcmp(played.at[2].path, game));
    int left = KIT_W / 2 + 110, height = 120 * 200 / width, top = 148 + (132 - height) / 2;
    const uint32_t *canvas = kit_canvas();
    for (int y = 0; y < KIT_H; y++)
        for (int x = 0; x < KIT_W; x++) {
            bool inside = x >= left && x < left + 200 && y >= top && y < top + height;
            assert((canvas[y * KIT_W + x] == 0xff0000) == inside);
        }
    /* The footer must leave every month label intact. */
    uint32_t chart[30 * KIT_W];
    memcpy(chart, canvas + 400 * KIT_W, sizeof(chart));
    assert(save_card(2026, false));
    assert(!memcmp(chart, canvas + 400 * KIT_W, sizeof(chart)));
    if (width == ART_WIDTH)
        assert(fwrite(canvas, sizeof(*canvas), KIT_W * KIT_H, stdout) == KIT_W * KIT_H);
    details(game);
    for (int y = 80; y < 420; y++)
        for (int x = KIT_W - 10; x < KIT_W; x++)
            assert(canvas[y * KIT_W + x] == KIT_BACK);
}

int main(void)
{
    setenv("BIRD_PLAYTIME_ART", ".", 1);
    setenv("BIRD_MEDIA", ".", 1);
    fixture_totals();
    titles[2].path = game;
    titles[2].first = titles[2].last = now_epoch;
    for (size_t i = 0; i < totals.title_days.n; i++)
        if (title_days[i].path == c)
            title_days[i].path = game;
    kit_open_inside(back, NULL);
    make_cover(ART_NARROW_WIDTH);
    check_year(ART_NARROW_WIDTH);
    make_cover(ART_WIDTH);
    check_year(ART_WIDTH);
    return 0;
}
