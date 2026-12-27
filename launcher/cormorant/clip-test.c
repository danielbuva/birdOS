/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Real row composition: wide glyphs must stop at the LCD boundary even
 * while an adjacent row is moving through the window. */
#define BIRD_LOOK "cormorant/look.h"
#define main film_main
#include "../../tools/look/film.c"
#undef main

static u32 test_screen[FW * FH + 32] __attribute__((aligned(16)));

int main(void)
{
    static u8 glyph[25];
    static const char name[] = "\1\200\1\200\1\200";
    for (u32 i = 0; i < 12U; i++) glyph[1U + 2U*i] = 255U, glyph[2U + 2U*i] = 15U;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    look_drew = 1U;
    menu_glyphs = glyph;
    menu_wide_glyphs = 1U;
    view = VIEW_MENU;
    menu_page = MENU_NODE_HOME;
    menu_row_count = 7U;
    for (u32 i = 0; i < menu_row_count; i++) {
        menu_row[i] = (u8)(i + 1U);
        menu_node[i + 1U].label = name;
    }
    u32 *screen = test_screen + 16U;
    struct fk state = { .count = 7U, .sel = 3U, .home = 1, .t = 256, .enter = 256 };
    for (int off = -256; off <= 256; off += 64) {
        for (u32 i = 0; i < FW * FH + 32U; i++) test_screen[i] = 0x192ad3U;
        ink_into(screen, FW, FH);
        selection = state.sel;
        state.off = off;
        co_menu(&state);
        int inside = 0;
        for (int y = 0; y < FH; y++) for (int x = 0; x < FW; x++) {
            if ((screen[y * FW + x] & 0xffffffU) != CO_DIM) continue;
            if (y < 108 || y >= 342) {
                fprintf(stderr, "Wide row ink outside the LCD\n");
                return 1;
            }
            inside++;
        }
        if (!inside || ink_to != screen || ink_w != FW || ink_h != FH ||
            ink_top != 0 || ink_end != FH) { fprintf(stderr, "row/context off=%d inside=%d ink=%d,%d,%d,%d\n",off,inside,ink_w,ink_h,ink_top,ink_end); return 1; }
        for (u32 i = 0; i < 16; i++)
            if (test_screen[i] != 0x192ad3U || test_screen[FW * FH + 16U + i] != 0x192ad3U) return 1;
    }
    return 0;
}
