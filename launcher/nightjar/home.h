/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Home and the object shown by itself on a page. Included by nightjar.h. */

/* A page with just one object uses the same slots and deferred reads as a grid. */
static struct ni_slot *nj_single;

/* The eight lights gather in two arcs, then drift apart again. Perspective
 * makes the nearer lights larger. The tail retraces the same orbit. */
static void nj_orbit(int cx, int cy, u32 t, int around) {
    u32 bank = t / 21U, spin = t / 7U;
    int pitch = 77 + (nj_sin(t / 14U) * (around ? 16 : 23) >> 14);
    int radius = around ? 116 : 92;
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

/* The orbit lights graze dark plastic and the edge of each jacket. Add
 * that light just inside the silhouette, keeping the partial coverage. */
static void nj_rim(u32 *pose) {
    const int w = NI_CHOSEN;
    for (int i = w + 1; i < w * (w - 1) - 1; i++) {
        u32 p = pose[i], a = p >> 24;
        if (!a) continue;
        u32 across = (pose[i - 1] >> 24) + (pose[i + 1] >> 24);
        u32 above = pose[i - w] >> 24, below = pose[i + w] >> 24;
        if (across + above + below == 1020U) continue;
        u32 rim = (510U - across + (255U - above) * 2U + (255U - below) / 2U) / 5U;
        u32 light = (0x9700ffU * a >> 8 & 0xff00ffU) | (0xce00U * a >> 8 & 0x00ff00U);
        pose[i] = (a << 24) | nj_mix(p, light, rim);
    }
}

/* The two small poses fit in the space used for one close-up. Keep the
 * outgoing pose while the new model loads, including on the press itself. */
_Static_assert(2 * NI_CHOSEN * NI_CHOSEN <= NI_LARGE * NI_LARGE, "two poses");

static float nj_home_size(const struct ni_slot *s) {
    return s->thing.mesh && s->thing.mesh[10] && s->thing.mesh[10] <= 152U ?
           (float)s->thing.mesh[10] : 124.0f;
}

static void nj_object(int cx, int cy, int custom, u32 item, u32 age, u32 t, int missing) {
    static u32 *current, *previous;
    static u32 showing = ~0U;
    if (!nj_at.direction || item != showing) {
        previous = nj_at.direction ? current : 0;
        if (item != showing || (!nj_at.direction && age <= NJ_FRAME_MS)) current = 0;
        showing = item;
    }
    struct ni_slot *s = nj_single = ni_for(item);
    int bob = nj_sin(t / 2U) * 3 >> 14;
    int x = cx - NI_CHOSEN / 2, y = cy - NI_CHOSEN / 2 + bob;
    u32 share = custom ? 256U : 222U;
    u32 in = age < 90U ? age * 256U / 90U : 256U;
    if (previous && in < 256U)
        ni_put(previous, NI_CHOSEN, x, y - nj_at.direction * (int)in / 20, share * (256U - in) * (256U - in) >> 16);
    if (s->fine && (s->thing.mesh || item < ITEM_NODE || item >= ITEM_SYSTEM || missing ||
                    (item & ITEM_INDEX) > MENU_ROOTS)) {
        if (age <= NJ_FRAME_MS) {
            if (!previous) ni_put(s->sprite, NI_CELL, cx - NI_CELL / 2, cy - NI_CELL / 2, share);
        } else {
            float size = custom ? nj_home_size(s) : 97.0f;
            if (age < NJ_MOVE_MS) size *= .87f + .13f * (float)age / NJ_MOVE_MS;
            if (!current) current = previous == ni_front ? ni_front + NI_CHOSEN * NI_CHOSEN : ni_front;
            ni_screen(s, t);
            ni_turn_into(s, NI_CHOSEN, size, age, current);
            nj_rim(current);
            ni_put(current, NI_CHOSEN, x, y + nj_at.direction * (int)(256U - in) / 20,
                   previous ? share * (256U - ((256U - in) * (256U - in) >> 8)) >> 8 : share);
        }
    } else if (missing && !previous) nj_center(&nj_big, cx, cy, "?", NJ_YELLOW, 256U, 64);
}

static void nj_home(u32 t, u64 now) {
    u32 count = menu_row_count;
    if (!count || selection >= count) return;
    u32 item = item_on_row(selection);
    int pinned = menu_row[selection] >= HOME_TILE_FIRST;
    int missing = pinned && nj_unresolved(item) && nj_files_ready && !tile_waits(selection);
    int custom = pinned;
    for (u32 i = 0; !custom && i < count; i++) custom = menu_row[i] >= HOME_TILE_FIRST;
    int cx = custom ? 208 : 271, label = custom ? 508 : 456;
    u32 age = (u32)(now - nj_at.moved);
    int offset = 0;
    if (age < NJ_MOVE_MS) {
        int left = (int)(NJ_MOVE_MS - age);
        offset = nj_at.direction * 44 * left * left / (int)(NJ_MOVE_MS * NJ_MOVE_MS);
    }
    nj_light(cx, 231, custom ? 119 : 99, 0x274780U, 150U);
    nj_orbit(cx, 231, t, custom);
    if (nj_files_ready && (missing || !nj_unresolved(item))) {
        ni_stamp++;
        nj_object(cx, 231, custom, item, age, t, missing);
    }
    /* The center stays in reach even when Home holds all eighteen tiles. */
    int reach = 2;
    int small = (int)count <= reach * 2 + 1;
    int start = small ? -(int)selection : -reach;
    int last = small ? start + (int)count - 1 : reach;
    if (!small && offset > 0) start--;
    if (!small && offset < 0) last++;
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
            nj_title_center(label, y, name, custom ? 342 : 266, missing ? NJ_YELLOW : NJ_CYAN, 256U);
        } else {
            int distance = y < 231 ? 231 - y : y - 231;
            u32 alpha = small ? 221U : (u32)(256 - distance * (custom ? 5 : 6) / 5);
            int edge = custom ? 96 : 82;
            if (!small && distance > edge) alpha = distance >= edge + 39 ? 0 : alpha * (u32)(edge + 39 - distance) / 39U;
            int room = custom ? 342 : 276;
            const struct nj_font *font = &nj_mid;
            if (custom && nj_width(font, name) > room) {
                font = &nj_small;
                if (nj_width(font, name) > room) {
                    for (const char *p = name; *p; p++)
                        if (string_starts_with(p, " - ") && p[3]) name = p + 3;
                }
            }
            nj_center(font, label, y, name, NJ_GREY, row_is_muted(i) ? alpha / 2U : alpha, room);
        }
    }
    if (custom) {
        char index[16];
        u32 n = append_number(index, 0, selection + 1U);
        n = append_text(index, n, " / ");
        n = append_number(index, n, count);
        index[n] = 0;
        nj_center(&nj_small, cx, 396, index, NJ_GREY, 225U, 136);
    }
    if (pinned && item < ITEM_MEDIA) {
        char system[64];
        nj_center(&nj_small, cx, 371, nj_title(ITEM_SYSTEM | catalog_entry_system(item), system, sizeof(system)),
                  NJ_WHITE, 230U, 326);
    }
}
