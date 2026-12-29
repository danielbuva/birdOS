/* SPDX-License-Identifier: GPL-2.0-or-later */
/* nightjar: a theme for the menu (apps/nightjar/README.md), in the manner of
 * the system menu and browser of a console of 2000: lights that circle each
 * other in the dark, pages of glass rods, and a grid of small turning things
 * for games, saves and music. The models carry their own painted textures.
 * Game labels come from the pictures on the card.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and how the pad
 * moves through a grid. Part of bird-launcher.c, which includes it after
 * bird-menu-extras.h. Every frame is composed out of sight and copied. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h" /* time zones from the tz database */

#define NW 720
#define NH 480
#define NJ_FRAME_MS 16U
#ifndef NJ_ALIVE_FRAME_MS
#define NJ_ALIVE_FRAME_MS 33U
#endif
#ifndef NJ_ALIVE_MS
#define NJ_ALIVE_MS 60000U    /* things move this long after a press, then rest */
#endif
#ifndef NJ_OPENING_MS
#define NJ_OPENING_MS 1800U   /* the towers at the start; 0 leaves them out */
#endif
#define NJ_MOVE_MS 180U
#define FBIO_WAIT_VSYNC 0x40044620UL

#define NJ_CYAN 0x62ceffU
#define NJ_YELLOW 0xf3ed84U
#define NJ_WHITE 0xf4f6fbU
#define NJ_GREY 0xa2a8b6U

static u32 nj_back[NW * NH] __attribute__((aligned(4096)));
enum { NJ_NONE, NJ_GRID, NJ_DIAL, NJ_HOME };
static int nj_saved;                 /* what the shared picture contains */
static u32 nj_drawn_time;            /* top bar, also the hour mark */
static int nj_shown;                 /* a frame is on the screen */
static u64 nj_input_ms, nj_next_ms, nj_last_ms;
static u32 nj_clock_ms;              /* the animation's own clock, which rests with it */
static int nj_files_ready;           /* saw the application marker, even on a slow start */
static u64 nj_opening_at;            /* when the towers began; 0: not now */
static int nj_opening_due;           /* a start: they rise once things may move */
static struct {
    u32 view, place, selection, first;
    u64 changed, moved;              /* when the screen changed, or the choice */
    int seen, direction;
} nj_at;

static struct {
    char zone[64];
    u8 twelve;
} nj_time;

/* ---- pixels ---- */

static inline u32 nj_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static inline void nj_dot(int x, int y, u32 tone, u32 share) {
    if ((u32)x < NW && (u32)y < NH)
        nj_back[y * NW + x] = nj_mix(nj_back[y * NW + x], tone, share);
}

static inline int nj_sin(u32 angle) { return nj_sine[angle & 1023U]; }
static inline int nj_cos(u32 angle) { return nj_sine[(angle + 256U) & 1023U]; }

static u32 nj_hash(const char *text) {
    u32 hash = 2166136261U;
    for (; text && *text; text++) hash = (hash ^ (u8)*text) * 16777619U;
    return hash;
}

/* The grid must never draw over the title, details or hints. Dim the
 * outer light gradually before it reaches either boundary. */
#define NJ_GRID_TOP 87
#define NJ_GRID_END 409
#define NJ_GRID_STEP 102

enum { NJ_SOFT, NJ_GRID_LIGHT, NJ_FOCUS };

static void nj_light_rows(int cx, int cy, int radius, u32 tone, u32 power, int grid) {
    int square = radius * radius;
    if (radius <= 0 || !power) return;
    if (power > 256U) power = 256U;
    /* Stop at the last distance that can still change a pixel. A soft
     * light has strength at most power * (1 - distance² / radius²)².
     * Round the square root of power up and retain the boundary. */
    int limit2 = square;
    if (!grid) {
        int root = power <= 4U ? 2 : power <= 9U ? 3 : power <= 16U ? 4 :
                   power <= 36U ? 6 : power <= 64U ? 8 : 16;
        limit2 -= (square - 1) / root;
    }
    u32 step = 65536U * 256U / (u32)square;
    /* Round off the outer halo as it approaches the header or footer.
     * Shorten only the half that would run into the letters. */
    int above = cy - NJ_GRID_TOP, below = NJ_GRID_END - 1 - cy;
    int extent = 0;
    for (int y = cy - radius; y <= cy + radius; y++) {
        if ((u32)y >= NH) continue;
        /* A wider white core shows around the edge of a game case, even
         * when the brightest point is hidden by the object. */
        int dy = y - cy, dy2 = dy * dy;
        if (grid) {
            int limit = dy < 0 ? above : below;
            if (y <= NJ_GRID_TOP || y >= NJ_GRID_END - 1 || limit <= 0) continue;
            if (limit < radius) dy2 = dy2 * square / (limit * limit);
        }
        if (dy2 >= limit2) continue;
        /* The strict circle is one exact row span; the edge moves
         * monotonically on either side of its middle. */
        while (extent * extent + dy2 >= limit2) extent--;
        while ((extent + 1) * (extent + 1) + dy2 < limit2) extent++;
        int x = cx - extent, end = cx + extent + 1;
        if (x < 0) x = 0;
        if (end > NW) end = NW;
        u32 *out = nj_back + y * NW;
        typedef u32 nj_four __attribute__((vector_size(16), aligned(4), may_alias));
        nj_four dx = {(u32)(x - cx), (u32)(x - cx + 1), (u32)(x - cx + 2), (u32)(x - cx + 3)};
        for (; x + 4 <= end; x += 4, dx += 4U) {
            nj_four fall = (((u32)square - (dx * dx + (u32)dy2)) * step) >> 16;
            fall = (fall * fall) >> 8;
            if (grid == NJ_FOCUS) fall = (fall * (512U - fall)) >> 8;
            nj_four share = fall * power >> 8;
            nj_four under = *(const nj_four *)(out + x);
            if (grid) share = share * (256U - (under >> 24) - (under >> 31)) >> 8;
            nj_four keep = 256U - share;
            nj_four rb = ((under & 0xff00ffU) * keep + (tone & 0xff00ffU) * share) >> 8 & 0xff00ffU;
            nj_four g = ((under & 0x00ff00U) * keep + (tone & 0x00ff00U) * share) >> 8 & 0x00ff00U;
            *(nj_four *)(out + x) = rb | g | (under & 0xff000000U);
        }
        for (; x < end; x++) {
            int d = (x - cx) * (x - cx) + dy2;
            u32 fall = (u32)(square - d) * step >> 16;
            fall = fall * fall >> 8;
            if (grid == NJ_FOCUS) fall = (fall * (512U - fall)) >> 8;
            u32 share = fall * power >> 8;
            if (grid) share = share * (256U - (out[x] >> 24) - (out[x] >> 31)) >> 8;
            out[x] = nj_mix(out[x], tone, share) | (out[x] & 0xff000000U);
        }
    }
}

static void nj_light(int cx, int cy, int radius, u32 tone, u32 strength) {
    nj_light_rows(cx, cy, radius, tone, strength, NJ_SOFT);
}

/* A filled convex shape, its edges smoothed: four lines a row, x in 1/16. */
struct nj_point { int x, y; };       /* 1/16 pixel */

/* A transparent face can have a reflection over its base color. Both
 * layers use the same outline and the same four samples down each row. */
static void nj_coat(const struct nj_point *point, u32 count, u32 tone, u32 share,
                    u32 light, u32 sheen) {
    static u16 cover[NW + 2];
    int top = 0x7fffffff, bottom = -0x7fffffff;
    for (u32 i = 0U; i < count; i++) {
        if (point[i].y < top) top = point[i].y;
        if (point[i].y > bottom) bottom = point[i].y;
    }
    top >>= 4, bottom = (bottom >> 4) + 1;
    if (top < 0) top = 0;
    if (bottom > NH - 1) bottom = NH - 1;
    for (int y = top; y <= bottom; y++) {
        int left = NW, right = -1;
        for (u32 line = 0U; line < 4U; line++) {
            int at = y * 16 + 2 + (int)line * 4, from = 0x7fffffff, to = -0x7fffffff;
            for (u32 i = 0U; i < count; i++) {
                struct nj_point a = point[i], b = point[i + 1U < count ? i + 1U : 0U];
                if ((a.y <= at) == (b.y <= at)) continue;
                int x = a.x + (int)((long)(at - a.y) * (b.x - a.x) / (b.y - a.y));
                if (x < from) from = x;
                if (x > to) to = x;
            }
            if (from < 0) from = 0;
            if (to > NW * 16) to = NW * 16;
            if (from >= to) continue;
            int x0 = from >> 4, x1 = to >> 4;
            if (x0 < left) left = x0;
            if (x1 > right) right = x1;
            if (x0 == x1) {
                cover[x0] = (u16)(cover[x0] + to - from);
                continue;
            }
            cover[x0] = (u16)(cover[x0] + 16 - (from & 15));
            for (int x = x0 + 1; x < x1; x++) cover[x] = (u16)(cover[x] + 16);
            cover[x1] = (u16)(cover[x1] + (to & 15));
        }
        if (left > right) continue;
        if (right >= NW) right = NW - 1;
        u32 *out = nj_back + (u32)y * NW;
        for (int x = left; x <= right; x++) {
            u32 c = cover[x];
            if (!c) continue;
            cover[x] = 0;
            u32 base = c >= 64U && share >= 256U ? tone : nj_mix(out[x], tone, c * share >> 6);
            out[x] = sheen ? nj_mix(base, light, c * sheen >> 6) : base;
        }
        cover[NW] = 0;
    }
}

static void nj_shape(const struct nj_point *point, u32 count, u32 tone, u32 share) {
    nj_coat(point, count, tone, share, 0U, 0U);
}

/* A colour of its own for each name, so a shelf of games can be told apart. */
static u32 nj_tint(u32 hash) {
    static const u32 tones[] = {0x4f8fe8U, 0xd8575fU, 0x46b98aU, 0xd7a13cU, 0x9a72d6U,
                                0x3fb3c9U, 0xd57abaU, 0x93ad4aU, 0xc97a4bU, 0x6f7fd4U};
    return tones[hash % (sizeof(tones) / sizeof(tones[0]))];
}

