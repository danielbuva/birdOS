/* SPDX-License-Identifier: GPL-2.0-or-later */
/* On the other side of the pane. The grid has a pool of light in the
 * middle, independent of the color of the blocks floating above it. */

struct cube_ink { u32 front, dark, text; };
static struct cube_ink cube_ink(u32 root) {
    switch (root) {
    case MENU_NODE_MANAGE: return (struct cube_ink){0x90ee07, 0x469702, 0x00ef97};
    case MENU_NODE_RECENT: return (struct cube_ink){0xffbd00, 0x9a5200, 0xffef16};
    case MENU_NODE_PLAY:   return (struct cube_ink){0xd95fff, 0xae54ca, 0xee90ff};
    case MENU_NODE_QUIT:   return (struct cube_ink){0xff673d, 0x8a281b, 0xff9e52};
    default: {
        u32 c = cube_look_of(root).tone;
        return (struct cube_ink){c, cube_mix(0, c, 147U), cube_mix(c, 0xffffffU, 77U)};
    }
    }
}

static void cube_grid(u32 alpha, int bank) {
    if (!alpha) return;
    u32 level[CW];
    for (int x = 0; x < CW; x++) {
        int d = x - (bank ? 210 + 300*(bank - 1) : 360);
        if (bank) d = d*7/4;
        u32 light = (u32)(CW*CW/4 - d*d);
        level[x] = light > CW*CW/4 ? 0U : ((light >> 3) * (light >> 3)) >> 20;
    }
    for (int y = 0; y < 443; y++) {
        int d = y - 221;
        u32 vertical = (u32)(64000 - d*d);
        vertical = (vertical >> 6)*(vertical >> 6) >> 11;
        vertical = vertical * (alpha*227U >> 8);
        u32 *p = cube_back + y*CW;
        if (y % 17 < 2) {
            for (int x = 0; x < CW; x++) p[x] = (level[x]*vertical >> 19) * 0x010101U;
        } else {
            for (int x = 3; x < CW-1; x += 17)
                p[x] = p[x+1] = (level[x]*vertical >> 19) * 0x010101U;
        }
    }
}

/* A block is a lit front, a dark side and a bottom lip. The face stays
 * square in a row even when the whole word tips toward the viewer. */
static void cube_chip(int x, int y, int side, u32 color, int right) {
    if (x < 1 || x+side >= CW || y < 0 || y+side >= CH) return;
    u32 wall = cube_mix(0, color, 98U);
    u32 rim = cube_mix(color, 0xfefff0U, 39U);
    u32 edge = cube_mix(0, color, 195U);
    u32 bevel = cube_mix(color, 0xfcffcfU, 16U);
    int n = side - 1;
    int lip = side >= 7 ? 2 : 1;
    u32 *to = cube_back + y*CW + x;
    if (!right) to++;
    if (side >= 8 && y) cube_fill(x-1, y-1, side+2, 1, color, 39U);
    for (int j = 0; j < n; j++, to += CW) {
        u32 front = j == 0 && n >= 5 ? rim : j == 1 && n >= 6 ? bevel : color;
        for (int i = 0; i < n; i++) to[i] = front;
        if (n >= 5 && j > 0) to[right ? 0 : n-1] = edge;
        if (j) {
            to[right ? n : -1] = lip > 1 ? wall : edge;
            if (lip == 2) to[right ? n+1 : -2] = cube_mix(to[right ? n+1 : -2], wall, 107U);
        }
    }
    int first = right ? 1 : -1;
    for (int i = first; i < n+first; i++) to[i] = wall;
}

static void cube_middle(const struct cube_font *font, int x, int y, int room, const char *words,
                        u32 color, u32 alpha) {
    if (!words || !*words) return;
    int w = cube_width(font, words);
    if (w > room) w = room;
    cube_text(font, x-w/2, y, words, color, alpha, room);
}

static void cube_caption(int x, int y, int room, const char *label, u32 color, u32 alpha) {
    char words[128];
    const char *text = cube_title(label, words, sizeof(words));
    cube_middle(cube_width(&cube_big, text) <= room ? &cube_big : &cube_small,
                x, y, room, text, color, alpha);
}

/* When even the smallest blocks do not fit, the selected name travels by
 * after a pause. Never split the two cells of a wide character. */
static const char *cube_window(const char *name, int lit, u32 room, u32 age, char *window) {
    u32 count = (u32)string_length(name);
    if (count <= room) return name;
    u32 first = 0;
    if (lit && CUBE_SWAY_MS != 0U) {
        u32 steps = count - room;
        u32 t = age/175U % (steps + 13U);
        if (t > 6U) first = t-6U > steps ? steps : t-6U;
        cube_runs = 1;
    } else if (room > 3U) room -= 3U;
    if (first && menu_glyphs && (u8)name[first-1] > menu_glyphs[0] && (u8)name[first-1] < 32U)
        first--;
    if (menu_glyphs && (u8)name[first+room-1] > menu_glyphs[0] && (u8)name[first+room-1] < 32U)
        room--;
    for (u32 j = 0; j < room; j++) window[j] = name[first+j];
    if (!lit || !CUBE_SWAY_MS) for (int i = 0; i < 3; i++) window[room++] = '.';
    window[room] = 0;
    return window;
}

/* The returning blocks meet the letter they belong to. In the normal
 * build its outline is already readable while they are still in flight. */
struct cube_flight {
    float x[136], y[136];
    u32 count;
    int center, half, row_step, above, below;
    float enter;
};

/* Use the same clock for a speck in flight and the chip it becomes. */
static float cube_arrival(const struct cube_flight *to, u32 i) {
    return (to->enter - .35f - .319f*(float)i/to->count)*3.09f;
}

