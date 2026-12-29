/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Home and the object shown by itself on a page. Included by nightjar.h. */

/* A page with just one object uses the same slots and deferred reads as a grid. */
static struct ni_slot *nj_single;

/* The lights share one orbit. Its plane turns slowly while the lights run
 * around it. Sample the same curve a little earlier for each fading tail. */
static void nj_orbit(int cx, int cy, u32 t, int around) {
    u32 bank = t / 25U, spin = t / 6U;
    int pitch = (around ? 76 : 80) + (nj_sin(t / 17U) * (around ? 18 : 32) >> 14);
    int radius = around ? 116 : 94;
    int ca = nj_cos(bank), sa = nj_sin(bank), cp = nj_cos((u32)pitch), sp = nj_sin((u32)pitch);
    for (int step = 14; step >= 0; step--) {
        for (u32 i = 0; i < 8U; i++) {
            u32 angle = spin + i * 128U - (u32)step * 6U;
            int flat = nj_sin(angle) * cp >> 14, z = nj_sin(angle) * sp >> 14;
            int scale = radius * 1024 / (1024 - (z >> 7));
            int dx = (nj_cos(angle) * ca - flat * sa) >> 14;
            int dy = (nj_cos(angle) * sa + flat * ca) >> 14;
            int x = cx + (dx * scale >> 14), y = cy + (dy * scale >> 14);
            int size = 19 + (z * 5 >> 14);
            u32 glow = (u32)(196 + (z * 50 >> 14));
            if (step) {
                nj_light(x, y, size * (24 - step) / 28, 0x2960b4U, glow * (u32)(15 - step) >> 6);
            } else {
                nj_light(x, y, size + 13, 0x244b98U, glow * 3U >> 3);
                nj_light(x, y, size, 0x79ccffU, glow * 5U >> 3);
                nj_light(x, y, size / 2, 0xc2eaffU, glow);
                nj_light(x, y, size / 3, 0xffffffU, 256U);
            }
        }
    }
}

static void nj_center(const struct nj_font *font, int x, int y, const char *name,
                      u32 tone, u32 alpha, int room) {
    int w = nj_width(font, name);
    (void)nj_text(font, x - (w < room ? w : room) / 2, y, name, tone, alpha, room);
}

/* Break near the middle, preferring words. Never lose the suffix that tells
 * two games in a series apart just because the common prefix is long. */
static void nj_title_center(int x, int y, const char *name, int room, u32 color, u32 alpha) {
    const struct nj_font *font = &nj_big;
    int width = nj_width(font, name);
    if (width <= room) {
        nj_center(font, x, y, name, color, alpha, room);
        return;
    }
    char left[128];
    for (u32 i = 0; name[i] && i + 1U < sizeof(left); i++) {
        if (i && string_starts_with(name + i, " - ") && name[i + 3U]) {
            left[i] = 0;
            if (nj_width(&nj_mid, left) <= room && nj_width(&nj_mid, name + i + 3U) <= room) {
                nj_center(nj_width(&nj_big, left) <= room ? &nj_big : &nj_mid,
                          x, y - 14, left, color, alpha, room);
                nj_center(&nj_mid, x, y + 15, name + i + 3U, color, alpha, room);
                return;
            }
        }
        left[i] = name[i];
    }
    if (width > room * 2 - 42) font = &nj_mid;
    if (nj_width(font, name) > room * 2 - 36) font = &nj_small;
    u32 n = 0U, cut = 0U;
    int best = 0x7fffffff;
    while (name[n] && n + 1U < sizeof(left)) {
        left[n] = 0;
        if (n && ((u8)name[n] & 0xc0U) != 0x80U) {
            int a = nj_width(font, left);
            if (a > room) break;
            int b = nj_width(font, name + n + (name[n] == ' '));
            int cost = (a < b ? b - a : a - b) + (name[n] == ' ' ? 0 : room) + (b > room ? 2 * room : 0);
            if (cost < best) best = cost, cut = n;
        }
        left[n] = name[n];
        n++;
    }
    left[cut] = 0;
    if (cut >= 2U && left[cut - 2U] == ' ' && left[cut - 1U] == '-') left[cut - 2U] = 0;
    int dy = font == &nj_big ? 16 : font == &nj_mid ? 13 : 11;
    nj_center(font, x, y - dy, left, color, alpha, room);
    nj_center(font, x, y + dy, name + cut + (name[cut] == ' '), color, alpha, room);
}