/* ---- the dark, and what drifts in it ---- */

#define NJ_FOG 32                    /* cells each way, a tile that repeats */
static u8 nj_fog[NJ_FOG * NJ_FOG];
static int nj_fog_made;

static void nj_make_fog(void) {
    u32 seed = 0x2545f491U;
    static u8 raw[NJ_FOG * NJ_FOG];
    for (u32 i = 0U; i < NJ_FOG * NJ_FOG; i++) {
        seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5;
        raw[i] = (u8)seed;
    }
    for (u32 y = 0U; y < NJ_FOG; y++)
        for (u32 x = 0U; x < NJ_FOG; x++) {
            u32 sum = 0U;
            for (u32 dy = 0U; dy < 3U; dy++)
                for (u32 dx = 0U; dx < 3U; dx++)
                    sum += raw[((y + dy) % NJ_FOG) * NJ_FOG + (x + dx) % NJ_FOG];
            /* Sharpen what the average flattened. */
            int v = ((int)(sum / 9U) - 128) * 2 + 128;
            nj_fog[y * NJ_FOG + x] = (u8)(v < 0 ? 0 : v > 255 ? 255 : v);
        }
    nj_fog_made = 1;
}

/* The ground: a gradient with slow clouds in it. Each cloud cell is 32 pixels. */
static void nj_ground(u32 top, u32 bottom, u32 cloud, u32 t) {
    u32 tone[65], previous = ~0U;
    if (!nj_fog_made) nj_make_fog();
    u32 across = t / 90U, down = t / 210U;
    for (u32 y = 0U; y < NH; y++) {
        u32 base = nj_mix(top, bottom, y * 256U / NH);
        /* Several adjacent rows have the same quantized gradient color. */
        if (base != previous) {
            for (u32 i = 0U; i <= 64U; i++) tone[i] = nj_mix(base, cloud, i);
            previous = base;
        }
        u32 v = y + down, row = v >> 5 & (NJ_FOG - 1U), fy = v & 31U;
        const u8 *upper = nj_fog + row * NJ_FOG;
        const u8 *lower = nj_fog + ((row + 1U) & (NJ_FOG - 1U)) * NJ_FOG;
        u32 *out = nj_back + y * NW;
        u32 u = across & 31U, column = across >> 5;
        u32 x = 0U, a = column & (NJ_FOG - 1U);
        u32 left = upper[a] * (32U - fy) + lower[a] * fy;
        while (x < NW) {
            u32 b = (column + 1U) & (NJ_FOG - 1U);
            /* In 1/1024 of a cell's value, stepped along the row. */
            u32 right = upper[b] * (32U - fy) + lower[b] * fy;
            u32 value = left * (32U - u) + right * u;
            int step = (int)right - (int)left;
            u32 n = 32U - u;
            if (n > NW - x) n = NW - x;
            u32 end = x + n, advance = (u32)step;
            for (; x + 3U < end; x += 4U, value += 4U * advance) {
                out[x] = tone[value >> 12];
                out[x + 1U] = tone[(value + advance) >> 12];
                out[x + 2U] = tone[(value + 2U * advance) >> 12];
                out[x + 3U] = tone[(value + 3U * advance) >> 12];
            }
            for (; x < end; x++, value += advance) out[x] = tone[value >> 12];
            u = 0U;
            left = right; /* The next cell starts on this same edge. */
            column++;
        }
    }
}

/* ---- letters ---- */

struct nj_font {
    const struct nj_glyph *glyphs;
    const u8 *bits;
    int middle, old_scale;
};

static const struct nj_font nj_big = {nj_big_glyphs, nj_big_bits, NJ_BIG_MIDDLE, 3};
static const struct nj_font nj_mid = {nj_mid_glyphs, nj_mid_bits, NJ_MID_MIDDLE, 2};
static const struct nj_font nj_small = {nj_small_glyphs, nj_small_bits, NJ_SMALL_MIDDLE, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int nj_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static u32 nj_utf8(const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 c = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80) {
            *text += 1;
            return '?';
        }
        c = c << 6 | (u32)(s[i] & 0x3f);
    }
    *text += more + 1;
    return c;
}

static const struct nj_glyph *nj_next_glyph(const struct nj_font *font, const char **text) {
    u32 code = nj_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int nj_width(const struct nj_font *font, const char *text) {
    int width = 0;
    if (nj_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += nj_next_glyph(font, &text)->advance;
    return width;
}

/* Draws from x, the middle of the letters at y. Returns where it ended; cuts
 * with three dots what would pass limit. */
static int nj_text(const struct nj_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int top = y - font->middle;
    int end = x + limit, pen = x, cut;
    if (!alpha || limit <= 0) return x;
    if (nj_coded(text)) {
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y < 8 || y > NH - 12) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale,
                          nj_mix(0x101420U, tone, alpha), fits);
        return x + nj_width(font, text);
    }
    text = look_said(text);
    cut = nj_width(font, text) > limit;
    if (cut) {
        end -= 3 * font->glyphs['.' - 32].advance;
        if (end < x) return x;
    }
    u32 color[16], opacity[16];
    int black = (view == VIEW_MENU && !menu_page) || view == VIEW_ADD || view == VIEW_CHOICES;
    u32 edge = black && tone == NJ_CYAN ? 0x09334cU : 0x050911U;
    for (u32 i = 1; i < 16U; i++) {
        color[i] = i <= 5U ? edge : nj_mix(edge, tone, (i - 5U) * 256U / 10U);
        opacity[i] = i <= 4U ? alpha * i * (black ? 12U : 54U) >> 8 : alpha;
        if (black && i > 5U && i < 15U) color[i] = nj_mix(edge, tone, (i - 5U) * (i - 3U) * 256U / 120U);
    }
    while (*text) {
        const struct nj_glyph *g = nj_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        const u8 *bits = font->bits + g->at;
        int at = 0;
        for (int row = 0; row < g->height; row++)
            for (int column = 0; column < g->width; column++, at++) {
                u32 level = bits[at >> 1] >> (at % 2 * 4) & 15U;
                if (level) nj_dot(pen + g->left + column, top + g->top + row,
                                  color[level], opacity[level]);
            }
        pen += g->advance;
    }
    if (cut) pen = nj_text(font, pen, y, "...", tone, alpha, limit);
    return pen;
}

/* The menu's words are capitals; here they are written as a title is, or as a
 * sentence for a note or a hint. */
static const char *nj_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][11] = {
        "RAM", "Wi-Fi", "PortMaster", "USB", "HDMI", "RGB", "SD", "CPU", "kHz", "Bluetooth",
        "L1", "L2", "R1", "R2", "mGBA", "arqGBA", "DraStic", "DSperate", "FBNeo", "MAME", "GX", "PicoDrive"
    };
    u32 length = 0U;
    int first = 1;
    if (nj_coded(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        if (marked && look_accented(c, first, out + length)) {
            length += 2U;
            first = 0;
            continue;
        }
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = sentence ? c == ' ' && length && out[length - 1] == '.' :
                           c == ' ' || c == '&' || c == '/';
        out[length++] = c;
    }
    out[length] = 0;
    /* Keep the spelling inside a sentence as well as in titles. */
    for (u32 at = 0; at < length; at++) {
        if (at && out[at - 1U] != ' ' && out[at - 1U] != '(' && out[at - 1U] != '/') continue;
        for (u32 i = 0; i < sizeof(kept) / sizeof(kept[0]); i++) {
            const char *word = kept[i];
            u32 n = 0;
            while (word[n] && (word[n] | 32) == (out[at + n] | 32)) n++;
            if (word[n]) continue;
            char c = out[at + n];
            if (c && c != ' ' && c != ':' && c != ',' && c != '.' && c != ')' && c != '/') continue;
            for (u32 j = 0; j < n; j++) out[at + j] = word[j];
            break;
        }
    }
    return out;
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *nj_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (nj_coded(name)) return name;
    for (const char *at = name; *at; at++)
        if (*at >= 'a' && *at <= 'z') return name;
    for (; name[length] && length + 1U < size; length++) out[length] = name[length];
    out[length] = 0;
    while (word < length) {
        u32 end = word;
        int roman = 1;
        while (end < length && out[end] != ' ') {
            char c = out[end];
            if (c != 'I' && c != 'V' && c != 'X') roman = 0;
            end++;
        }
        int lower = word > 1U && end < length && out[word - 2U] != '-' &&
                    (string_starts_with(out + word, "OF ") || string_starts_with(out + word, "THE ") ||
                     string_starts_with(out + word, "AND ") || string_starts_with(out + word, "IN ") ||
                     string_starts_with(out + word, "TO ") || string_starts_with(out + word, "A "));
        if (!roman)
            for (u32 i = word + (lower ? 0U : 1U); i < end; i++)
                if (out[i] >= 'A' && out[i] <= 'Z' && out[i - 1U] != '-' && out[i - 1U] != '(')
                    out[i] = (char)(out[i] + 32);
        word = end + 1U;
    }
    return out;
}

static const char *nj_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return nj_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        return look_system_name(name, out, size);
    }
    return nj_name(name, out, size);
}

static const char *nj_word(u32 word, char *out, u32 size) {
    return nj_case(menu_word[word], out, size, 1);
}

/* ---- the time ---- */

struct nj_date { u32 year, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days), and back. */
static struct nj_date nj_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct nj_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long nj_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    return era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long nj_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = nj_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? nj_days((long)year + 1, 1, 1) : nj_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long nj_offset(long utc) {
    u32 hash = nj_hash(nj_time.zone), low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    u32 year = nj_date_of(utc + rule->std * 60L).year;
    long start = nj_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    long end = nj_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* Read the Clock settings once, after applications are ready. */
static void nj_read_clock(void) {
    char text[1024];
    long count;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(nj_time.zone) && line[5 + n] > ' ') {
                nj_time.zone[n] = line[5 + n];
                n++;
            }
            nj_time.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) nj_time.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static void nj_qfill(int x, int y, int w, int h, u32 tone);
