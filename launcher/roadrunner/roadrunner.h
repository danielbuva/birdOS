/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Roadrunner: the menu at the side of a road into a setting sun
 * (apps/roadrunner/README.md). The rows stand on the left. Each press rolls the
 * neon grid, the road's dashes and the cacti one stretch forward or back, while
 * the bird runs; then all is still. The sun stands lower the deeper you are. A
 * game's picture stands on a billboard; a row without one puts its sign in the
 * sun.
 *
 * Sky, sun, hills and the lines that run away from you are drawn once and kept.
 * A frame lays the moving lines and the rows over a copy, and only screen lines
 * that differ from the last frame are written. Nothing wakes at rest. Built only
 * as a look; part of bird-launcher.c. All drawing is our own; the letters and
 * icons are xmbird's generated tables, and the helpers are fantail's (draw.h). */

#define INK_PAPER 0x190a30U
#define INK_TEXT 0xfdf4ffU
#define INK_SOFT 0xb8a3d6U
#define INK_BACK 0x0d0520U
#include "../fantail/draw.h"

#define RR_HORIZON 262
#define RR_VX 530               /* where the road ends, under the sun */
#define RR_DEPTH 150.0f         /* lines under the horizon for a thing one stretch away */
#define RR_SUN_R 98
#define RR_SUN_Y 196            /* its middle on Home */
#define RR_SINK 20              /* lower for each step in */
#define RR_ROW0 74
#define RR_STEP 38
#define RR_ROWS 9
#define RR_LIST 404             /* the rows end here */
#define RR_BOARD_X 588
#define RR_BOARD_Y 148
#define RR_PINK 0xff2f9aU
#define RR_CYAN 0x35e8ffU
#define RR_GOLD 0xffd84aU
#ifndef RR_MS
#define RR_MS 360U              /* 0: every press cuts */
#endif
#define RR_FRAME_MS 16U

static u32 rr_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static u32 rr_still[INK_SW * INK_FOOT] __attribute__((aligned(16)));
static u32 rr_sheet[INK_W * 384];
static u32 rr_art[288 * 272];
static u32 rr_pictured;

static struct {
    int shown, flip;
    u32 view, page, place, chosen, still_key;
    int road, road_from, road_to;   /* stretches rolled, in 1/256 */
    u64 started, next, foot;
} rr_at = {.still_key = ~0U};

/* The ordinary glyphs are drawn at their native mask size. The generic
 * sampler's bilinear coordinates reduce to the exact source pixel. */
static int rr_text(const struct ink_font *font, int x, int y, const char *text, u32 tone, int limit) {
    if (limit <= 0) return x;
    if (ink_coded(text)) return ink_text(font, x, y, text, tone, limit);
    int top = y - font->ascent * 55 / 100 - 2;
    int end = x + limit, pen = x, cut = ink_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct xmb_glyph *g = ink_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        int left = pen + g->left, y0 = top + g->top;
        int from = left < 0 ? -left : 0;
        int to = left + g->width > ink_w ? ink_w - left : g->width;
        int first = y0 < ink_top ? ink_top - y0 : 0;
        int last = y0 + g->height > ink_end ? ink_end - y0 : g->height;
        for (int row = first; row < last; row++) {
            u32 *out = ink_to + (y0 + row) * ink_w;
            const u8 *in = font->bits + g->at + row * g->width;
            for (int col = from; col < to; col++)
                if (in[col]) out[left+col] = ink_mix(out[left+col], tone, in[col]);
        }
        pen += g->advance;
    }
    if (cut) pen = rr_text(font, pen, y, "...", tone, limit);
    return pen;
}

/* ---- what never moves ---- */

/* A line of a length of `n` pixels from x, its ends mixed. */
static void rr_span(u32 *out, float from, float till, u32 tone) {
    int a = (int)from, b = (int)till;
    if (from >= (float)INK_SW || till <= 0.0f || till <= from) return;
    if (from < 0.0f) from = 0.0f, a = 0;
    if (till > (float)INK_SW) till = (float)INK_SW, b = INK_SW;
    if (a == b) {
        if (a < INK_SW) out[a] = ink_mix(out[a], tone, (u32)((till - from) * 256.0f));
        return;
    }
    out[a] = ink_mix(out[a], tone, (u32)(((float)(a + 1) - from) * 256.0f));
    for (int x = a + 1; x < b; x++) out[x] = tone;
    if (b < INK_SW) out[b] = ink_mix(out[b], tone, (u32)((till - (float)b) * 256.0f));
}

