/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Home and the object shown by itself on a page. Included by nightjar.h. */

static struct { int x, y, strength, size; } nj_spark[8];

/* Eight lights share a tilted orbit. Their paths diverge as they bank,
 * so the nearest ones can sweep past the smaller lights on the far side. */
static void nj_orbit(int cx, int cy, u32 t, int around) {
    /* Begin with a wide arc as Home comes into focus. */
    t += 9440U;
    u32 bank = t / 23U + 35U, spin = t / 7U;
    u32 pitch = (u32)(121 + (nj_sin(t / 12U + 450U) * 63 >> 14));
    int radius = around ? 110 : 90;
    int ca = nj_cos(bank), sa = nj_sin(bank), cp = nj_cos(pitch), sp = nj_sin(pitch);
    int step = 82 + (nj_sin(t / 12U + 141U) * 37 >> 14);
    /* A pair of fine streaks through the far side. */
    u32 tilt = 45U + (u32)(nj_sin(t / 10U) * 62 >> 14);
    int c = nj_cos(tilt), s = nj_sin(tilt);
    for (int k = -20; k <= 20; k++) {
        int u = k * radius / 20;
        int v = (nj_sin(t / 9U + (u32)k * 7U) * 21 >> 14);
        u32 light = (u32)(400 - k * k);
        for (int j = 0; j < 2; j++) {
            int x = cx + ((u * c - (v + j * 21) * s) >> 14);
            int y = cy + ((u * s + (v + j * 21) * c) >> 14);
            nj_light(x, y, j ? 9 : 13, 0x385bddU, light >> (j ? 4 : 5));
        }
    }
    for (int tail = 18; tail >= 0; tail--) {
        for (u32 i = 0; i < 8U; i++) {
            u32 angle = spin + (i & 4U) * 128U + (i & 3U) * (u32)step - (u32)tail * 5U;
            angle += (u32)(nj_sin(i * 202U + t / 5U) * 16 >> 14);
            int lat = (nj_sin(i * 387U + t / 9U - (u32)tail * 4U) * 53 >> 14);
            int w = nj_cos((u32)lat), h = nj_sin((u32)lat);
            int u = nj_cos(angle) * w >> 14, v = nj_sin(angle) * w >> 14;
            int flat = (v * cp + h * sp) >> 14, z = (v * sp - h * cp) >> 14;
            int scale = radius * 1024 / (1024 - (z >> 6));
            int dx = (u * ca - flat * sa) >> 14;
            int dy = (u * sa + flat * ca) >> 14;
            int x = cx + (dx * scale >> 14), y = cy + (dy * scale >> 14);
            int pulse = nj_sin(t / 3U + i * 319U) >> 13;
            int size = 17 + (z * 7 >> 14) + pulse;
            u32 glow = (u32)(173 + (z * 110 >> 14) + pulse * 9);
            if (tail) {
                nj_light(x, y, size / 3 + 3, 0x375fb6U, glow * (u32)(20 - tail) >> 7);
            } else {
                nj_spark[i].x = x - cx;
                nj_spark[i].y = y - cy;
                nj_spark[i].strength = (int)glow;
                nj_spark[i].size = size;
            }
        }
    }
}

/* The white cores go out as they pass behind the object. A handful of
 * samples from this pose keeps them from sticking to its moving edges. */
static u32 nj_clearance(const u32 *pose, int side, int x, int y) {
    if (!pose || x < -16 || x >= side + 16 || y < -16 || y >= side + 16) return 256U;
    int nearest = 256;
    for (int j = -16; j <= 16; j += 4) {
        if ((u32)(y + j) >= (u32)side) continue;
        const u32 *row = pose + (y + j) * side;
        for (int i = -16; i <= 16; i += 4) {
            if ((u32)(x + i) >= (u32)side || !(row[x + i] >> 30)) continue;
            int d = i*i + j*j;
            if (d < nearest) nearest = d;
        }
    }
    return nearest > 16 ? (u32)(nearest - 16) * 16U / 15U : 0U;
}

/* Finish the orbit as soon as the foreground for this frame is known. */
static void nj_foreground(int cx, int cy, const u32 *pose, int side, int top, u32 opacity) {
    for (int i = 0; i < 8; i++) {
        int x = cx + nj_spark[i].x, y = cy + nj_spark[i].y, size = nj_spark[i].size;
        u32 glow = (u32)nj_spark[i].strength;
        u32 open = nj_clearance(pose, side, nj_spark[i].x + side / 2, y - top);
        nj_light(x, y, size + 13, 0x224eabU, glow * (256U + open) * 3U >> 12);
        nj_light(x, y, size, 0x6ec2fbU, glow * (64U + open) >> 9);
        if (!open) continue;
        nj_light(x, y, size / 2, 0xd8f3ffU, (glow + 20U) * open >> 8);
        nj_light(x, y, size / 4 + 3, 0xffffffU, (glow < 148U ? glow + 108U : 256U) * open >> 8);
    }
    if (pose) ni_put(pose, side, cx - side / 2, top, opacity);
}