static int nj_unresolved(u32 item) {
    return item >= (ITEM_NODE | HOME_TILE_FIRST) && item < (ITEM_NODE | (HOME_TILE_FIRST + HOME_MAX));
}

static void nj_home(u32 t, u64 now) {
    u32 count = menu_row_count;
    if (!count || selection >= count) return;
    u32 item = item_on_row(selection);
    int pinned = menu_row[selection] >= HOME_TILE_FIRST;
    int missing = pinned && nj_unresolved(item) && nj_files_ready && !tile_waits(selection);
    int custom = pinned;
    for (u32 i = 0; !custom && i < count; i++) custom = menu_row[i] >= HOME_TILE_FIRST;
    int cx = custom ? 176 : 248, label = custom ? 512 : 469;
    u32 age = (u32)(now - nj_at.moved);
    int offset = 0;
    if (age < NJ_MOVE_MS) {
        int left = (int)(NJ_MOVE_MS - age);
        offset = nj_at.direction * 46 * left * left / (int)(NJ_MOVE_MS * NJ_MOVE_MS);
    }
    nj_light(cx, 231, custom ? 111 : 88, 0x243e71U, 124U);
    nj_orbit(cx, 231, t, custom);
    if (nj_files_ready && (missing || !nj_unresolved(item))) {
        ni_stamp++;
        nj_single = ni_for(item);
        if (nj_single->fine && (nj_single->thing.mesh || pinned)) {
            int bob = nj_sin(t / 2U) * 3 >> 14;
            u32 share = custom ? 256U : 209U;
            if (age <= NJ_FRAME_MS) {
                ni_put(nj_single->sprite, NI_CELL, cx - NI_CELL / 2, 231 - NI_CELL / 2, share);
            } else {
                float size = custom ? 124.0f : 96.0f;
                if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY && nj_single->kind == NS_K_CDBOX)
                    size = 138.0f;
                if (age < NJ_MOVE_MS) size *= .87f + .13f * (float)age / NJ_MOVE_MS;
                ni_screen(nj_single, t);
                ni_turn(nj_single, NI_CHOSEN, size, age);
                ni_put(ni_front, NI_CHOSEN, cx - NI_CHOSEN / 2, 231 - NI_CHOSEN / 2 + bob, share);
            }
        } else if (missing) nj_center(&nj_big, cx, 231, "?", NJ_YELLOW, 256U, 64);
    }
    /* The center stays in reach even when Home holds all eighteen tiles. */
    int reach = custom ? 3 : 2;
    int small = (int)count <= reach * 2 + 1;
    int start = small ? -(int)selection : -reach;
    int last = small ? start + (int)count - 1 : reach;
    for (int j = start; j <= last; j++) {
        u32 i = (u32)((int)(selection + count) + j) % count;
        char title[128];
        const char *name = nj_title(!j ? item : item_on_row(i), title, sizeof(title));
        int base = small ? 231 + (2 * (int)i - (int)count + 1) * (custom ? 27 : 21)
                         : 231 + j * (custom ? 42 : 41) + offset;
        int y = base + (custom && j && !small ? (j < 0 ? -12 : 12) : 0);
        if (!j) {
            int half = nj_width(&nj_big, name) / 2;
            if (half > 136) half = 136;
            for (int x = 0; x <= half; x += 25) {
                nj_light(label + x, y, 35, 0x08548cU, 54U);
                if (x) nj_light(label - x, y, 35, 0x08548cU, 54U);
            }
            nj_title_center(label, y, name, custom ? 354 : 312, missing ? NJ_YELLOW : NJ_CYAN, 256U);
        } else {
            int distance = y < 231 ? 231 - y : y - 231;
            u32 alpha = small ? 222U : (u32)(distance < 155 ? 256 - distance * (custom ? 3 : 6) / 5 : 95);
            nj_center(&nj_mid, label, y, name, NJ_GREY, row_is_muted(i) ? 93U : alpha, 338);
        }
    }
    if (custom) {
        char index[16];
        u32 n = append_number(index, 0, selection + 1U);
        n = append_text(index, n, " / ");
        n = append_number(index, n, count);
        index[n] = 0;
        nj_center(&nj_small, cx, 394, index, NJ_GREY, 225U, 136);
    }
    if (pinned && item < ITEM_MEDIA) {
        char system[64];
        nj_center(&nj_small, cx, 371, nj_title(ITEM_SYSTEM | catalog_entry_system(item), system, sizeof(system)),
                  NJ_WHITE, 230U, 326);
    }
}