/* A line from where the road ends to x on the bottom line, thicker nearby. */
static void rr_ray(float bottom_x, float wide, u32 tone, u32 share) {
    for (int y = RR_HORIZON + 1; y < INK_FOOT; y++) {
        float t = (float)(y - RR_HORIZON) / (float)(INK_FOOT - RR_HORIZON);
        float x = (float)RR_VX + (bottom_x - (float)RR_VX) * t;
        float half = 0.5f + wide * t;
        /* Flat rays cover more of each line. */
        float run = (bottom_x - (float)RR_VX) / (float)(INK_FOOT - RR_HORIZON);
        if (run < 0.0f) run = -run;
        if (half < run * 0.6f) half = run * 0.6f;
        u32 mixed = share * (u32)(y - RR_HORIZON + 24) / (u32)(INK_FOOT - RR_HORIZON + 24);
        u32 *out = ink_to + y * INK_SW;
        int a = (int)(x - half), b = (int)(x + half) + 1;
        if (a < 0) a = 0;
        if (b > INK_SW) b = INK_SW;
        for (int i = a; i < b; i++) out[i] = ink_mix(out[i], tone, mixed);
    }
}

static void rr_draw_still(u32 level) {
    int sun_y = RR_SUN_Y + (int)(level > 3U ? 3U : level) * RR_SINK;
    u32 dim = level > 3U ? 3U : level;
    ink_into(rr_still, INK_SW, INK_FOOT);
    int outer = 0, inner = 0, halo = RR_SUN_R + 80;
    for (int y = 0; y < RR_HORIZON; y++) {
        u32 t = (u32)y * 256U / RR_HORIZON;
        u32 sky = t < 150U ? ink_mix(0x0a0524U, 0x341060U, t * 256U / 150U)
                           : ink_mix(0x341060U, 0xb8306eU, (t - 150U) * 256U / 106U);
        sky = ink_mix(sky, 0x07041aU, dim * 30U);
        u32 *out = rr_still + y * INK_SW;
        int dy = y - sun_y, yy = dy * dy;
        int left = 0, right = 0, a = 0, b = 0;
        /* The integer pixel centers give exact circle spans. Outside
         * the glow the color is sky; inside the sun its glow is flat. */
        if (yy < halo * halo) {
            while (outer * outer + yy >= halo * halo) outer--;
            while ((outer + 1) * (outer + 1) + yy < halo * halo) outer++;
            left = RR_VX - outer; right = RR_VX + outer + 1;
            if (left < 0) left = 0;
            if (right > INK_SW) right = INK_SW;
            a = b = left;
            if (yy <= RR_SUN_R * RR_SUN_R) {
                while (inner * inner + yy > RR_SUN_R * RR_SUN_R) inner--;
                while ((inner + 1) * (inner + 1) + yy <= RR_SUN_R * RR_SUN_R) inner++;
                a = RR_VX - inner; b = RR_VX + inner + 1;
                if (a < left) a = left;
                if (b > right) b = right;
            }
        }
        for (int x = 0; x < left; x++) out[x] = sky;
        for (int x = right; x < INK_SW; x++) out[x] = sky;
        u32 core = ink_mix(sky, 0xff6a3dU, (u32)(80.0f * 80.0f / 62.0f));
        for (int x = a; x < b; x++) out[x] = core;
        for (int side = 0; side < 2; side++) {
            int from = side ? b : left, till = side ? right : a;
            for (int x = from; x < till; x++) {
                int dx = x - RR_VX;
                float far = ink_sqrt((float)(dx * dx + yy)) - (float)RR_SUN_R;
                u32 glow = (u32)((80.0f - far) * (80.0f - far) / 62.0f);
                out[x] = ink_mix(sky, 0xff6a3dU, glow);
            }
        }
    }
    /* Stars, always the same ones. */
    for (u32 i = 0U, seed = 7U; i < 70U; i++) {
        seed = seed * 1103515245U + 12345U;
        int x = (int)((seed >> 8) % INK_SW), y = 6 + (int)((seed >> 19) % 150U);
        u32 *at = rr_still + y * INK_SW + x;
        *at = ink_mix(*at, 0xffffffU, 80U + (seed & 127U));
    }
    /* The sun, cut by slits that widen toward the ground. */
    for (int y = sun_y - RR_SUN_R; y < RR_HORIZON && y < sun_y + RR_SUN_R; y++) {
        int dy = y - sun_y;
        float half = ink_sqrt((float)(RR_SUN_R * RR_SUN_R) - ((float)dy + 0.5f) * ((float)dy + 0.5f));
        u32 t = (u32)(dy + RR_SUN_R) * 256U / (2U * RR_SUN_R);
        if (dy > -20 && (dy + 20) % 14 < 2 + (dy + 20) / 16) continue;
        rr_span(rr_still + y * INK_SW, (float)RR_VX - half, (float)RR_VX + half,
                ink_mix(0xfff06aU, RR_PINK, t));
    }
    /* Hills on both sides, with a lit ridge. */
    {
        static const short ridge[][2] = {{0, 226}, {52, 240}, {104, 214}, {170, 250}, {236, 232}, {300, 256},
                                         {356, 262}, {420, 262}, {640, 262}, {676, 238}, {720, 222}};
        for (u32 i = 0U; i + 1U < sizeof(ridge) / sizeof(ridge[0]); i++) {
            int x0 = ridge[i][0], x1 = ridge[i + 1U][0], y0 = ridge[i][1], y1 = ridge[i + 1U][1];
            if (y0 >= RR_HORIZON && y1 >= RR_HORIZON) continue;
            for (int x = x0; x < x1 && x < INK_SW; x++) {
                int top = y0 + (y1 - y0) * (x - x0) / (x1 - x0);
                ink_fill(x, top, x + 1, RR_HORIZON, 0x1c0a3cU, 256U);
                ink_fill(x, top, x + 1, top + 2, 0xc04aa8U, 190U);
            }
        }
    }
    for (int y = RR_HORIZON; y < INK_FOOT; y++) {
        u32 t = (u32)(y - RR_HORIZON) * 256U / (INK_FOOT - RR_HORIZON);
        ink_fill(0, y, INK_SW, y + 1, ink_mix(0x2a0c4eU, 0x0c041eU, t), 256U);
    }
    /* The road: darker, with bright edges, and the grid beside it. */
    for (int y = RR_HORIZON; y < INK_FOOT; y++) {
        float half = 176.0f * (float)(y - RR_HORIZON) / (float)(INK_FOOT - RR_HORIZON);
        rr_span(rr_still + y * INK_SW, (float)RR_VX - half, (float)RR_VX + half, 0x0a0318U);
    }
    for (int k = 1; k <= 8; k++) {
        rr_ray((float)(RR_VX + 176 + k * 128), 0.4f, RR_CYAN, 170U);
        rr_ray((float)(RR_VX - 176 - k * 128), 0.4f, RR_CYAN, 170U);
    }
    rr_ray((float)(RR_VX - 176), 2.2f, RR_PINK, 256U);
    rr_ray((float)(RR_VX + 176), 2.2f, RR_PINK, 256U);
    ink_fill(0, RR_HORIZON, INK_SW, RR_HORIZON + 2, 0xff8ad0U, 220U);
}

