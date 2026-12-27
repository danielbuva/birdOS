/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Exercise the real neighboring-row writer without a display or a card. */
#define BIRD_LOOK "condor/look.h"
#define main film_main
#include "../../tools/look/film.c"
#undef main

static int check(const char *value, int wide)
{
    static u8 glyphs[64] = {1};
    menu_glyphs = wide ? glyphs : 0;
    menu_node[MENU_NODE_MANAGE_GAMES_POWER].label = "MODE";
    snprintf(setting_text[SETTING_POWER_MODE], sizeof(setting_text[SETTING_POWER_MODE]),
             "MODE %s", value);
    view = VIEW_MENU;
    menu_page = MENU_NODE_MANAGE_GAMES;
    menu_row_count = 1;
    menu_row[0] = MENU_NODE_MANAGE_GAMES_POWER;
    condor_op_count = condor_pool_used = 0;
    condor_peek(0, 60);
    int dots = 0;
    for (u32 i = 0; i < condor_op_count; i++) {
        const struct condor_op *op = &condor_op[i];
        if (op->kind != CONDOR_WORDS) continue;
        if (op->x + op->w > CONDOR_RIGHT) {
            fprintf(stderr, "Neighboring value exceeds its right edge\n");
            return 1;
        }
        if (op->length == 3 && !memcmp(op->text, "...", 3)) dots++;
        if (wide) for (u32 j = 0; j < op->length; j++) {
            u8 c = (u8)op->text[j];
            if (c >= 0x80U) return 1;
            if (c == 2U) {
                if (++j >= op->length || (u8)op->text[j] < 0x80U) return 1;
            }
        }
    }
    return dots != 1;
}

int main(void)
{
    char wide[25];
    for (u32 i = 0; i < 12U; i++) wide[2U*i] = 2, wide[2U*i+1U] = (char)0x80;
    wide[24] = 0;
    if (check("EQUILIBRADO", 0) || check(wide, 1)) return 1;
    return 0;
}