static __attribute__((noinline)) void nj_slab(int x0, int y0, int x1, int y1, int r, u32 tone);

/* The hour and the battery, top right. */
BAR_PUT(nightjar_mark_put, nj_dot(x, y, colour, share))

static struct nj_date nj_local_time(void) {
    struct timespec clock = {0, 0};
    if (!nj_files_ready || !bar_clock()) return (struct nj_date){0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&clock, 0, 0, 0, 0);
    return nj_date_of((long)clock.sec + nj_offset((long)clock.sec));
}

static void nj_status(struct nj_date now) {
    char text[16];
    u32 length = 0U;
    int x = 692;
    u32 color = nj_grid_view() ? 0xd4d9dfU : 0xb6bbc9U;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        u32 tone = charging_state == 1 ? 0x8ee08eU : bar_battery_low() ? 0xff9287U : color;
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            x -= nj_width(&nj_small, text);
            (void)nj_text(&nj_small, x, 28, text, tone, 256U, 60);
        }
        if (bar_battery_icon()) {
            x -= bar_battery_percent() ? 34 : 25;
            nj_slab(x - 1, 20, x + 26, 36, 4, 0x101423U);
            nj_slab(x, 21, x + 23, 35, 3, tone);
            nj_qfill(x + 23, 25, 2, 6, tone);
            nj_slab(x + 2, 23, x + 21, 33, 1, 0x101423U);
            nj_qfill(x + 3, 24, (battery_percent * 17 + 50) / 100, 8, tone);
        }
        x -= 13;
    }
    x = draw_bar_smooth(nightjar_mark_put, x + 6, 19, color, BAR_REGULAR) - 16;
    if (!now.month) return;
    u32 hour = nj_time.twelve ? (now.hour % 12U ? now.hour % 12U : 12U) : now.hour;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (now.minute < 10U) text[length++] = '0';
    length = append_number(text, length, now.minute);
    if (nj_time.twelve) {
        text[length++] = ' ';
        text[length++] = now.hour < 12U ? 'A' : 'P';
        text[length++] = 'M';
    }
    text[length] = 0;
    x -= nj_width(&nj_small, text);
    (void)nj_text(&nj_small, x, 28, text, color, 256U, 120);
}

static void nj_key_dot(int x, int y, int w, int h, u32 tone) { for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) nj_dot(column, row, tone, 256U); }
/* A dark cap, with the letter or mark of the chosen button layout. */
static void nj_key(int cx, int cy, const char *button) {
    u32 fill = bird_key_fill(button, 0x0b1020U);
    u32 hue = *button == 'A' ? 0x98baffU : *button == 'B' ? 0xff8d85U :
              *button == 'Y' ? 0x76eaceU : 0xf4b9e6U;
    u32 ink = bird_key_ink(button, hue);
    for (int y = -13; y <= 13; y++)
        for (int x = -13; x <= 13; x++) {
            int d = x * x + y * y;
            if (d >= 182) continue;
            u32 c = d < 138 ? fill : nj_mix(fill, y < 0 ? 0xf2faffU : 0U, y < 0 ? 66U : 154U);
            nj_dot(cx + x, cy + y, c, d <= 156 ? 256U : (u32)(182 - d) * 9U);
        }
    const char *mark = bird_key_mark(button);
    int width = nj_width(&nj_mid, mark);
    if (width) (void)nj_text(&nj_mid, cx - width / 2, cy + 1, mark, ink, 256U, 26);
    else bird_key_over(button, cx, cy, 24, ink, nj_key_dot);
}

struct nj_hint { const char *button, *label; char text[48]; int width; };

static int nj_start_hint(void) {
    return view == VIEW_SYSTEMS && selected_note() == menu_word[WORD_OPTIONS_HINT] &&
           string_starts_with(menu_word[WORD_OPTIONS_HINT], "START: ") &&
           pending_launch.kind == PENDING_LAUNCH_NONE;
}

static int nj_unresolved(u32 item);

static void nj_footer(void) {
    struct nj_hint hint[4];
    const char *action = selected_action();
    int home = view == VIEW_MENU && !menu_page;
    int pending = pending_launch.kind != PENDING_LAUNCH_NONE;
    int n = 0;
    if (home && nj_files_ready && nj_unresolved(item_on_row(selection)) && !tile_waits(selection)) action = 0;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        hint[n++] = (struct nj_hint){.button = "A", .label = menu_word[WORD_REPLACE]};
        hint[n++] = (struct nj_hint){.button = "B", .label = menu_word[WORD_KEEP]};
    } else {
        int random = random_scope() != RANDOM_NONE;
        if (action) hint[n++] = (struct nj_hint){.button = "A", .label = action};
        if (!home) hint[n++] = (struct nj_hint){.button = "B", .label = menu_word[view == VIEW_SEARCH && search_length &&
                                                   selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]};
        if (selected_can_be_favorite() || selected_can_go_home())
            hint[n++] = (struct nj_hint){.button = "Y", .label = menu_word[home || on_collection_row() ? WORD_EDIT : WORD_ADD_TO]};
        if (random) hint[n++] = (struct nj_hint){.button = "X", .label = menu_word[WORD_RANDOM]};
    }
    for (int i = 0; i < n; i++)
        hint[i].label = nj_case(hint[i].label, hint[i].text, sizeof(hint[i].text), 1);
    const struct nj_font *font = &nj_mid;
    int gap = n > 3 ? 36 : 52, span = 0;
    int start = nj_start_hint();
    char detail[64];
    const char *options = start ? nj_case(menu_word[WORD_OPTIONS_HINT] + 7, detail, sizeof(detail), 1) : "";
    int extra = start ? 64 + nj_width(&nj_small, options) : 0;
    if (start) gap = 20;
    for (;;) {
        span = 0;
        for (int i = 0; i < n; i++) {
            hint[i].width = nj_width(font, hint[i].label);
            span += 33 + hint[i].width + (i ? gap : 0);
        }
        if (span + extra + (start ? gap : 0) <= (pending ? 488 : 666) || font == &nj_small) break;
        font = &nj_small;
        gap = 18;
    }
    if (span > 654) {
        int room = (654 + gap) / n - gap - 33;
        span = 0;
        for (int i = 0; i < n; i++) {
            if (hint[i].width > room) hint[i].width = room;
            span += 33 + hint[i].width + (i ? gap : 0);
        }
    }
    int include = start && span + extra + gap <= 672;
    int x = pending ? 690 - span : (NW - span - (include ? extra + gap : 0)) / 2;
    if (pending && x > 150) {
        char title[48];
        const char *head = nj_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                 ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title), 0);
        int end = nj_text(&nj_small, 28, 449, head, NJ_YELLOW, 240U, 120);
        if (x - end >= 62)
            (void)nj_text(&nj_small, end + 10, 449, pending_launch_name(&pending_launch),
                          NJ_WHITE, 220U, x - end - 26);
    }
    /* Leave each button in place as actions come and go on Home.
     * Longer translations keep the measured spacing above. */
    int fixed = home && !pending && pending_replacement != PENDING_REPLACEMENT_CONFIRM;
    for (int i = 0; i < n; i++)
        if (hint[i].width > (*hint[i].button == 'Y' ? 78 : 107)) fixed = 0;
    for (int i = 0; i < n; i++) {
        if (fixed) x = *hint[i].button == 'A' ? 241 : *hint[i].button == 'Y' ? 398 : 529;
        nj_key(x + 13, 449, hint[i].button);
        (void)nj_text(font, x + 33, 449, hint[i].label, NJ_WHITE, 256U, hint[i].width);
        x += hint[i].width + 33 + gap;
    }
    if (start) {
        int y = include ? 449 : 420;
        if (!include) x = (NW - extra) / 2;
        nj_slab(x, y - 11, x + 57, y + 12, 11, 0x0b1020U);
        (void)nj_text(&nj_small, x + 8, y, "Start", 0xd2d7e8U, 256U, 52);
        (void)nj_text(&nj_small, x + 64, y, options, NJ_WHITE, 256U, 360);
    }
}

/* ---- pages of the tree: a list beside twelve rods of glass ---- */


#include "solid.h"
#include "models.h"
#include "icons.h"
#include "home.h"
#include "glass.h"

/* The page's own name, and the pages above it, top left. */
/* Keep the nearest parents, leaving space for every mark and a 12-hour clock. */
static void nj_trail(u32 node) {
    const char *names[6];
    char words[6][64];
    u32 deep = 0U;
    int x = 28, room = 412 - x;
    for (u32 at = node; at && deep < 6U; at = menu_parent(at)) {
        names[deep] = nj_case(menu_node_label(at), words[deep], sizeof(words[deep]), 0);
        int width = nj_width(&nj_small, names[deep]);
        if (deep && width > room) break;
        room -= width + 16 + nj_width(&nj_small, "/");
        deep++;
    }
    while (deep) {
        deep--;
        x = nj_text(&nj_small, x, 28, names[deep], deep ? NJ_GREY : NJ_YELLOW, 256U, 412 - x);
        if (deep) x = nj_text(&nj_small, x + 8, 28, "/", NJ_GREY, 160U, 20) + 8;
    }
}

/* Use the launcher's separator and the name supplied by a connected
 * application. The name can itself contain spaces. */
static const char *nj_row_value(u32 item, const char **name, char *label, u32 size) {
    struct row_value value;
    if (item_is_served(item)) {
        *name = served[(item & ITEM_INDEX) - SERVED_FIRST].label;
        return served_value(item & ITEM_INDEX);
    }
    if (!row_may_have_value(item) || !row_value_of(*name, &value)) return 0;
    u32 n = (u32)(value.text - *name - 2);
    if (n >= size) n = size - 1U;
    label[n] = 0;
    for (u32 j = 0; j < n; j++) label[j] = (*name)[j];
    *name = label;
    return value.text;
}

/* On a page with settings, group the title, setting and value. On pages
 * of destinations show where Up and Down will go. The layout is the same
 * all the way through each page, even on a row without a value. */