/* ---- what rolls ---- */

/* A cactus, its foot at x,y, `s` its size. */
static void rr_cactus(float x, float y, float s, u32 tone) {
    float r = 5.0f * s;
    if (r < 0.7f) r = 0.7f;
    ink_segment(x, y, x, y - 76.0f * s, r, tone);
    ink_segment(x, y - 30.0f * s, x - 18.0f * s, y - 30.0f * s, r * 0.7f, tone);
    ink_segment(x - 18.0f * s, y - 30.0f * s, x - 18.0f * s, y - 56.0f * s, r * 0.7f, tone);
    ink_segment(x, y - 44.0f * s, x + 18.0f * s, y - 44.0f * s, r * 0.7f, tone);
    ink_segment(x + 18.0f * s, y - 44.0f * s, x + 18.0f * s, y - 66.0f * s, r * 0.7f, tone);
}

static void rr_road(void) {
    int cell = rr_at.road >> 8;                     /* rounds down, below nought too */
    float part = (float)(rr_at.road & 255) / 256.0f;
    ink_top = RR_HORIZON + 2;
    for (int i = 16; i >= 0; i--) {
        float far = (float)(i + 1) - part;          /* stretches from here */
        if (far < 0.05f) continue;
        float y = (float)RR_HORIZON + RR_DEPTH / far;
        if (y >= (float)(INK_FOOT - 1)) continue;
        int line = (int)y;
        u32 share = far > 8.0f ? (u32)((17.0f - far) * 28.0f) : 256U;
        u32 under = (u32)((y - (float)line) * 256.0f);
        float half = 176.0f * (y - (float)RR_HORIZON) / (float)(INK_FOOT - RR_HORIZON);
        /* A line across, beside the road, between two screen lines. */
        for (int k = 0; k < 2; k++) {
            u32 a = (k ? under : 256U - under) * share >> 8;
            ink_fill(0, line + k, RR_VX - (int)half - 2, line + k + 1, RR_CYAN, a * 3U / 4U);
            ink_fill(RR_VX + (int)half + 3, line + k, INK_SW, line + k + 1, RR_CYAN, a * 3U / 4U);
        }
        /* A dash down the middle, half a stretch long. */
        {
            float near = far > 0.5f ? far - 0.45f : 0.5f;
            float y1 = (float)RR_HORIZON + RR_DEPTH / near;
            for (int row = line; row < (int)y1 && row < INK_FOOT; row++) {
                float w = 6.0f * (float)(row - RR_HORIZON) / (float)(INK_FOOT - RR_HORIZON);
                rr_span(ink_to + row * INK_SW, (float)RR_VX - w, (float)RR_VX + w,
                        ink_mix(0x2a0c4eU, RR_GOLD, share));
            }
        }
    }
    ink_top = 0;
    for (int i = 11; i >= 0; i--) {
        int n = cell + 1 + i;
        float far = (float)(i + 1) - part;
        if (((n % 3) + 3) % 3 || far < 0.55f) continue;
        int right = ((n / 3) & 1) != 0;
        float s = 1.0f / far;
        float x = (float)RR_VX + (right ? 236.0f : -236.0f) * s, y = (float)RR_HORIZON + RR_DEPTH * s;
        u32 tone = ink_mix(0x7a2f8fU, right ? RR_CYAN : 0x6affb0U, far > 5.0f ? 80U : 256U);
        rr_cactus(x, y, s * 1.25f, tone);
    }
}