static void nj_center(const struct nj_font *font, int x, int y, const char *name,
                      u32 tone, u32 alpha, int room) {
    int w = nj_width(font, name);
    (void)nj_text(font, x - (w < room ? w : room) / 2, y, name, tone, alpha, room);
}

/* Share the same word breaks between centered and right-aligned titles. */
static const char *nj_split(const struct nj_font *font, const char *name, char left[128], int room) {
    u32 n = 0U, cut = 0U;
    int best = 0x7fffffff;
    while (name[n] && n < 127U) {
        left[n] = 0;
        if (n && ((u8)name[n] & 0xc0U) != 0x80U) {
            int a = nj_width(font, left);
            if (a > room) break;
            if (string_starts_with(name + n, " - ") && name[n + 3U] && nj_width(font, name + n + 3U) <= room)
                return name + n + 3U;
            int b = nj_width(font, name + n + (name[n] == ' '));
            int cost = (a < b ? b - a : a - b) + (name[n] == ' ' ? 0 : room) + (b > room ? 2 * room : 0);
            if (cost < best) best = cost, cut = n;
        }
        left[n] = name[n];
        n++;
    }
    left[cut] = 0;
    if (cut >= 2U && left[cut - 2U] == ' ' && left[cut - 1U] == '-') left[cut - 2U] = 0;
    return name + cut + (name[cut] == ' ');
}

static void nj_two_lines(const struct nj_font *font, int x, int y, const char *name,
                         int room, u32 color, u32 alpha) {
    char left[128];
    const char *right = nj_split(font, name, left, room);
    int dy = font == &nj_big ? 16 : font == &nj_mid ? 13 : 11;
    nj_center(font, x, y - dy, left, color, alpha, room);
    nj_center(font, x, y + dy, right, color, alpha, room);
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
        /* Only the silhouette receives the passing lights. */
        int x = i % w - w / 2, y = i / w - w / 2;
        u32 reflected = 0U;
        for (int j = 0; j < 8; j++) {
            int dx = x - nj_spark[j].x, dy = y - nj_spark[j].y;
            int near = 4096 - dx * dx - dy * dy;
            if (near > 0) reflected += (u32)(near * nj_spark[j].strength) >> 12;
        }
        if (reflected > 256U) reflected = 256U;
        rim = (rim * (213U + reflected) >> 8) + reflected / 5U;
        if (rim > 256U) rim = 256U;
        u32 light = (0x9700ffU * a >> 8 & 0xff00ffU) | (0xce00U * a >> 8 & 0x00ff00U);
        u32 white = a * 0x010101U;
        light = nj_mix(light, white, reflected * 3U >> 2);
        pose[i] = (a << 24) | nj_mix(p, light, rim);
    }
    /* When a lid is shut, use the space above it. */
    return first ? (w - first / w - last / w - 1) / 2 : 0;
}

/* Give printed labels, open cases and consoles with a hinged lid the
 * largest pose. Other objects fit in the smaller grid buffer. */
static int nj_home_side(const struct ni_slot *s) {
    return (s->kind == NS_K_CASE || s->kind == NS_K_CDBOX || (s->game && s->thing.mesh)) ? NI_LARGE : NI_CHOSEN;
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
    struct ni_slot *s = nj_focus = ni_for(item);
    int side = custom ? nj_home_side(s) : NI_CELL;
    int y = cy - side / 2 + (nj_sin(t / 2U) * 3 >> 14);
    if (age <= NJ_FRAME_MS) {
        /* The old pose leaves on the press. No model draw or read precedes
         * the highlight. Only one item is visible in any frame. */
        if (last_side && nj_at.direction) nj_foreground(cx, cy, ni_front, last_side, last_y, 128U);
        else if (s->fine && (s->thing.mesh || custom))
            nj_foreground(cx, cy, s->sprite, NI_CELL, cy - NI_CELL / 2, 256U);
        else nj_foreground(cx, cy, 0, 0, 0, 0U);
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
        nj_foreground(cx, cy, ni_front, side, last_y, 256U);
    } else {
        nj_foreground(cx, cy, 0, 0, 0, 0U);
        if (missing) nj_center(&nj_big, cx, cy, "?", NJ_YELLOW, 256U, 64);
    }
}

static int nj_has_pins(void) {
    for (u32 i = 0; i < menu_row_count; i++)
        if (menu_row[i] >= HOME_TILE_FIRST) return 1;
    return 0;
}

static void nj_home(u32 t, u64 now, int custom) {
    u32 count = menu_row_count;
    if (!count || selection >= count) return;
    u32 item = item_on_row(selection);
    int pinned = menu_row[selection] >= HOME_TILE_FIRST;
    int missing = pinned && nj_unresolved(item) && nj_files_ready && !tile_waits(selection);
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
    } else nj_foreground(cx, 231, 0, 0, 0, 0U);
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
            /* On a short, fixed Home only the color changes hands. */
            const struct nj_font *font = small && !custom ? &nj_big : &nj_mid;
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
}