static void nj_page(u64 now) {
    int middle = 494;
    u32 count = menu_row_count;
    int focused = count <= 1;
    if (!page_state)
        for (u32 i = 0; i < count; i++)
            if (node_changes_here(menu_row[i])) {
                focused = 1;
                break;
            }
    if (menu_parent(menu_page)) nj_trail(menu_parent(menu_page));
    char caption[96];
    const char *page = nj_case(menu_node_label(menu_page), caption, sizeof(caption), 0);
    nj_center(nj_width(&nj_big, page) <= 382 ? &nj_big : &nj_mid, middle,
              focused ? 176 : 137, page, NJ_YELLOW, 256U, 382);
    if (!count || selection >= count) return;
    u32 age = (u32)(now - nj_at.moved);
    int shift = 0;
    if (age < NJ_MOVE_MS) {
        int left = (int)(NJ_MOVE_MS - age);
        shift = nj_at.direction * 28 * left * left / (int)(NJ_MOVE_MS * NJ_MOVE_MS);
    }
    int reach = focused ? 0 : 1;
    for (int j = -reach; j <= reach; j++) {
        if (count == 2 && ((j < 0 && !selection) || (j > 0 && selection))) continue;
        char words[128], label[128], shown_value[128];
        u32 i = (u32)((int)(selection + count) + j) % count;
        u32 item = item_on_row(i);
        const char *name = item_name(item);
        if (!name) continue;
        const char *value = nj_row_value(item, &name, label, sizeof(label));
        const char *title = nj_case(name, words, sizeof(words), 0);
        u32 alpha = row_is_muted(i) ? 150U : 256U;
        if (j) {
            alpha = alpha * (192U - (u32)(shift < 0 ? -shift : shift) * 5U) >> 8;
            nj_center(nj_width(&nj_mid, title) <= 350 ? &nj_mid : &nj_small,
                      middle, (j < 0 ? 182 : 314) + shift / 2, title, 0xbfc1cdU, alpha, 350);
            continue;
        }
        int two = value && value[0];
        int y = two ? 228 : 240;
        if (count > 1) {
            nj_wedge(676, y - 9, 0, -1, NJ_GREY);
            nj_wedge(676, y + 9, 0, 1, NJ_GREY);
        }
        y += shift / 2;
        nj_light(middle, y, 49, 0x1251a0U, 84U);
        if (item_is_served(item) && served[(item & ITEM_INDEX) - SERVED_FIRST].bars) {
            int bars = served[(item & ITEM_INDEX) - SERVED_FIRST].bars;
            for (int bar = 0; bar < 4; bar++)
                nj_qfill(306 + bar * 6, y + 3 - bar * 4, 4, 5 + bar * 4,
                         bar < bars ? NJ_CYAN : 0x605a7bU);
        }
        nj_title_center(middle, y, title, 322, NJ_CYAN, alpha);
        if (two) {
            const char *v = nj_case(value, shown_value, sizeof(shown_value), 0);
            const struct nj_font *font = nj_width(&nj_big, v) <= 290 ? &nj_big :
                                         nj_width(&nj_mid, v) <= 290 ? &nj_mid : &nj_small;
            int adjustable = node_changes_here(item & ITEM_INDEX);
            y += 36;
            nj_center(font, middle, y, v, NJ_WHITE, alpha, adjustable ? 290 : 326);
            if (adjustable) {
                int dx = nj_width(font, v) / 2 + 23;
                if (dx > 164) dx = 164;
                nj_wedge(middle - dx, y, -1, 0, NJ_WHITE);
                nj_wedge(middle + dx, y, 1, 0, NJ_WHITE);
            }
        }
    }
    const char *note = selected_note();
    if (note) {
        char words[128];
        nj_center(&nj_small, 360, 410, nj_case(note, words, sizeof(words), 1), NJ_WHITE, 235U, 654);
    }
}

/* ---- the browser: a grid of things, as on a memory card ---- */

#define NJ_ROWS 3U
#define NJ_COLUMNS 5U

static u32 ni_turn_t, ni_turn_item = ~0U; /* when the chosen one began to turn */
static u32 ni_left_item = ~0U; /* the one just left */
#define NJ_FAN_MS 280U               /* a new grid spreads out from its middle */
#define NJ_BACK_MS 240U

static int nj_grid_view(void) {
    return view != VIEW_MENU && view != VIEW_ADD && view != VIEW_CHOICES && view != VIEW_SEARCH;
}

static u32 nj_columns(void) { return NJ_COLUMNS; }
/* Keep the same columns and pad movement. A single short shelf has
 * room on both sides and a full line for the title below it. */
static int nj_grid_x(u32 column, u32 count) {
    if (count > NJ_COLUMNS) return (int)(column + 1U) * (NW / (int)(NJ_COLUMNS + 1U));
    int step = count < 4U ? 164 : count == 4U ? 148 : 126;
    return NW / 2 + ((int)column * 2 + 1 - (int)count) * step / 2;
}

static int nj_grid_y(u32 row, u32 count) {
    if (count <= NJ_COLUMNS) return 211;
    if (count <= 2U * NJ_COLUMNS) return 177 + (int)row * 128;
    return 147 + (int)row * NJ_GRID_STEP;
}

/* The wall behind: four corners' colours run into each other, with a grain of
 * one step so that the slow change shows no bands. */
static void ni_wall(int y0, int y1, u32 tl, u32 tr, u32 bl, u32 br) {
    static const u8 grain[2][2] = {{1, 3}, {4, 2}};
    for (int y = y0; y < y1; y++) {
        u32 down = (u32)y * 256U / NH;
        u32 a = nj_mix(tl, bl, down), b = nj_mix(tr, br, down);
        int r = (int)(a >> 16 & 255U) << 16, g = (int)(a >> 8 & 255U) << 16, bb = (int)(a & 255U) << 16;
        int dr = (((int)(b >> 16 & 255U) << 16) - r) / NW, dg = (((int)(b >> 8 & 255U) << 16) - g) / NW;
        int db = (((int)(b & 255U) << 16) - bb) / NW;
        u32 *out = nj_back + (u32)y * NW;
        const u8 *row = grain[y & 1];
        for (int x = 0; x < NW; x++, r += dr, g += dg, bb += db) {
            int n = row[x & 1] << 13;
            out[x] = (u32)((r + n) >> 16) << 16 | (u32)((g + n) >> 16) << 8 | (u32)((bb + n) >> 16);
        }
    }
}

static void ni_browser_wall(int y0, int y1) {
    ni_wall(y0, y1, 0xa1bfd6U, 0x313632U, 0x7291a9U, 0x020407U);
}

/* A small memory card, drawn flat beside the page's name. */
static void ni_card_mark(int x, int y) {
    nj_slab(x + 2, y + 3, x + 26, y + 35, 4, 0x2a2c30U);
    nj_slab(x, y, x + 24, y + 32, 4, 0x16181dU);
    nj_qfill(x + 5, y + 4, 14, 8, 0x50545eU);
    for (int i = 0; i < 4; i++) nj_qfill(x + 4 + i * 5, y + 27, 3, 5, 0xc8a850U);
}

static void ni_arrow(int cx, int y, int up) {
    struct nj_point at[3] = {{(cx - 12) * 16, y * 16}, {(cx + 12) * 16, y * 16},
                             {cx * 16, (up ? y - 11 : y + 11) * 16}};
    nj_shape(at, 3U, 0x2f5be0U, 256U);
}

/* A line of text ending at x. nj_text already draws its shadow. */
static void ni_text_right(const struct nj_font *font, int x, int y, const char *text, u32 tone,
                          int limit) {
    int width = nj_width(font, text);
    if (width > limit) width = limit;
    (void)nj_text(font, x - width, y, text, tone, 256U, width + 4);
}

static void ni_text(const struct nj_font *font, int x, int y, const char *text, u32 tone, int limit) {
    (void)nj_text(font, x, y, text, tone, 256U, limit);
}

/* A name in two lines at most, broken between words, ending at x. */
static void ni_name(int x, int y, const char *name, u32 tone) {
    if (nj_width(&nj_big, name) <= 330) {
        ni_text_right(&nj_big, x, y + 2, name, tone, 330);
    } else if (nj_width(&nj_mid, name) <= 340) {
        ni_text_right(&nj_mid, x, y, name, tone, 340);
    } else {
        char first[128];
        const struct nj_font *font = &nj_mid;
        const char *rest = nj_split(font, name, first, 340);
        if (nj_width(font, rest) > 340)
            font = &nj_small, rest = nj_split(font, name, first, 340);
        ni_text_right(font, x, y - 5, first, tone, 340);
        ni_text_right(font, x, y + 17, rest, tone, 340);
    }
}

/* The things themselves: what moves. */
/* what: NI_ALL, or the others alone, or the chosen one alone. */
enum { NI_ALL, NI_OTHERS, NI_ONE };
static void ni_grid_sprite(const u32 *pixels, int side, int cx, int cy, u32 share) {
    ni_put_rows(pixels, side, cx - side / 2, cy - side / 2, share, NJ_GRID_TOP, NJ_GRID_END, 0xffffffU);
}