/* The bird, its feet near x,y. `gait` 0 stands; 1 and 2 are its strides. */
static void rr_bird(float x, float y, int gait) {
    static const float legs[3][4] = {{-4.0f, -2.0f, 7.0f, 9.0f},
                                     {-18.0f, -8.0f, 19.0f, -4.0f},
                                     {9.0f, -10.0f, -8.0f, -12.0f}};
    float up = gait ? -3.0f : 0.0f;
    for (int pass = 0; pass < 2; pass++) {
        float e = pass ? 0.0f : 2.2f;
        u32 tone = pass ? 0x160830U : RR_CYAN;
        const float *l = legs[gait];
        for (int k = 0; k < 2; k++) {
            float fx = x + l[k * 2], fy = y + (gait ? l[k * 2 + 1] * 0.4f : 0.0f);
            ink_segment(x - 3.0f + (float)k * 8.0f, y - 24.0f + up, fx, fy, 1.6f + e, pass ? RR_GOLD : 0x160830U);
            ink_segment(fx, fy, fx + 9.0f, fy, 1.4f + e, pass ? RR_GOLD : 0x160830U);
        }
        ink_segment(x - 14.0f, y - 34.0f + up, x - 52.0f, y - 60.0f + up, 3.5f + e, tone); /* tail */
        ink_segment(x - 12.0f, y - 31.0f + up, x + 10.0f, y - 34.0f + up, 11.0f + e, tone); /* body */
        ink_segment(x + 12.0f, y - 38.0f + up, x + 22.0f, y - 52.0f + up, 5.0f + e, tone); /* neck */
        ink_disc(x + 24.0f, y - 55.0f + up, 7.5f + e, tone);
        ink_segment(x + 30.0f, y - 55.0f + up, x + 46.0f, y - 51.0f + up, 1.8f + e, tone); /* beak */
        ink_segment(x + 22.0f, y - 60.0f + up, x + 12.0f, y - 70.0f + up, 1.8f + e, tone); /* crest */
        ink_segment(x + 24.0f, y - 61.0f + up, x + 20.0f, y - 73.0f + up, 1.6f + e, tone);
    }
    ink_disc(x + 26.0f, y - 56.0f + up, 2.0f, 0xffffffU);
}

/* ---- what stands in front ---- */