static void cube_orbit(const struct cube_flight *to, u32 color) {
    float f = to->enter;
    if (!to->count || f <= .075f || f >= .996f) return;
    float grow = cube_sat((f-.075f)*2.60f);
    grow *= grow*(3.0f - 2.0f*grow);
    for (u32 i = 0; i < to->count; i++) {
        float p = (float)i/to->count;
        float arrive = cube_sat(cube_arrival(to, i));
        if (arrive >= 1.0f) continue;
        float a = p*14.04f + f*6.2f;
        float z = cube_cos(a*1.5f - f*6.0f);
        float r = grow*(1.0f + z*.24f);
        float x = CUBE_X + 302.0f*cube_sin(a)*r;
        float y = CUBE_Y + 152.0f*cube_sin(a*1.5f + f*3.1f)*r;
        float blend = arrive*arrive*(3-2*arrive);
        float gather = cube_sat((arrive-.68f)*3.125f);
        /* The last short stretch is nearly vertical. Keep the arc out
         * of the preceding letters while the pieces lock into place. */
        x += (to->x[i] - x)*cube_sat(blend*1.29f);
        y += (to->y[i] - y)*blend - 14.0f*gather*(1.0f-gather)*4.0f;
        float half = (4.8f+z*2.5f)*(1.0f-blend) + 3.8f*blend;
        /* The trail passes behind the already readable blocks. Keep a
         * clear space around their silhouettes as the two lines meet. */
        float clear = 1.0f;
        for (int j = -to->above; j <= to->below; j++) {
            float center = (float)(to->center + j*to->row_step);
            float distance = cube_abs(y-center) - (j ? 27.0f : 36.0f);
            float side = cube_abs(x-CUBE_X) - (j ? 284.0f : (float)to->half);
            float gap = cube_sat((side > distance ? side : distance)*.075f);
            if (gap < clear) clear = gap;
        }
        if (x > 575.0f && y < 55.0f) clear *= cube_sat((y-38.0f)*.066f);
        float exposure = (.052f + .948f*clear)*(1.0f-.28f*blend);
        float landed = gather*cube_sat(1.25f - cube_abs(y-to->y[i])*.047f);
        if (landed > exposure) exposure = landed;
        u32 alpha = (u32)((190.0f+z*55.0f)*cube_sat((f-.075f)*14.0f)*exposure);
        cube_bead((struct cube_xy){x,y}, half, color, alpha);
    }
}

/* One projection for the whole line. Gradually change the block pitch along
 * it to give the far end a smaller face. */
static void cube_letters(const char *name, int cx, int cy, int room, int size, int lit,
                         u32 tone, u32 alpha, u32 age, struct cube_flight *flight) {
    if (!name || !*name) return;
    char window[48];
    int count = (int)string_length(name);
    while (size > 3 && (count*6-1)*size > room) size--;
    u32 fits = (u32)(room/size+1)/6U;
    if (fits > 42U) fits = 42U;
    name = cube_window(name, lit, fits, age, window);
    count = (int)string_length(name);
    int width = (count*6-1)*size;
    int marked = look_marked(name);
    if (cube_coded(name)) {
        if (!flight || flight->count) draw_text(cx - width/2, cy-7*size/2, name, size, cube_mix(0, tone, alpha));
        return;
    }
    int trace = flight && !flight->count;
    u32 chip = 0;
    float s = age*.001f;
    float rock = lit ? cube_sin(s*2.26f+.68f) : 0.0f;
    float slope = lit ? cube_sin(s*2.11f+.53f)*.034f : .0f;
    float yaw = rock*.135f, center = (float)cx - width*.5f;
    int right = rock > 0;
    for (int at = 0; at < count; at++) {
        char c = name[at];
        if (!marked && c >= 'a' && c <= 'z') c = (char)(c-32);
        const struct glyph *g = find_glyph(c);
        int accent = (u32)(u8)c - 'a' < sizeof(font_mark);
        float near = (float)at/count - .5f;
        u32 light = (u32)(239 + (int)(near*rock*31.0f));
        u32 face = cube_mix(0, tone, (alpha*light) >> 8);
        for (int row = -accent; row < 7; row++) {
            u32 bits = row < 0 ? font_mark[c-'a'] : g->row[row];
            if (!bits) continue;
            float y = (row-3.5f)*size;
            for (int i = 0; i < 5; i++) {
                if (!(bits & (16U >> i))) continue;
                float x = center + (at*6+i)*size;
                float dx = x - cx;
                float px = x - y*yaw + dx*(near*yaw*.55f);
                float py = cy + y*(1.0f + near*yaw) - dx*slope;
                if (trace) {
                    if (flight->count < sizeof(flight->x)/sizeof(flight->x[0])) {
                        u32 n = flight->count++;
                        flight->x[n] = px+size*.5f;
                        flight->y[n] = py+size*.5f;
                    }
                } else {
                    u32 ink = face;
                    if (flight && chip < flight->count) {
                        float t = cube_arrival(flight, chip++);
                        float glow = cube_sat(1.0f-cube_abs(t-1.0f)*4.75f);
                        float set = cube_sat((t-.86f)*7.14f);
                        u32 base = cube_mix(face, 0xb3c8fbU, alpha*181U >> 8);
                        ink = cube_mix(base, face, (u32)(256.0f*set));
                        ink = cube_mix(ink, 0xfaffffU, (u32)(alpha*.81f*glow));
                    }
                    cube_chip((int)(px+.5f), (int)(py+.5f), size, ink, right);
                }
            }
        }
    }
}