static void ni_grid(u32 t, u64 now, int what) {
    u32 count = current_count();
    u32 row_of = count ? selection / NJ_COLUMNS : 0U;
    u32 rows = (count + NJ_COLUMNS - 1U) / NJ_COLUMNS;
    if (row_of < nj_at.first) nj_at.first = row_of;
    if (row_of >= nj_at.first + NJ_ROWS) nj_at.first = row_of - NJ_ROWS + 1U;
    if (rows <= NJ_ROWS) nj_at.first = 0U;
    else if (nj_at.first > rows - NJ_ROWS) nj_at.first = rows - NJ_ROWS;
    u32 since = (u32)(now - nj_at.moved), grown = since >= NJ_MOVE_MS ? 256U : since * 256U / NJ_MOVE_MS;
    u32 came = (u32)(now - nj_at.changed), fan = came >= NJ_FAN_MS ? 256U : came * 256U / NJ_FAN_MS;
    fan = 256U - ((256U - fan) * (256U - fan) >> 8); /* fast, then settling */
    grown = 256U - ((256U - grown) * (256U - grown) >> 8);
    if (!count) {
        (void)nj_text(&nj_mid, 40, 240, menu_word[WORD_LOADING], NJ_WHITE, 200U, 400);
        return;
    }
    int shelf = count <= NJ_COLUMNS;
    ni_stamp++;
    for (u32 pass = what == NI_ONE; pass < (what == NI_OTHERS ? 1U : 2U); pass++) /* the chosen one last */
        for (u32 row = nj_at.first; row < nj_at.first + NJ_ROWS; row++)
            for (u32 column = 0U; column < NJ_COLUMNS; column++) {
                u32 i = row * NJ_COLUMNS + column;
                if (i >= count) break;
                int chosen = i == selection;
                if ((u32)chosen != pass) continue;
                u32 item = item_on_row(i);
                struct ni_slot *s = ni_for(item);
                int cx = nj_grid_x(column, count), cy = nj_grid_y(row - nj_at.first, count);
                cx = 360 + ((cx - 360) * (int)(128U + fan / 2U) >> 8);
                cy = 249 + ((cy - 249) * (int)(128U + fan / 2U) >> 8);
                u32 share = (row_is_muted(i) ? 110U : 256U) * (64U + fan * 3U / 4U) >> 8;
                int fresh = 0;
                if (chosen && ni_turn_item != item) {
                    ni_left_item = ni_turn_item;
                    ni_turn_item = item, ni_turn_t = t;
                    fresh = 1; /* the press shows at once, with the kept picture */
                }
                if (chosen) {
                    nj_focus = s;
                    u32 age = t - ni_turn_t;
                    int bob = nj_sin(age * 2U / 3U) * 3 >> 14;
                    int side = shelf ? nj_home_side(s) : NI_CHOSEN;
                    if (!s->fine) fresh = 1;
                    if (!fresh) {
                        ni_screen(s, t * 2U);
                        u32 peak = shelf ? (u32)nj_home_size(s) : 107U;
                        if (peak > 137U) peak = 137U;
                        if (peak < 94U) peak = 94U;
                        ni_turn(s, side, 93.0f + (float)(grown * (peak - 93U) >> 8) +
                                (float)(nj_sin(grown * 2U) * 3 >> 14), age);
                    }
                    /* Keep the glow behind the shell, including on the brightest frames. */
                    u32 strength = (u32)(216 + (nj_sin(t / 2U) * 30 >> 14));
                    u32 focus = 160U + (grown * 3U >> 3);
                    nj_light_rows(cx, cy + 4, shelf ? 99 : 78, 0x65caffU, strength * focus >> 8, NJ_FOCUS);
                    nj_light_rows(cx, cy + 4, shelf ? 88 : 68, 0xffffffU, focus, NJ_FOCUS);
                    if (!fresh) ni_shade(ni_front, side, cx - side / 2 + 3,
                                         cy - side / 2 + bob + 3, 106U * share >> 8);
                    if (!fresh) ni_grid_sprite(ni_front, side, cx, cy + bob, share);
                    else if (s->drawn) ni_grid_sprite(s->sprite, NI_CELL, cx, cy, share);
                } else {
                    /* Use the same clock as the decision to keep these pixels.
                     * The animation clock can lag a frame after a press. */
                    if (item == ni_left_item && since < NJ_BACK_MS)
                        nj_light_rows(cx, cy + 4, 70, 0xfff8e8U,
                                      190U * (NJ_BACK_MS - since) / NJ_BACK_MS, NJ_GRID_LIGHT);
                    /* Keep the still silhouette in the unused high byte
                     * of XRGB. A neighbor blocks light from behind it. */
                    if (s->drawn) ni_put_rows(s->sprite, NI_CELL, cx - NI_CELL / 2, cy - NI_CELL / 2,
                                             share, NJ_GRID_TOP, NJ_GRID_END, ~0U);
                }
                if (view != VIEW_FAVORITES && is_item_favorite(item)) {
                    nj_light(cx + 38, cy - 34, 11, NJ_YELLOW, 200U);
                    nj_light(cx + 38, cy - 34, 4, 0xffffffU, 256U);
                }
            }
    if (what == NI_ONE) return;
    if (shelf) {
        char title[128];
        nj_title_center(360, 356, nj_title(item_on_row(selection), title, sizeof(title)), 610,
                        NJ_YELLOW, 256U);
    }
    if (nj_at.first) ni_arrow(47, 114, 1);
    if (nj_at.first + NJ_ROWS < rows) ni_arrow(47, 384, 0);
}

/* The words round them. */
static void nj_browser(u32 t, u64 now) {
    u32 count = current_count();
    char words[96], title[128], place[16];
    const char *in;
    if (view == VIEW_GAMES)
        in = nj_title(ITEM_SYSTEM | active_system, words, sizeof(words));
    else if (view == VIEW_MEDIA_ENTRIES)
        in = nj_title(ITEM_CATEGORY | active_media_category, words, sizeof(words));
    else if (view == VIEW_COLLECTION)
        in = nj_name(open_name, words, sizeof(words));
    else
        in = nj_case(menu_node_label(view_node()), words, sizeof(words), 0);
    ni_card_mark(36, 26);
    ni_text(&nj_mid, 74, 32, in, 0xf2f2eeU, count > NJ_COLUMNS ? 258 : 300);
    ni_grid(t, now, NI_ALL);
    if (!count) return;
    u32 length = append_number(place, 0U, selection + 1U);
    place[length++] = ' ', place[length++] = '/', place[length++] = ' ';
    length = append_number(place, length, count);
    place[length] = 0;
    ni_text(&nj_small, 74, 56, place, 0xf4f5f6U, 200);

    u32 item = item_on_row(selection);
    if (count > NJ_COLUMNS) ni_name(689, 57, nj_title(item, title, sizeof(title)), 0xe9ef7bU);

    const char *under = selected_note();
    struct look_lines told;
    if (nj_start_hint()) return;
    if (under) {
        const char *note = nj_case(under, words, sizeof(words), 1);
        int w = nj_width(&nj_small, note);
        ni_text(&nj_small, w > 640 ? 40 : 360 - w / 2, 420, note, NJ_WHITE, 640);
    }
    else if (view != VIEW_ADD && look_lines(&told, in_small)) {
        u32 n = 0U;
        for (const char *p = told.who; *p && n < sizeof(title) - 1U; p++) title[n++] = *p;
        if (told.who[0] && told.what[0] && n < sizeof(title) - 4U) title[n++] = ' ', title[n++] = '-', title[n++] = ' ';
        for (const char *p = told.what; *p && n < sizeof(title) - 1U; p++) title[n++] = *p;
        title[n] = 0;
        int width = nj_width(&nj_small, title);
        if (width > 640) width = 640;
        ni_text(&nj_small, 360 - width / 2, 420, title, 0xe6e8e2U, width + 4);
    } else if (item < ITEM_MEDIA && view != VIEW_GAMES) {
        const char *system = nj_title(ITEM_SYSTEM | catalog_entry_system(item), words, sizeof(words));
        ni_text(&nj_small, 360 - nj_width(&nj_small, system) / 2, 420, system, 0xe6e8e2U, 640);
    }
}

/* ---- the screens with a shape of their own ---- */

static void nj_bar(int x, int y, int width, int height, u32 share) {
    for (int row = y; row < y + height; row++)
        for (int column = x; column < x + width; column++) nj_dot(column, row, NJ_CYAN, share);
}

/* A check stays beside each collection this item belongs to. */
static void nj_check(int x, int y) {
    struct nj_point tick[] = {{-104, -4}, {-76, -32}, {-32, 12}, {-32, 72},
                              {-32, 12}, {82, -102}, {110, -74}, {-32, 72}};
    nj_light(x, y, 18, 0xb8942aU, 86U);
    for (u32 i = 0; i < 8U; i++) tick[i].x += x * 16, tick[i].y += y * 16;
    nj_shape(tick, 4, NJ_YELLOW, 256U);
    nj_shape(tick + 4, 4, NJ_YELLOW, 256U);
}

static void nj_choices(void) {
    char title[128], words[128], head[64];
    /* A disabled Emulator is still visible. Opens and Starts at appear
     * independently, and changing emulators can hide Opens again. */
    static const u8 heading[CHOICES_ROWS] = {WORD_EMULATOR, WORD_POWER, WORD_OPENS, WORD_STARTS};
    int count = 2 + choices_opens() + !!choices.starts;
    int spacing = count == 2 ? 108 : count == 3 ? 88 : 74;
    int mid = count == 2 ? 163 : count == 3 ? 111 : 92;
    for (u32 row = 0U; row < CHOICES_ROWS; row++) {
        if (row > 1U && !choices_row(row)) continue;
        const char *name = row == 0U ? choices_core_text() : row == 1U ? choices_power_text() :
                           row == 2U ? menu_word[choices.extras ? WORD_ALL_EXTRAS : WORD_FASTEST] :
                                       menu_word[choices.title ? WORD_TITLE_SCREEN : WORD_LAST_POSITION];
        const char *value = nj_case(name, words, sizeof(words), 0);
        int fixed = !row && !choices.emulators, chosen = row == selection;
        nj_center(count == 4 ? &nj_small : &nj_mid, 510, mid - (count == 4 ? 28 : 33),
                  nj_word(heading[row], head, sizeof(head)), NJ_YELLOW, 256U, 300);
        const struct nj_font *font = chosen && nj_width(&nj_big, value) <= 280 ? &nj_big : &nj_mid;
        nj_center(font, 510, mid, value, chosen ? NJ_CYAN : NJ_WHITE, fixed ? 150U : 256U, 280);
        if (chosen && !fixed) {
            int dx = nj_width(font, value) / 2 + 23;
            if (dx > 164) dx = 164;
            nj_wedge(510 - dx, mid, -1, 0, NJ_WHITE);
            nj_wedge(510 + dx, mid, 1, 0, NJ_WHITE);
        }
        mid += spacing;
    }
    const char *note = choices_note();
    if (!note && !selection && choices_pair() && choices.core >= (u32)choices_of_game()) {
        u32 core = choices.emulators->cores[choices.core - (u32)choices_of_game()];
        u32 first = core == PLAY_CORE_ARQ_GBA ? WORD_ARQGBA_CPU : WORD_MGBA_MOST;
        int lines = first == WORD_ARQGBA_CPU ? 4 : 2;
        for (int i = 0; i < lines; i++)
            nj_center(&nj_small, 510, 374 + (2 * i + 1 - lines) * 12,
                      nj_word(first + (u32)i, words, sizeof(words)), NJ_WHITE, 230U, 350);
    }
    if (!note && selection >= 2U) {
        u32 which = selection == 2U ? (choices.extras ? WORD_ALL_EXTRAS_NOTE : WORD_FASTEST_NOTE) :
                                      (choices.title ? WORD_TITLE_NOTE : WORD_LAST_NOTE);
        const char *one = menu_word[which], *two = menu_word[which + 1U];
        if (string_length(one) + string_length(two) + 2U <= sizeof(title)) {
            u32 end = append_text(title, 0, one);
            title[end++] = ' ';
            append_text(title, end, two);
            note = title;
        }
    }
    if (note) {
        const char *line = nj_case(note, words, sizeof(words), 1);
        if (nj_width(&nj_small, line) <= 340)
            nj_center(&nj_small, 510, 373, line, NJ_GREY, 256U, 340);
        else nj_two_lines(&nj_small, 510, 375, line, 340, NJ_WHITE, 224U);
    }
}