static u32 rr_first_row(u32 count) {
    u32 first = selection > RR_ROWS / 2 ? selection - RR_ROWS / 2 : 0U;
    if (count <= RR_ROWS) return 0U;
    return first + RR_ROWS > count ? count - RR_ROWS : first;
}

static int rr_leads(u32 item) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        u32 kind = menu_node[item & ITEM_INDEX].kind;
        return kind == MENU_KIND_PAGE || kind == MENU_KIND_LIST;
    }
    return item >= ITEM_SYSTEM;
}

static void rr_panel(int x0, int y0, int x1, int y1) {
    ink_fill(x0, y0, x1, y1, INK_BACK, 196U);
    ink_fill(x0, y0, x1, y0 + 1, RR_PINK, 170U);
    ink_fill(x0, y1 - 1, x1, y1, RR_CYAN, 170U);
}

static void rr_rows(int home) {
    u32 count = current_count(), first = rr_first_row(count);
    u32 shown = count - first > RR_ROWS ? RR_ROWS : count - first;
    if (shown) rr_panel(10, RR_ROW0 - 24, RR_LIST, RR_ROW0 + (int)shown * RR_STEP - 14);
    for (u32 row = first; row < first + shown; row++) {
        char small[96], words[64];
        u32 item = item_on_row(row);
        const char *name = item_name(item), *value;
        int y = RR_ROW0 + (int)(row - first) * RR_STEP, lit = row == selection;
        int muted = view == VIEW_MENU && row_is_muted(row);
        int star, x = 26, right = RR_LIST - 12;
        u32 ink = lit ? 0xffffffU : muted ? 0x76679aU : INK_TEXT;
        if (!name) continue;
        if (lit) {
            look_chosen(y - 18, y + 18);
            ink_box(14, y - 18, RR_LIST - 4, y + 18, 8, RR_PINK);
            ink_box(16, y - 16, RR_LIST - 6, y + 16, 6, 0xb3126eU);
        }
        value = ink_row_value(item, &name);
        star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, small, sizeof(small));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, small, sizeof(small));
        else name = ink_system(name, small, sizeof(small));
        if (home || item >= ITEM_NODE) {
            ink_icon(x + 10, y, ink_item_icon(item), 24, lit ? 0xffffffU : RR_CYAN);
            x += 34;
        }
        if (value) {
            const char *said = ink_title(value, words, sizeof(words));
            int width = ink_width(&ink_mid, said);
            int chevrons = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
            if (width > 140) width = 140;
            if (chevrons) {
                (void)rr_text(&ink_mid, right - 10, y, ">", ink, 16);
                (void)rr_text(&ink_mid, right - 30 - width, y, "<", ink, 16);
                right -= 14;
            }
            (void)rr_text(&ink_mid, right - width, y, said, lit ? 0xffffffU : RR_GOLD, width + 4);
            right -= width + (chevrons ? 28 : 14);
        } else if (!home && rr_leads(item)) {
            (void)rr_text(&ink_mid, right - 10, y, ">", ink, 16);
            right -= 22;
        }
        {
            int end = rr_text(&ink_mid, x, y, name, ink, right - x - (star ? 26 : 0));
            if (star) ink_icon(end + 16, y, XI_STAR, 16, RR_GOLD);
        }
    }
    if (count > RR_ROWS) {
        int high = RR_ROWS * RR_STEP - 16, size = high * RR_ROWS / (int)count, at;
        if (size < 14) size = 14;
        at = (int)((u64)first * (u64)(high - size) / (count - RR_ROWS));
        ink_fill(4, RR_ROW0 - 16, 7, RR_ROW0 - 16 + high, INK_TEXT, 50U);
        ink_fill(4, RR_ROW0 - 16 + at, 7, RR_ROW0 - 16 + at + size, RR_CYAN, 256U);
    }
}

static int rr_has_picture(u32 item) {
    if (ink_picture_shown() && picture_width <= 288U && picture_height <= 272U) return 1;
    /* Not read yet, in a list that has shown one: hold the billboard. */
    return item < ITEM_MEDIA && view_takes_pictures() && picture_item != item &&
           rr_pictured == (view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U));
}

static void rr_details(int y) {
    struct look_lines details;
    if (!ink_details(&details)) return;
    ink_box(RR_BOARD_X - 124, y, RR_BOARD_X + 124, y + 50, 8, INK_BACK);
    ink_details_centred(&details, &ink_small, RR_BOARD_X, y + 14, 232, RR_GOLD, 0xaef6ffU);
}

