/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Home and the object shown by itself on a page. Included by nightjar.h. */

/* A page with just one object uses the same slots and deferred reads as a grid. */
static struct ni_slot *nj_single;

/* The eight lights gather in two arcs, then drift apart again. Perspective
 * makes the nearer lights larger. The tail retraces the same orbit. */
static void nj_orbit(int cx, int cy, u32 t, int around) {
    u32 bank = t / 21U, spin = t / 7U;
    int pitch = 77 + (nj_sin(t / 14U) * (around ? 16 : 23) >> 14);
    int radius = around ? 108 : 92;
    int ca = nj_cos(bank), sa = nj_sin(bank), cp = nj_cos((u32)pitch), sp = nj_sin((u32)pitch);
    int step = 85 + (nj_sin(t / 13U + 187U) * 34 >> 14);
    for (int tail = 21; tail >= 0; tail--) {
        for (u32 i = 0; i < 8U; i++) {
            u32 angle = spin + (i & 4U) * 128U + (i & 3U) * (u32)step - (u32)tail * 4U;
            int flat = nj_sin(angle) * cp >> 14, z = nj_sin(angle) * sp >> 14;
            int scale = radius * 1024 / (1024 - (z >> (around ? 7 : 6)));
            int dx = (nj_cos(angle) * ca - flat * sa) >> 14;
            int dy = (nj_cos(angle) * sa + flat * ca) >> 14;
            int x = cx + (dx * scale >> 14), y = cy + (dy * scale >> 14);
            int pulse = nj_sin(t / 3U + i * 319U) >> 13;
            int size = 18 + (z * 10 >> 14) + pulse;
            u32 glow = (u32)(177 + (z * 104 >> 14) + pulse * 9);
            if (tail) {
                nj_light(x, y, size / 3 + 3, 0x3366b4U, glow * (u32)(23 - tail) >> 7);
            } else {
                nj_light(x, y, size + 13, 0x1c4396U, glow * 3U >> 3);
                nj_light(x, y, size, 0x78bbf8U, glow * 5U >> 3);
                nj_light(x, y, size / 2, 0xd8f3ffU, glow);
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

static void nj_two_lines(const struct nj_font *font, int x, int y, const char *name,
                         int room, u32 color, u32 alpha) {
    char left[128];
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
    nj_two_lines(font, x, y, name, room, color, alpha);
}

static int nj_unresolved(u32 item) {
    return item >= (ITEM_NODE | HOME_TILE_FIRST) && item < (ITEM_NODE | (HOME_TILE_FIRST + HOME_MAX));
}

/* The orbit lights graze dark plastic and the edge of each jacket. Add
 * that light just inside the silhouette, keeping the partial coverage. */
static int nj_rim(u32 *pose, int w, const struct ni_slot *s) {
    int dark = s->kind == NS_K_BLACK16 || s->kind == NS_K_CART_WIDE ||
               (s->model && string_equal(s->model, "#listen"));
    int first = 0, last = 0;
    for (int i = w + 1; i < w * (w - 1) - 1; i++) {
        u32 p = pose[i], a = p >> 24;
        if (!a) continue;
        if (!first) first = i;
        last = i;
        if (dark && a == 255U && ((p >> 8) & 255U) < 70U) pose[i] = p = (255U << 24) | nj_mix(p, 0x93b4e9U, 32U);
        u32 across = (pose[i - 1] >> 24) + (pose[i + 1] >> 24);
        u32 above = pose[i - w] >> 24, below = pose[i + w] >> 24;
        if (across + above + below == 1020U) continue;
        u32 rim = (510U - across + (255U - above) * 2U + (255U - below) / 2U) / 5U;
        if (dark) rim += (255U - above) / 4U + (510U - across) / 12U;
        if (rim > 256U) rim = 256U;
        u32 light = (0x9700ffU * a >> 8 & 0xff00ffU) | (0xce00U * a >> 8 & 0x00ff00U);
        pose[i] = (a << 24) | nj_mix(p, light, rim);
    }
    /* When a lid is shut, use the space above it. */
    return first ? (w - first / w - last / w - 1) / 2 : 0;
}

/* Leave room for the spread of an open case, or an open lid with
 * the controller below it. Other objects use the smaller grid buffer. */
static int nj_home_side(const struct ni_slot *s) {
    return (s->kind == NS_K_CASE || s->kind == NS_K_CDBOX) ? 176 : NI_CHOSEN;
}

static float nj_home_size(const struct ni_slot *s) {
    float size = s->thing.mesh && s->thing.mesh[10] && s->thing.mesh[10] <= 152U ?
                 (float)s->thing.mesh[10] : 124.0f;
    return nj_home_side(s) > NI_CHOSEN ? size * 1.16f : size;
}

/* Allow two clear pixels in the 118-pixel buffer even when a large
 * earpiece or the corner of a page swings toward the viewer. */
static float nj_small_size(const struct ni_slot *s) {
    return .78f * nj_home_size(s);
}

static void nj_object(int cx, int cy, int custom, u32 item, u32 age, u32 t, int missing) {
    static int last_y, last_side;
    struct ni_slot *s = nj_single = ni_for(item);
    int side = custom ? nj_home_side(s) : NI_CELL;
    int x = cx - side / 2, y = cy - side / 2 + (nj_sin(t / 2U) * 3 >> 14);
    if (age <= NJ_FRAME_MS) {
        /* The old pose leaves on the press. No model draw or read precedes
         * the highlight. Only one item is visible in any frame. */
        if (last_side && nj_at.direction) ni_put(ni_front, last_side, cx - last_side / 2, last_y, 128U);
        else if (s->fine && (s->thing.mesh || custom))
            ni_put(s->sprite, NI_CELL, cx - NI_CELL / 2, cy - NI_CELL / 2, 256U);
        last_side = 0;
    } else if (s->fine && (s->thing.mesh || custom)) {
        float size = custom ? nj_home_size(s) : nj_small_size(s);
        if (age < NJ_MOVE_MS) {
            float left = (float)(NJ_MOVE_MS - age) / NJ_MOVE_MS;
            size *= 1.0f - .13f * left * left;
            y += nj_at.direction * (int)(left * left * 12.0f);
        }
        ni_screen(s, t);
        ni_turn(s, side, size, age);
        last_y = y + nj_rim(ni_front, side, s);
        last_side = side;
        ni_put(ni_front, side, x, last_y, 256U);
    } else if (missing) nj_center(&nj_big, cx, cy, "?", NJ_YELLOW, 256U, 64);
}

static int nj_home(u32 t, u64 now) {
    u32 count = menu_row_count;
    if (!count || selection >= count) return 0;
    u32 item = item_on_row(selection);
    int pinned = menu_row[selection] >= HOME_TILE_FIRST;
    int missing = pinned && nj_unresolved(item) && nj_files_ready && !tile_waits(selection);
    int custom = pinned;
    for (u32 i = 0; !custom && i < count; i++) custom = menu_row[i] >= HOME_TILE_FIRST;
    int cx = custom ? 220 : 274, label = custom ? 499 : 450;
    u32 age = (u32)(now - nj_at.moved);
    int offset = 0;
    if (age < NJ_MOVE_MS) {
        int left = (int)(NJ_MOVE_MS - age);
        offset = nj_at.direction * 44 * left * left / (int)(NJ_MOVE_MS * NJ_MOVE_MS);
    }
    nj_light(cx, 231, custom ? 114 : 90, 0x294b87U, 95U);
    nj_orbit(cx, 231, t, custom);
    if (nj_files_ready && (missing || !nj_unresolved(item))) {
        ni_stamp++;
        nj_object(cx, 231, custom, item, age, t, missing);
    }
    /* The center stays in reach even when Home holds all eighteen tiles. */
    int reach = 1;
    int small = (int)count <= reach * 2 + 1;
    int start = small ? -(int)selection : -reach;
    int last = small ? start + (int)count - 1 : reach;
    if (!small && offset > 0) start--;
    if (!small && offset < 0) last++;
    for (int j = start; j <= last; j++) {
        u32 i = (u32)((int)(selection + count) + j) % count;
        char title[128];
        u32 row_item = j ? item_on_row(i) : item;
        const char *name = nj_title(row_item, title, sizeof(title));
        int base = small ? 231 + (2 * (int)i - (int)count + 1) * (custom ? 27 : 21)
                         : 231 + j * (custom ? 42 : 41) + offset;
        int y = base + (custom && j && !small ? (j < 0 ? -12 : 12) : 0);
        if (!j) {
            int half = nj_width(&nj_big, name) / 2;
            if (half > 136) half = 136;
            for (int x = 0; x <= half; x += 25) {
                nj_light(label + x, y, 32, 0x08609eU, 31U);
                if (x) nj_light(label - x, y, 32, 0x08609eU, 31U);
            }
            nj_title_center(label, y, name, custom ? 290 : 266, missing ? NJ_YELLOW : NJ_CYAN, 256U);
        } else {
            int distance = y < 231 ? 231 - y : y - 231;
            u32 alpha = small ? 221U : (u32)(256 - distance * (custom ? 5 : 6) / 5);
            int edge = custom ? 54 : 41;
            if (!small && distance > edge) alpha = distance >= edge + 39 ? 0 : alpha * (u32)(edge + 39 - distance) / 39U;
            int room = custom ? 280 : 220;
            const struct nj_font *font = &nj_mid;
            /* Adjacent games in a series show their individual titles.
             * The selected one always includes the name of the series. */
            if (custom && row_item < ITEM_MEDIA) {
                for (const char *p = name; *p; p++)
                    if (string_starts_with(p, " - ") && p[3]) {
                        name = p + 3;
                        break;
                    }
            }
            if (nj_width(font, name) > room) font = &nj_small;
            nj_center(font, label, y, name, custom ? 0xb9c2d2U : NJ_GREY,
                      row_is_muted(i) ? alpha / 2U : alpha, room);
        }
    }
    if (custom) {
        char index[16];
        u32 n = append_number(index, 0, selection + 1U);
        n = append_text(index, n, " / ");
        n = append_number(index, n, count);
        index[n] = 0;
        nj_center(&nj_small, cx, home_made_of == HOME_STYLE_SYSTEMS ? 375 : 394, index, NJ_GREY, 225U, 136);
    }
    if (missing) {
        nj_center(&nj_small, cx, 371, "Unavailable", NJ_YELLOW, 250U, 304);
    } else if (pinned && item < ITEM_MEDIA) {
        char system[64];
        nj_center(&nj_small, cx, 371, nj_title(ITEM_SYSTEM | catalog_entry_system(item), system, sizeof(system)),
                  NJ_WHITE, 230U, 326);
    }
    return custom;
}