/* "Add to", Home's Edit and a game's emulator and power. */
static void nj_options(u32 t) {
    char title[128], words[96], head[64];
    u32 item = view == VIEW_ADD ? add_item : choices.item;
    ni_stamp++;
    struct ni_slot *one = nj_focus = ni_for(item);
    u32 since = (u32)(boot_ms() - nj_at.changed);
    int x = 178, y = 204;
    nj_light(x, y, 119, 0x274780U, 150U);
    nj_orbit(x, y, t, 1);
    if (one->fine) {
        if (since <= NJ_FRAME_MS) nj_foreground(x, y, one->sprite, NI_CELL, y - NI_CELL / 2, 256U);
        else {
            ni_screen(one, t);
            int side = nj_home_side(one);
            ni_turn(one, side, nj_home_size(one), since);
            int lift = nj_rim(ni_front, side, one);
            nj_foreground(x, y, ni_front, side, y - side / 2 + lift, 256U);
        }
    } else nj_foreground(x, y, 0, 0, 0, 0U);
    nj_title_center(x, 376, nj_title(item, title, sizeof(title)), 306, NJ_WHITE, 256U);
    if (view == VIEW_ADD) {
        u32 count = add_rows(), visible = count < 7U ? count : 7U;
        u32 first = selection > 3U ? selection - 3U : 0U;
        if (first > count - visible) first = count - visible;
        int top = 248 - ((int)visible - 1) * 21;
        nj_center(&nj_mid, 510, top - 55, nj_word(add_tile < HOME_MAX ? WORD_EDIT : WORD_ADD_TO,
                                                  head, sizeof(head)), NJ_YELLOW, 256U, 300);
        for (u32 i = first; i < first + visible; i++) {
            int row = top + (int)(i - first) * 42, chosen = i == selection;
            const char *name = nj_title(item_on_row(i), words, sizeof(words));
            const struct nj_font *font = chosen && nj_width(&nj_big, name) <= 300 ? &nj_big : &nj_mid;
            int width = nj_width(font, name);
            if (width > 300) width = 300;
            if (chosen) {
                nj_light(488, row, 38, 0x08548cU, 68U);
                nj_light(532, row, 38, 0x08548cU, 68U);
            }
            nj_center(font, 510, row, name, chosen ? NJ_CYAN : NJ_GREY, 256U, 300);
            if (add_row_is_member(i)) nj_check(530 + width / 2, row);
        }
        if (count > visible) {
            char index[20];
            u32 n = append_number(index, 0, selection + 1U);
            n = append_text(index, n, " / ");
            n = append_number(index, n, count);
            index[n] = 0;
            nj_center(&nj_small, 510, 410, index, NJ_GREY, 236U, 150);
        }
        return;
    }
    nj_choices();
}

/* The keyboard stays in place as the four results change. Show the
 * system beside each game, including when two results share a title. */
static void nj_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    nj_trail(view_node());
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    nj_bar(46, 92, 628, 1, 76U);
    if (length) {
        /* Keep the insertion point after the last character, even for
         * eighteen W's and a five-digit position and total. */
        int room = selection == SEARCH_KEYS ? 530 : 452;
        const struct nj_font *font = nj_width(&nj_big, text) <= room ? &nj_big : &nj_mid;
        int end = nj_text(font, 50, 65, text, NJ_WHITE, 256U, room);
        nj_bar(end + 4, 53, 2, 26, 240U);
        if (search_count) {
            u32 digits = 0;
            if (selection != SEARCH_KEYS) {
                digits = append_number(text, digits, selection + 1U);
                digits = append_text(text, digits, " / ");
            }
            digits = append_number(text, digits, search_count);
            text[digits] = 0;
            ni_text_right(&nj_small, 670, 68, text, NJ_WHITE, 156);
        }
    } else {
        char hint[64];
        nj_bar(49, 54, 2, 25, 240U);
        (void)nj_text(&nj_mid, 61, 66, nj_word(WORD_SEARCH_HINT, hint, sizeof(hint)), NJ_GREY, 256U, 580);
    }
    if (length && !search_count) {
        char words[64];
        nj_center(&nj_mid, 360, 168, nj_word(WORD_NO_MATCH, words, sizeof(words)), NJ_GREY, 256U, 620);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[128], machine[64];
        int y = 113 + (int)i * 30;
        u32 row = first + i, item = item_on_row(row);
        int lit = row == selection;
        const char *system = nj_title(ITEM_SYSTEM | catalog_entry_system(item), machine, sizeof(machine));
        int w = nj_width(&nj_small, system);
        if (w > 180) w = 180;
        const char *name = nj_title(item, title, sizeof(title));
        if (lit) {
            nj_light(53, y, 22, 0x226ceaU, 180U);
            nj_light(53, y, 11, 0x82dbffU, 252U);
            nj_light(53, y, 5, 0xffffffU, 256U);
        }
        ni_text(nj_width(&nj_mid, name) <= 575 - w ? &nj_mid : &nj_small,
                73, y, name, lit ? NJ_CYAN : 0xd9dce7U, 575 - w);
        ni_text_right(&nj_small, 670, y, system, lit ? NJ_WHITE : NJ_GREY, w);
    }
    /* Keep the route from the keyboard to the matches between the
     * two groups. Only the selected game gets a marker beside it. */
    if (search_count && selection == SEARCH_KEYS) {
        char words[48];
        const char *games = menu_node_label(MENU_NODE_MANAGE_GAMES);
        const char *label = string_equal(games, "GAMES") ? "Results" : nj_case(games, words, sizeof(words), 0);
        int w = nj_width(&nj_small, label);
        if (w > 240) w = 240;
        int x = 360 - (w + 24) / 2;
        int down = search_key_row(search_key) + 1U == SEARCH_KEY_ROWS;
        nj_bar(46, 232, x - 64, 1, 58U);
        nj_bar(738 - x, 232, x - 64, 1, 58U);
        nj_wedge(x + 8, 232, 0, down ? 1 : -1, NJ_GREY);
        ni_text(&nj_small, x + 24, 232, label, NJ_GREY, w);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 60 + (int)search_key_column(key) * 60;
        int y = 267 + (int)search_key_row(key) * 43;
        int width = wide ? 120 : 60;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[48];
        const char *label = !wide ? letter : key == SEARCH_KEY_SPACE &&
                           string_equal(menu_word[WORD_SPACE], "SPACE") ? "Space" :
                           nj_word(key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE, word, sizeof(word));
        const struct nj_font *font = wide && nj_width(&nj_mid, label) > 90 ? &nj_small : &nj_mid;
        if (lit) {
            nj_light(x + width / 2, y, 40, 0x147ce8U, 156U);
            nj_slab(x + 7, y - 18, x + width - 7, y + 18, 4, 0x84e3ffU);
            nj_slab(x + 9, y - 16, x + width - 9, y + 16, 3, 0x144286U);
            nj_bar(x + 10, y - 14, width - 20, 5, 64U);
        }
        nj_center(font, x + width / 2, y, label, lit ? NJ_WHITE : 0xc7c9d9U,
                  selection == SEARCH_KEYS ? 256U : 185U, width - 18);
    }
}

/* Shared by the opening, the dial and the settled browser. */
static u32 nj_still[NW * NH] __attribute__((aligned(4096)));

#include "opening.h"

/* ---- the frame ---- */

/* How far the screen has faded in after a change, 0 to 256. */
static u32 nj_fade(u64 now) {
    u32 since = (u32)(now - nj_at.changed);
    return since >= NJ_MOVE_MS ? 256U : 96U + since * 160U / NJ_MOVE_MS;
}

static void nj_present(int y0, int y1) {
    u32 show = 0U;
    (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &show);
    {
        const u64 *from = (const u64 *)(nj_back + (u32)y0 * NW);
        volatile u64 *to = (volatile u64 *)fb + (u32)y0 * NW / 2U;
        BIRD_PROFILE_RECTANGLE(0, y0, NW, y1 - y0);
        for (u32 n = NW * (u32)(y1 - y0) / 2U; n; n -= 4U, from += 4, to += 4) {
            xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
            ((volatile xrgb_quad *)to)[0] = a;
            ((volatile xrgb_quad *)to)[1] = b;
        }
    }
    framebuffer_barrier();
}

/* Zero means the clock is hidden. */
static u32 nj_minutes(struct nj_date clock) {
    return clock.month ? 1U + clock.hour * 60U + clock.minute : 0U;
}

/* The first press shows the new destination before any work on the dial.
 * While on these pages the cloud and the hour marks are a single picture. */