static void rr_billboard(void) {
    int w = 190, h = 190, x, y, shown = ink_picture_shown() && picture_width <= 288U &&
                                        picture_height <= 272U;
    if (shown) {
        w = (int)picture_width, h = (int)picture_height;
        if (w > 220) h = h * 220 / w, w = 220;
        if (h > 210) w = w * 210 / h, h = 210;
    }
    x = RR_BOARD_X - w / 2, y = RR_BOARD_Y - h / 2;
    ink_fill(x + w / 5, y + h, x + w / 5 + 6, RR_HORIZON + 14, 0x0a0318U, 256U);
    ink_fill(x + w * 4 / 5 - 6, y + h, x + w * 4 / 5, RR_HORIZON + 14, 0x0a0318U, 256U);
    ink_box(x - 9, y - 9, x + w + 9, y + h + 9, 10, RR_CYAN);
    ink_box(x - 6, y - 6, x + w + 6, y + h + 6, 8, INK_BACK);
    /* A second board under it, on the same posts. */
    rr_details(y + h + 16);
    if (!shown) return;
    art_draw(rr_art, picture_width, picture_blocks, picture_width, picture_height);
    {
        /* Shrunk by taking the nearest four and halving twice. */
        u32 sx = (picture_width << 16) / (u32)w, sy = (picture_height << 16) / (u32)h;
        for (int row = 0; row < h; row++) {
            u32 up = (u32)row * sy >> 16;
            u32 down = up + (w < (int)picture_width && up + 1U < picture_height);
            for (int column = 0; column < w; column++) {
                u32 u = (u32)column * sx >> 16;
                u32 next = u + (w < (int)picture_width && u + 1U < picture_width);
                ink_to[(y + row) * ink_w + x + column] =
                    ink_mix(ink_mix(rr_art[up * picture_width + u], rr_art[up * picture_width + next], 128U),
                            ink_mix(rr_art[down * picture_width + u], rr_art[down * picture_width + next], 128U),
                            128U);
            }
        }
    }
    rr_pictured = view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U);
}

/* The chosen row's sign in the sun, and a few words on the horizon under it. */
static void rr_sign(u32 item, u32 level) {
    char words[96], small[48];
    const char *said = 0;
    u32 behind = 0U, muted = 0U;
    const struct menu_node *node = 0;
    int y = RR_SUN_Y - 36 + (int)(level > 3U ? 3U : level) * RR_SINK;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
    if (node && node->kind == MENU_KIND_PAGE) {
        u8 rows[MENU_ROWS_MAX];
        behind = menu_page_rows(item & ITEM_INDEX, rows, &muted);
    } else if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
               list_known(node->target)) {
        behind = list_count(node->target);
    }
    ink_icon(RR_VX, y, ink_item_icon(item), 72, 0x3a0a4aU);
    if (behind) {
        u32 n = append_number(small, 0U, behind);
        small[n] = 0;
        said = small;
    } else if (item < ITEM_MEDIA) {
        said = ink_system(catalog_system_name(catalog_entry_system(item)), words, sizeof(words));
    }
    if (said) {
        int width = ink_width(&ink_mid, said);
        if (width > 200) width = 200;
        ink_box(RR_VX - width / 2 - 12, RR_HORIZON - 16, RR_VX + width / 2 + 12, RR_HORIZON + 14, 8,
                INK_BACK);
        (void)rr_text(&ink_mid, RR_VX - width / 2, RR_HORIZON - 1, said, RR_GOLD, width + 4);
    }
}

/* A neon title: pink behind, cyan in front. */
static void rr_title(int x, const char *text) {
    (void)rr_text(&ink_big, x + 2, 28, text, RR_PINK, 300);
    (void)rr_text(&ink_big, x, 26, text, 0xaef6ffU, 300);
}

static void rr_header(u32 root, u32 level) {
    char words[96];
    u32 count = current_count(), length;
    (void)ink_status(INK_SW - 16, 24, INK_TEXT);
    if (!level) {
#ifdef BIRD_GOODBYE
        rr_title(18, LOOK_SAYS("Home"));
#else
        rr_title(18, ink_title(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24));
#endif
        return;
    }
    rr_title(18, ink_place(root, words, sizeof(words)));
    if (count > RR_ROWS) {
        length = append_number(words, 0U, selection + 1U);
        words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
        length = append_number(words, length, count);
        words[length] = 0;
        (void)rr_text(&ink_small, RR_LIST - 8 - ink_width(&ink_small, words), 28, words, INK_SOFT, 120);
    }
}