static void nj_glass_wall(struct nj_date clock, u32 t, int entering) {
    static u32 hour;
    u32 mark = clock.month ? 1U + clock.hour % 12U : 0U;
    if (nj_saved == NJ_DIAL && mark == hour) {
        for (u32 i = 0; i < NW * NH; i++) nj_back[i] = nj_still[i];
    } else if (entering) {
        nj_qfill(0, 0, NW, NH, 0x211b37U);
        nj_saved = NJ_NONE;
    } else {
        nj_ground(0x302443U, 0x281f40U, 0xae86d8U, t);
        nj_dial(clock);
        for (u32 i = 0; i < NW * NH; i++) nj_still[i] = nj_back[i];
        nj_saved = NJ_DIAL;
        hour = mark;
    }
}

static void nj_compose(void) {
    u64 now = boot_ms();
    u32 t = nj_clock_ms + 4000U;
    volatile u8 *display = fb;
    u32 place = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section;
    int home = view == VIEW_MENU && !menu_page;
    u32 opening = 0U;
    if (!nj_at.seen) {
        nj_at.seen = 1;
        nj_at.view = view, nj_at.place = place, nj_at.selection = selection;
        nj_at.changed = nj_at.moved = 0U;
    }
    if (view != nj_at.view || place != nj_at.place) {
        nj_at.changed = nj_at.moved = now - NJ_FRAME_MS;
        nj_at.first = 0U;
        nj_at.direction = 0;
    } else if (selection != nj_at.selection) {
        nj_at.moved = now - NJ_FRAME_MS;
        nj_at.direction = selection == nj_at.selection + 1U || (!selection && nj_at.selection + 1U == menu_row_count)
                              ? 1 : selection + 1U == nj_at.selection || (!nj_at.selection && selection + 1U == menu_row_count)
                              ? -1 : 0;
    }
    nj_at.view = view, nj_at.place = place, nj_at.selection = selection;
    if (nj_opening_at) {
        opening = (u32)(now - nj_opening_at);
        if (opening >= NJ_OPENING_MS || !home) nj_opening_at = 0U, opening = 0U;
    }
    struct nj_date clock = nj_local_time();
    nj_drawn_time = nj_minutes(clock);
    nj_focus = 0;
    int page = view == VIEW_MENU && menu_page;
    if (!page) nj_saved = NJ_NONE;
    if (page) nj_glass_wall(clock, t, now - nj_at.changed <= NJ_FRAME_MS);
    else if (nj_grid_view())
        ni_browser_wall(0, NH);
    else if (nj_opening_at && opening) nj_towers(opening);
    else if (home || view == VIEW_ADD || view == VIEW_CHOICES)
        nj_qfill(0, 0, NW, NH, 0x030408U);
    else
        nj_ground(0x1e142dU, 0x090e22U, 0x765cbaU, 6200U);
    fb = (volatile u8 *)nj_back;
    if (view == VIEW_SEARCH) nj_search();
    else if (view == VIEW_ADD || view == VIEW_CHOICES) nj_options(t);
    else if (home) {
        nj_home(t, now, nj_has_pins());
        if (!nj_opening_at) nj_saved = NJ_HOME;
    } else if (view == VIEW_MENU) {
        if (nj_saved == NJ_DIAL) nj_cubes(t, selection);
        nj_page(now);
    } else nj_browser(t, now);
    nj_footer();
    nj_status(clock);
    fb = display;
    u32 show = nj_fade(now);
    if (show < 256U)
        for (u32 i = 0U; i < NW * NH; i++) nj_back[i] = nj_mix(0U, nj_back[i], show);
    nj_present(0, NH);
}

/* The grid without its chosen thing, kept while only that one moves. */
#define NJ_REACH 83                  /* how far the chosen one and its light go */

/* Both limits are multiples of eight. Copy two groups of four pixels at a time. */
static void nj_restore(int x0, int y0, int x1, int y1) {
    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++) nj_back[y * NW + x] = nj_still[y * NW + x];
}

static void nj_present_part(int x0, int y0, int x1, int y1) {
    u32 show = 0U;
    (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &show);
    BIRD_PROFILE_RECTANGLE(x0, y0, x1 - x0, y1 - y0);
    for (int y = y0; y < y1; y++) {
        volatile xrgb_quad *to = (volatile xrgb_quad *)fb + (u32)(y * NW + x0) / 4U;
        const xrgb_quad *from = (const xrgb_quad *)(nj_back + y * NW + x0);
        for (int n = (x1 - x0) / 4; n > 0; n -= 2, from += 2, to += 2) {
            xrgb_quad a = from[0], b = from[1];
            to[0] = a;
            to[1] = b;
        }
    }
    framebuffer_barrier();
}

/* Repaint the letters over the glow, including long games and the system
 * under a pin. Only the orbit and the object change on the display. */
static void nj_turn_home(u32 t, u64 now) {
    volatile u8 *display = fb;
    int custom = nj_has_pins();
    int x = custom ? 56 : 128, y = custom ? 64 : 88;
    int width = custom ? 336 : 296, height = custom ? 336 : 288;
    nj_qfill(x, y, width, height, 0x030408U);
    fb = (volatile u8 *)nj_back;
    nj_focus = 0;
    nj_home(t, now, custom);
    fb = display;
    nj_present_part(x, y, x + width, y + height);
}

/* Only the cubes turn. At any angle their projected corners fit in
 * 56 pixels around the centers. Leave the path, note and arrows alone. */
static void nj_turn_glass(u32 t) {
    nj_restore(8, 48, 280, 394);
    nj_cubes(t, selection);
    nj_present_part(8, 48, 280, 394);
}

/* A frame of the chosen thing alone: its patch from the kept grid, then it. */
static void nj_compose_chosen(void) {
    u64 now = boot_ms();
    u32 t = nj_clock_ms + 4000U;
    volatile u8 *display = fb;
    if (nj_saved != NJ_GRID) { /* one whole grid, and its still part put aside */
        ni_browser_wall(NJ_GRID_TOP, NJ_GRID_END);
        fb = (volatile u8 *)nj_back;
        ni_grid(t, now, NI_OTHERS);
        for (u32 i = NW * NJ_GRID_TOP; i < NW * NJ_GRID_END; i++) nj_still[i] = nj_back[i];
        ni_grid(t, now, NI_ONE);
        fb = display;
        nj_present(NJ_GRID_TOP, NJ_GRID_END);
        nj_saved = NJ_GRID;
        return;
    }
    u32 count = current_count();
    int cx = nj_grid_x(selection % NJ_COLUMNS, count);
    int cy = nj_grid_y(selection / NJ_COLUMNS - nj_at.first, count);
    int reach = count <= NJ_COLUMNS ? 101 : NJ_REACH;
    int x0 = (cx - reach) & ~7, x1 = (cx + reach + 8) & ~7;
    int y0 = cy + 4 - reach, y1 = cy + 4 + reach;
    if (y0 < NJ_GRID_TOP) y0 = NJ_GRID_TOP;
    if (y1 > NJ_GRID_END) y1 = NJ_GRID_END;
    nj_restore(x0, y0, x1, y1);
    fb = (volatile u8 *)nj_back;
    ni_grid(t, now, NI_ONE);
    fb = display;
    nj_present_part(x0, y0, x1, y1);
}

/* Only the things moved: the wall behind them and they again. */
static void nj_compose_grid(void) {
    u64 now = boot_ms();
    u32 t = nj_clock_ms + 4000U;
    volatile u8 *display = fb;
    ni_browser_wall(NJ_GRID_TOP, NJ_GRID_END);
    fb = (volatile u8 *)nj_back;
    ni_grid(t, now, NI_ALL);
    fb = display;
    nj_present(NJ_GRID_TOP, NJ_GRID_END);
    nj_saved = NJ_NONE;
}

/* A thing in view whose picture is still to be drawn, or its cover to be read. */
static struct ni_slot *ni_wanting(int art) {
    u32 count = current_count(), from = nj_at.first * NJ_COLUMNS;
    if (!nj_grid_view()) return nj_focus && (art ? nj_focus->art_due : !nj_focus->fine) ? nj_focus : 0;
    for (u32 i = from; i < count && i < from + NJ_ROWS * NJ_COLUMNS; i++) {
        u32 item = item_on_row(i);
        for (u32 k = 0U; k < NI_SLOTS; k++) {
            struct ni_slot *s = &ni_slot[k];
            if (!s->used || s->item != item) continue;
            if (art ? s->art_due : !s->fine) return s;
        }
    }
    return 0;
}

/* A whole new frame, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    if (!nj_shown) nj_input_ms = boot_ms();
    nj_compose();
    nj_shown = 1;
    nj_next_ms = boot_ms() + NJ_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the dark, and the first of the towers. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    /* Keep the waiting screen (and goodbye art), but if input is already
     * ready the first interactive draw will replace the whole ground. */
#ifdef BIRD_GOODBYE
    int waiting = 1;
#else
    int waiting = input_fd < 0;
#endif
    if (waiting) {
        nj_ground(0x02030aU, 0x070a18U, 0x2a2f63U, 4000U);
        for (u32 i = 0U; i < NW * NH; i += 2U)
            *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(nj_back + i);
    }
    if (NJ_OPENING_MS) { /* not on the way back from a game or an app */
        long saved = fixed_open(UI_RESUME_PATH, O_RDONLY);
        if (saved >= 0) sys_close((int)saved);
        else nj_opening_due = 1;
    }
    pending_render_invalid = 0U;
    if (waiting) framebuffer_barrier();
    return 1;
}

/* Any press ends the towers at once and wakes the lights. */
static void look_input(void) {
    ni_have = 0U;
    nj_input_ms = boot_ms();
    nj_opening_at = 0U;
    nj_opening_due = 0;
}

/* In the grid the pad moves in two directions. */
static void move_selection(int direction, u32 steps);

static int look_press(u32 code, int *redraw) {
    u32 columns;
    *redraw = 0;
    if (!look_screen() || !nj_grid_view()) return 0;
    columns = nj_columns();
    if (code == BTN_DPAD_LEFT) move_selection(-1, 1U);
    else if (code == BTN_DPAD_RIGHT) move_selection(1, 1U);
    else if (code == BTN_DPAD_UP) move_selection(-1, columns);
    else if (code == BTN_DPAD_DOWN) move_selection(1, columns);
    else return 0;
    return 1;
}