/* The screen above the hints, into the buffer the screen does not hold.
 * gait: the bird's stride, 0 at rest. */
static void rr_compose(u32 gait) {
    u32 *to = rr_back[!rr_at.flip];
    u32 root, level, item, count = current_count();
    int sheet = view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH;
    int picture;
    ink_where(&root, &level);
    if (rr_at.still_key != level) rr_at.still_key = level, rr_draw_still(level);
    for (u32 i = 0U; i < INK_SW * INK_FOOT; i++) to[i] = rr_still[i];
    ink_into(to, INK_SW, INK_FOOT);
    item = count ? item_on_row(selection) : ITEM_NONE;
    rr_road();
    rr_bird(662.0f, 420.0f, (int)gait);
    if (sheet) {
        ink_sheet(rr_sheet, 384, RR_PINK);
        ink_into(to, INK_SW, INK_FOOT);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(52 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = rr_sheet[y * INK_W + x];
        ink_fill((INK_SW - INK_W) / 2, 48, (INK_SW + INK_W) / 2, 52, RR_PINK, 256U);
        (void)ink_status(INK_SW - 16, 24, INK_TEXT);
        return;
    }
    picture = item != ITEM_NONE && item_name(item) && rr_has_picture(item);
    if (picture) rr_billboard();
    else if (item != ITEM_NONE && item_name(item)) rr_sign(item, level), rr_details(RR_HORIZON + 24);
    rr_header(root, level);
    rr_rows(!level);
    if (!count && view != VIEW_MENU) {
        char words[48];
        (void)rr_text(&ink_mid, 30, RR_ROW0, ink_note(menu_word[WORD_LOADING], words, sizeof(words)),
                       INK_SOFT, 300);
    }
    {
        const char *note = selected_note();
        if (note) {
            char words[96];
            const char *shown = ink_note(note, words, sizeof(words));
            int width = ink_width(&ink_small, shown);
            if (width > 360) width = 360;
            ink_box(INK_SW - width - 30, INK_FOOT - 34, INK_SW - 8, INK_FOOT - 6, 9, INK_BACK);
            (void)rr_text(&ink_small, INK_SW - width - 19, INK_FOOT - 20, shown, INK_TEXT, 360);
        }
    }
}

/* ---- moving ---- */

/* Compare exact scanline damage in eight-pixel groups. */
static int rr_same_line(const u32 *a, const u32 *b) {
    const xrgb_quad *left = (const xrgb_quad *)a, *right = (const xrgb_quad *)b;
    for (int i = 0; i < INK_SW / 4; i += 2)
        if ((left[i] ^ right[i]) | (left[i+1] ^ right[i+1])) return 0;
    return 1;
}

static void rr_present(const u32 *to, const u32 *was, int shown) {
    for (int y = 0; y < INK_FOOT;) {
        if (shown && rr_same_line(to + y * INK_SW, was + y * INK_SW)) {
            y++;
            continue;
        }
        int from = y++;
        while (y < INK_FOOT &&
               (!shown || !rr_same_line(to + y * INK_SW, was + y * INK_SW))) y++;
        const xrgb_quad *in = (const xrgb_quad *)(to + from * INK_SW);
        volatile xrgb_quad *out = (volatile xrgb_quad *)(fb + (u64)from * RG34XX_FB_STRIDE);
        for (int i = 0; i < INK_SW * (y - from) / 4; i += 2) {
            out[i] = in[i]; out[i+1] = in[i+1];
        }
        BIRD_PROFILE_RECTANGLE(0, from, INK_SW, y - from);
    }
    framebuffer_barrier();
}

static void rr_frame_at(u64 now) {
    int shown = rr_at.shown;
    u32 gait = 0U;
    if (rr_at.started && now < rr_at.started + RR_MS) {
        u32 t = (u32)(now - rr_at.started);
        rr_at.road = ink_ease(rr_at.road_from, rr_at.road_to, t, RR_MS);
        gait = 1U + (t / 70U & 1U);
    } else {
        rr_at.started = 0U;
        rr_at.road = rr_at.road_to;
    }
    rr_compose(gait);
    rr_present(rr_back[!rr_at.flip], rr_back[rr_at.flip], shown);
    rr_at.flip = !rr_at.flip;
}

static int look_frame(void) {
    u32 root, level, place, count;
    u64 now = boot_ms();
    int may, same, by = 0;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    count = current_count();
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    may = rr_at.shown && look_may_animate() && !saver && !menu_dim_level && RR_MS > 0U;
    same = rr_at.shown && view == rr_at.view && menu_page == rr_at.page && place == rr_at.place;
    if (same) by = (int)selection - (int)rr_at.chosen;
    if (!rr_at.shown) by = 0;
    else if (!same) by = view == VIEW_MENU && !menu_page ? -3 : 3;   /* further, or back */
    else if (by > 1) by = count > 2U && selection == count - 1U && !rr_at.chosen ? -1 : 2;
    else if (by < -1) by = count > 2U && !selection && rr_at.chosen == count - 1U ? 1 : -2;
    if (by) {
        rr_at.road_from = rr_at.road;
        rr_at.road_to += by * 256;
        /* One step already, so the first frame shows the press. */
        rr_at.started = may ? now - RR_FRAME_MS : 0U;
    }
    rr_at.view = view, rr_at.page = menu_page, rr_at.place = place, rr_at.chosen = selection;
    rr_frame_at(now);
    ink_show_foot(&rr_at.foot, rr_at.shown, level);
    rr_at.shown = 1;
    rr_at.next = now + RR_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the road, empty of rows. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    rr_at.still_key = 0U, rr_draw_still(0U);
    for (u32 i = 0U; i < INK_SW * INK_FOOT; i++) rr_back[1][i] = rr_still[i];
    ink_into(rr_back[1], INK_SW, INK_FOOT);
    rr_road();
#ifdef BIRD_GOODBYE
    rr_title(18, LOOK_SAYS("Home"));
#else
    rr_title(18, ink_title(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24));
#endif
    ink_show(rr_back[1], 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!rr_at.started || saver || menu_dim_level) return timeout_ms;
    wait = rr_at.next > now ? rr_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (!rr_at.started || saver || menu_dim_level || now < rr_at.next) return;
    rr_at.next = now + RR_FRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    rr_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A sign by the road: the sunset across its top, a neon tube round the chosen
 * row. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    char text[64];
    int h = 118 + v->count * 46, x0 = 140, x1 = 580, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_box(x0, top, x1, bottom, 16, RR_CYAN);
    ink_box(x0 + 3, top + 3, x1 - 3, bottom - 3, 14, INK_PAPER);
    for (int i = 0; i < 52; i += 2)
        ink_fill(x0 + 8, top + 8 + i, x1 - 8, top + 9 + i + (i < 34),
                 ink_mix(RR_GOLD, RR_PINK, (u32)i * 5U), 256U);
    rr_text(&ink_mid, x0 + 28, top + 34, v->title, INK_BACK, 280);
    if (v->battery[0])
        rr_text(&ink_small, x1 - 28 - ink_width(&ink_small, v->battery), top + 34, v->battery, INK_BACK, 80);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 92 + row * 46, lit = row == v->at;
        u32 tone = lit ? INK_TEXT : INK_SOFT;
        if (lit) {
            ink_box(x0 + 20, mid - 21, x1 - 20, mid + 21, 21, RR_PINK);
            ink_box(x0 + 24, mid - 17, x1 - 24, mid + 17, 17, INK_BACK);
        }
        rr_text(&ink_mid, x0 + 46, mid, ink_title(v->label[row], text, sizeof(text)), tone, 250);
        if (row == v->light) {
            int at = x1 - 62 - ink_width(&ink_small, v->value);
            rr_text(&ink_small, at, mid, v->value, tone, 80);
            rr_text(&ink_small, at - 16, mid, "<", RR_CYAN, 20);
            rr_text(&ink_small, x1 - 56, mid, ">", RR_CYAN, 20);
        }
    }
    int x = x0 + 28, y = bottom - 24;
    x = rr_text(&ink_small, x, y, "A  ", RR_GOLD, 40);
    x = rr_text(&ink_small, x, y, ink_note(v->open, text, sizeof(text)), INK_SOFT, 150) + 24;
    x = rr_text(&ink_small, x, y, "B  ", RR_GOLD, 40);
    rr_text(&ink_small, x, y, ink_note(v->back, text, sizeof(text)), INK_SOFT, 150);
    return (struct quick_rect){x0, top, x1, bottom};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_foot(INK_FOOT);
}
#endif