/* Things move while someone is here: not dimmed, not behind a screensaver, and
 * not while the card is still being opened. */
static int nj_alive(u64 now) {
    return nj_shown && view != VIEW_SEARCH && look_may_animate() && !menu_dim_level && !saver &&
           now - nj_input_ms < NJ_ALIVE_MS;
}

static int nj_moving(void) {
    u64 now = boot_ms();
    if (view == VIEW_SEARCH)
        return nj_shown && !saver && !menu_dim_level && now < nj_at.changed + NJ_MOVE_MS + NJ_FRAME_MS;
    return nj_shown && !saver && !menu_dim_level &&
           (nj_opening_at || (nj_at.moved && now < nj_at.moved + NJ_FAN_MS + NJ_FRAME_MS));
}

/* Work waiting: a picture to read or draw, the chosen game's words. */
static int nj_waiting(void) {
    if (!nj_shown || saver || menu_dim_level) return 0;
    if (!nj_grid_view())
        return nj_focus && (!nj_focus->fine || (nj_files_ready &&
               ((!ni_models_tried && nj_focus->model_due) || nj_focus->art_due)));
    return ni_wanting(0) || (nj_files_ready && (!ni_models_tried || ni_wanting(1) || look_about_due()));
}

static int nj_detail_due(u64 now) {
    if (!nj_focus || !nj_focus->detail_due || !nj_focus->fine || !nj_files_ready ||
        !pictures_installed || pictures_mode >= PICTURES_OFF || !nj_alive(now)) return 0;
    /* A library refresh can change the selection without a new press.
     * Only the game at the end of a run needs its larger cover. */
    if (nj_grid_view()) return now - nj_input_ms >= 480U && now - nj_at.moved >= 480U;
    return now - nj_input_ms >= 320U;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    if (nj_waiting() || nj_detail_due(now)) return 0U;
    if (!nj_moving() && !nj_alive(now)) {
        nj_last_ms = 0U;
        return look_hold_timeout(now, timeout_ms);
    }
    wait = nj_next_ms > now ? nj_next_ms - now : 0U;
    return look_hold_timeout(now, wait < timeout_ms ? wait : timeout_ms);
}

/* One frame, when it is due; before that, one piece of what waits. */
static void look_service(void) {
    u64 now = boot_ms();
    /* A stalled start can release the animation hold without the marker.
     * In that case check again only on a press, without a recurring timer. */
    int released = look_hold_over(now);
    if (!nj_files_ready && look_may_animate() && (released || nj_input_ms >= look_check_ms)) {
        if (now < look_hold_end_ms) nj_files_ready = 1;
        else {
            long fd = fixed_open(LOOK_APPS_READY, O_RDONLY);
            look_check_ms = now + 1U;
            if (fd >= 0) sys_close((int)fd), nj_files_ready = 1;
        }
        if (nj_files_ready) nj_read_clock();
    }
    if (nj_opening_due && look_may_animate()) {
        nj_opening_due = 0;
        nj_opening_at = now;
        nj_next_ms = now;
    }
    int moving = nj_moving(), alive = nj_alive(now);
    if (nj_waiting() && (!(moving || alive) || now < nj_next_ms)) {
        if (nj_files_ready && !ni_models_tried && (nj_grid_view() || !nj_focus || nj_focus->model_due)) {
            if (ni_load_models()) /* Keep the old pictures until their replacements are drawn. */
                for (u32 i = 0U; i < NI_SLOTS; i++)
                    if (ni_slot[i].model_due) ni_slot[i].fine = 0U;
            return;
        }
        /* Finish the selected object before fetching the other covers. */
        struct ni_slot *s = nj_focus;
        if (!s && selection < current_count()) s = ni_for(item_on_row(selection));
        if (s) {
            if ((alive || moving) && !s->fine && !(nj_files_ready && s->art_due)) {
                ni_draw(s);
                nj_saved = NJ_NONE;
                return;
            }
            if (!nj_files_ready || !s->art_due) s = 0;
        }
        if (!s && nj_files_ready) s = ni_wanting(1);
        if (s) { /* one read, then its cover */
            (void)ni_read_art(s);
        } else if (nj_files_ready && nj_grid_view() && look_about_due()) {
            look_read_about();
            nj_compose();
            return;
        } else if ((s = ni_wanting(0))) {
            ni_draw(s);
            nj_saved = NJ_NONE;
        }
        /* Show it once nothing more waits, or the frame after will. */
        if (!moving && !alive && !ni_wanting(0) && !(nj_files_ready && ni_wanting(1))) {
            if (nj_grid_view()) nj_compose_grid();
            else nj_compose();
        }
        return;
    }
    if (now < nj_next_ms && nj_detail_due(now)) {
        ni_detail(nj_focus);
        return;
    }
    if ((!moving && !alive) || now < nj_next_ms) return;
    if (alive && nj_last_ms)
        nj_clock_ms += (u32)(now - nj_last_ms < 100U ? now - nj_last_ms : 100U);
    nj_last_ms = alive ? now : 0U;
    nj_next_ms = now + (moving ? NJ_FRAME_MS : NJ_ALIVE_FRAME_MS);
    if (view == VIEW_MENU && !moving && (menu_page ? nj_saved == NJ_DIAL : nj_saved == NJ_HOME) &&
        nj_drawn_time == nj_minutes(nj_local_time())) {
        if (menu_page) nj_turn_glass(nj_clock_ms + 4000U);
        else nj_turn_home(nj_clock_ms + 4000U, now);
    } else if (nj_grid_view() && !nj_opening_at && now >= nj_at.changed + NJ_FAN_MS) {
        if (now >= nj_at.moved + NJ_BACK_MS) nj_compose_chosen();
        else if (now >= nj_at.moved + NJ_MOVE_MS) nj_compose_grid();
        else nj_compose();
    } else {
        nj_compose();
    }
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void nj_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) nj_back[row * 720 + column] = tone;
}

static __attribute__((noinline)) void nj_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        nj_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* Menu takes the whole screen while open. Borrow the picture already in
 * memory, if any. The panel works even before the card is available. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    struct quick_rect at = {0, 0, NW, NH};
    volatile u8 *hold = fb;
    char word[128];
    int middle = 498;
    int top = 251 - ((int)v->count - 1) * 22;
    u32 item = item_on_row(selection);
    fb = (volatile u8 *)nj_back;
    nj_qfill(0, 0, NW, NH, 0x030408U);
    nj_light(193, 216, 133, 0x22437cU, 132U);
    nj_orbit(193, 216, 4225U, 1);
    const u32 *sprite = 0;
    for (u32 i = 0; i < NI_SLOTS; i++) {
        const struct ni_slot *s = &ni_slot[i];
        if (!s->used || s->item != item || !s->fine) continue;
        sprite = s->sprite;
        if (view == VIEW_MENU && !menu_page && item >= ITEM_NODE && item < ITEM_SYSTEM) {
            nj_center(&nj_small, 193, 355, nj_case(menu_node_label(MENU_NODE_HOME), word, sizeof(word), 0),
                      NJ_GREY, 256U, 306);
            nj_center(&nj_mid, 193, 382, nj_title(item, word, sizeof(word)), NJ_WHITE, 256U, 306);
        } else {
            nj_title_center(193, 382, nj_title(item, word, sizeof(word)), 306, NJ_WHITE, 256U);
        }
        break;
    }
    nj_foreground(193, 216, sprite, NI_CELL, 216 - NI_CELL / 2, 256U);
    const char *title = v->title == menu_word[WORD_QUICK_TITLE] ?
                        nj_case(v->title, word, sizeof(word), 0) : nj_name(v->title, word, sizeof(word));
    nj_title_center(middle, top - 64, title, 360, NJ_YELLOW, 256U);
    for (int i = 0; i < v->count; i++) {
        int y = top + i * 44, focused = i == v->at;
        int room = i == v->light ? 196 : 324;
        char label[128];
        const char *name = nj_case(v->label[i], label, sizeof(label), 0);
        const struct nj_font *font = focused && nj_width(&nj_big, name) <= room ? &nj_big :
                                     nj_width(&nj_mid, name) <= room ? &nj_mid : &nj_small;
        if (focused) nj_light(middle, y, 50, 0x085394U, 72U);
        u32 tone = focused ? NJ_CYAN : 0xb9becbU;
        nj_center(font, middle - (i == v->light ? 64 : 0), y, name, tone, 256U, room);
        if (i == v->light) nj_center(&nj_mid, middle + 100, y, v->value, NJ_WHITE, 256U, 76);
        if (focused && (i == v->light || v->what[i] == QUICK_MUSIC)) {
            int dx = nj_width(font, name) / 2 + 19;
            if (dx > 180) dx = 180;
            nj_wedge(i == v->light ? middle + 52 : middle - dx, y, -1, 0, NJ_WHITE);
            nj_wedge(i == v->light ? middle + 148 : middle + dx, y, 1, 0, NJ_WHITE);
        }
    }
    nj_status(nj_local_time());
    char back[48];
    const char *action = nj_case(v->open, word, sizeof(word), 1);
    const char *leave = nj_case(v->back, back, sizeof(back), 1);
    int width = nj_width(&nj_mid, action);
    int other = nj_width(&nj_mid, leave);
    if (width > 275) width = 275;
    if (other > 275) other = 275;
    int x = (NW - 118 - width - other) / 2;
    nj_key(x + 13, 449, "A");
    (void)nj_text(&nj_mid, x + 33, 449, action, NJ_WHITE, 256U, width);
    x += 85 + width;
    nj_key(x + 13, 449, "B");
    (void)nj_text(&nj_mid, x + 33, 449, leave, NJ_WHITE, 256U, other);
    fb = hold;
    quick_swap(nj_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(nj_back);
    (void)nj_text(&nj_big, 96, 240, goodbye_title(), 0xffffffU, 256U, 560);
    goodbye_give(nj_back);
}
#endif
