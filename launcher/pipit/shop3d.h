/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The shop, in meters, built for the library it holds. The door is in the wall
 * at z 0 and the player comes in looking up +z; x runs from -4.5 (left) to 4.5.
 * Every console has its own run of shelves with its own games in boxes of the
 * shape they were sold in; the room is as deep as the library needs. All made
 * here from numbers: no picture files, no maker's logos or templates. The box
 * art is the card's own, laid on by the caller as it comes in. */

#define SH_QUADS 22000
#define SH_TALL 3.1f
#define SH_CUT 6.0f /* meters: see sh_build */
#define SH_CONSOLES 24U
#define SH_CACHE 384U        /* boxes near enough to have their picture at once */
#define SH_CACHED 2024U      /* the dots of the largest box front */
#define SH_NO_GAME 0xffffffffU
#define SH_STRIPS 2400U
#define SH_SPOTS 40U
#define SH_SOLIDS 24U
#define SH_BAYS 72U
#define SH_BAY 1.6f          /* one run of shelves */
#define SH_FIRST_Z 5.0f      /* where the shelves begin */

/* What stands in the room besides the shelves. */
enum {
    SH_AT_CONSOLE, SH_AT_NEW, SH_AT_COUNTER, SH_AT_LISTEN, SH_AT_READ, SH_AT_WATCH,
    SH_AT_CREATE, SH_AT_TOOLS, SH_AT_SEARCH, SH_AT_DOOR, SH_AT_STAND, SH_KINDS
};

struct sh_library {
    u32 consoles;
    struct { const char *name; u32 first, games; } console[SH_CONSOLES];
    const char *(*title)(u32 game);
    u32 corners;             /* bit (1 << SH_AT_...) for each that is there */
    u32 stands;              /* rows of Home with no corner of their own */
    const char *stand[4];
    const char *label[SH_KINDS];
};

/* A place to stand: where the feet go, where the eyes look. */
struct sh_spot { float x, z, yaw, tx, ty, tz; u8 kind, arg; };
static struct sh_spot sh_spot[SH_SPOTS];
static u32 sh_spots;
static struct { float x0, z0, x1, z1; } sh_solid[SH_SOLIDS];
static u32 sh_solids;
static float sh_deep;

/* The fronts of the boxes near the player, made as they are come to; the one
 * not seen for longest gives its place up. art: 0 the caller may still have a
 * picture for it, 1 it has been asked. */
static struct sh_front_of { struct px_tex tex; u32 game, used; u8 console, art; } sh_cache[SH_CACHE];
static u16 sh_bucket[1024];
static u32 sh_frame_count;

static struct px_quad sh_quad[SH_QUADS];
static u32 sh_quads;
/* What a face stands for: 0 always drawn, 1 only from near by, 2 the same
 * things as one flat strip, only from further off. */
static u8 sh_range[SH_QUADS];
static u8 sh_ranging;
static float sh_range_x[SH_QUADS], sh_range_z[SH_QUADS];
static float sh_from_x, sh_from_z;
/* A box on a shelf: which game, and of which console (SH_NO_GAME: no box). */
static u32 sh_box_game[SH_QUADS];
static u8 sh_box_console[SH_QUADS];
static const struct sh_library *sh_lib;
#define SH_FAR 4.2f

/* ---- the boxes the consoles' games came in ---- */

/* Meters wide, high and deep (the releases sold in the USA), the case's own
 * color, and the dots its front gets. */
struct sh_shape { float w, h, d; u32 tone; u8 tw, th; };
static const struct sh_shape sh_shapes[] = {
    {0.130f, 0.180f, 0.015f, 0x262a34, 32, 44}, /* a disc case */
    {0.178f, 0.127f, 0.032f, 0x7a7470, 44, 32}, /* wide cardboard */
    {0.127f, 0.178f, 0.022f, 0x2c2e36, 32, 44}, /* upright cardboard */
    {0.127f, 0.127f, 0.023f, 0x8a847c, 36, 36}, /* square cardboard */
    {0.130f, 0.180f, 0.030f, 0x17171c, 32, 44}, /* a clamshell */
    {0.142f, 0.125f, 0.010f, 0x3c424c, 40, 36}, /* a jewel case */
    {0.137f, 0.124f, 0.015f, 0x2a2c30, 40, 36}, /* a small card case */
    {0.104f, 0.172f, 0.015f, 0x6a6e78, 28, 46}, /* a narrow disc case */
    {0.130f, 0.190f, 0.006f, 0xb8a888, 32, 46}, /* an arcade flyer */
};

static int sh_named(const char *name, const char *part) {
    for (; *name; name++) {
        u32 n = 0U;
        while (part[n]) {
            char c = name[n];
            if (c >= 'a' && c <= 'z') c = (char)(c - 32);
            if (c != part[n]) break;
            n++;
        }
        if (!part[n]) return 1;
    }
    return 0;
}

static u32 sh_shape_of(const char *console) {
    static const struct { const char *part; u8 shape; } known[] = {
        {"SNES", 1}, {"SUPER", 1}, {"SFC", 1}, {"N64", 1}, {"NINTENDO 64", 1},
        {"ADVANCE", 3}, {"GBA", 3}, {"GBC", 3}, {"GAME BOY", 3}, {"GB", 3},
        {"DREAMCAST", 5}, {"PSP", 7}, {"PLAYSTATION", 5}, {"PSX", 5}, {"PS1", 5},
        {"SEGA CD", 5}, {"PC ENGINE CD", 5}, {"MEGA", 4}, {"GENESIS", 4}, {"MASTER", 4}, {"GAME GEAR", 4},
        {"32X", 4}, {"NDS", 6}, {"DS", 6}, {"ARCADE", 8}, {"MAME", 8}, {"FBNEO", 8}, {"NEO", 8},
        {"NES", 2}, {"FAMI", 2},
    };
    for (u32 i = 0U; i < sizeof(known) / sizeof(known[0]); i++)
        if (sh_named(console, known[i].part)) return known[i].shape;
    return 0U;
}

/* Square roots while the room is built: no maths library in the menu. */
static float sh_sqrt(float v) {
    union { float f; u32 u; } g = {v};
    if (v <= 0.0f) return 0.0f;
    g.u = 0x1fbd1df5U + (g.u >> 1);
    for (int i = 0; i < 3; i++) g.f = 0.5f * (g.f + v / g.f);
    return g.f;
}

/* ---- textures ---- */

#define SH_TEXELS (5U << 18)
static u32 sh_texels[SH_TEXELS];
static u32 sh_used;

static struct px_tex sh_new(u32 w, u32 h) {
    struct px_tex t = {sh_texels + sh_used, (u16)w, (u16)h};
    if (sh_used + w * h > SH_TEXELS) t.px = sh_texels;
    else sh_used += w * h;
    return t;
}
static u32 sh_noise(u32 x, u32 y) {
    u32 n = x * 374761393U + y * 668265263U;
    n = (n ^ (n >> 13)) * 1274126177U;
    return n >> 24;
}
static u32 sh_shade(u32 tone, int by) {
    int r = (int)(tone >> 16 & 255U) + by, g = (int)(tone >> 8 & 255U) + by, b = (int)(tone & 255U) + by;
    r = r < 0 ? 0 : r > 255 ? 255 : r;
    g = g < 0 ? 0 : g > 255 ? 255 : g;
    b = b < 0 ? 0 : b > 255 ? 255 : b;
    return (u32)(r << 16 | g << 8 | b);
}
static void sh_fill(const struct px_tex *t, int x, int y, int w, int h, u32 tone) {
    for (int j = y; j < y + h; j++)
        for (int i = x; i < x + w; i++)
            if (i >= 0 && j >= 0 && i < t->w && j < t->h) t->px[j * t->w + i] = tone;
}
static struct px_tex sh_grain(u32 w, u32 h, u32 tone, int strength) {
    struct px_tex t = sh_new(w, h);
    for (u32 y = 0U; y < h; y++)
        for (u32 x = 0U; x < w; x++)
            t.px[y * w + x] = sh_shade(tone, ((int)sh_noise(x, y) - 128) * strength / 128);
    return t;
}
static u32 sh_length(const char *s) { u32 n = 0U; while (s[n]) n++; return n; }
/* A sign: words in the middle of a board. */
static struct px_tex sh_sign(u32 w, u32 h, const char *text, u32 ground, u32 ink, int size) {
    struct px_tex t = sh_new(w, h);
    sh_fill(&t, 0, 0, (int)w, (int)h, ground);
    sh_fill(&t, 1, 1, (int)w - 2, 1, ink);
    sh_fill(&t, 1, (int)h - 2, (int)w - 2, 1, ink);
    px_write(t.px, (int)w, (int)h, ((int)w - (int)sh_length(text) * 6 * size + size) / 2,
             ((int)h - 7 * size) / 2, text, ink, size);
    return t;
}

static struct px_tex sh_white, sh_carpet, sh_wall, sh_slat, sh_ceiling, sh_lamp, sh_board, sh_wood,
    sh_dark, sh_metal, sh_door, sh_night, sh_screen, sh_crt, sh_poster[3], sh_brand, sh_cover[24], sh_spines[4];

static struct px_tex sh_make_cover(u32 i) {
    static const u32 sky[8] = {0x1c3f8a, 0x8a1c2c, 0x14604a, 0x4a1c6e, 0xc06014, 0x101828, 0x2a78a8, 0x6a5418};
    static const u32 ink[8] = {0xf0d040, 0xf0f0f0, 0x60e0a0, 0xff80c0, 0x302018, 0x40d0f0, 0xf8f0d0, 0xe85030};
    struct px_tex t = sh_new(32, 64);
    u32 a = sky[i % 8U], b = ink[(i * 3U + i / 8U) % 8U], kind = (i + i / 8U) % 4U;
    for (int y = 0; y < 64; y++) sh_fill(&t, 0, y, 32, 1, sh_shade(a, 50 - y * 3 / 2));
    for (int x = 0; x < 32; x++) {
        int ridge = 34 + (x < 14 ? 14 - x : x - 14) + (int)(sh_noise((u32)x / 3U + i * 11U, 9) % 6U);
        int hill = 50 + (int)(sh_noise((u32)x / 5U + i * 17U, 4) % 7U);
        if (kind == 0U) sh_fill(&t, x, ridge - 6, 1, 64, sh_shade(a, -30));
        if (kind == 1U) /* towers */
            sh_fill(&t, x, 24 + (int)(sh_noise((u32)x / 4U + i, 6) % 20U), 1, 64, sh_shade(a, x % 4 == 0 ? -20 : -55));
        if (kind == 2U) sh_fill(&t, x, 46 - x / 2, 1, 5, b), sh_fill(&t, x, 54 - x / 2, 1, 3, sh_shade(b, -60));
        sh_fill(&t, x, hill, 1, 64 - hill, sh_shade(a, -65));
    }
    if (kind == 3U) /* a planet and stars */
        for (int y = -10; y <= 10; y++)
            for (int x = -14; x <= 14; x++) {
                if (x * x + y * y <= 81) sh_fill(&t, 16 + x, 34 + y, 1, 1, sh_shade(b, -x * 6 - y * 4));
                else if (x * x + 9 * y * y <= 196) sh_fill(&t, 16 + x, 34 + y, 1, 1, 0xd0c8b0);
            }
    for (u32 k = 0U; k < 12U; k++)
        sh_fill(&t, (int)(sh_noise(i, k) % 30U), 20 + (int)(sh_noise(i, k + 20U) % 20U), 1, 1, 0xf0f0f0);
    sh_fill(&t, 0, 0, 32, 7, 0xb8bcc4);
    sh_fill(&t, 2, 2, 14, 3, sh_shade(a, -20));
    sh_fill(&t, 3, 10, 26, 7, b);
    for (int x = 5; x < 27; x += 3) sh_fill(&t, x, 12, 2, 3, sh_shade(a, -40));
    sh_fill(&t, 7, 19, 18, 2, 0xf4f4f4);
    sh_fill(&t, 0, 0, 1, 64, 0x20222a);
    sh_fill(&t, 31, 0, 1, 64, 0x20222a);
    return t;
}


/* The colors a game's plain box has: its case's, and a band of its own. */
static u32 sh_tone_of(u32 game, u32 shape) {
    return sh_shade(sh_shapes[shape].tone, (int)((game * 2654435761U) >> 24) % 30 - 14);
}
static u32 sh_band_of(u32 game) {
    static const u32 band[6] = {0xc8383c, 0x2f70c8, 0x2f9a58, 0xd08020, 0x7a50b8, 0x20989a};
    return band[((game * 2654435761U) >> 8) % 6U];
}

/* A box with no art: the case's color and the title as large as it fits. */
static void sh_plain(const struct px_tex *t, u32 game, const char *title, u32 shape) {
    u32 w = t->w, h = t->h;
    sh_fill(t, 0, 0, (int)w, (int)h, sh_tone_of(game, shape));
    sh_fill(t, 0, 0, (int)w, 5, sh_band_of(game));
    sh_fill(t, 0, (int)h - 4, (int)w, 4, sh_band_of(game));
    u32 room = (w - 2U) / 6U, lines = (h - 12U) / 9U, count = 0U;
    for (u32 pass = 0U; pass < 2U; pass++) { /* count the lines, then write them in the middle */
        const char *rest = title;
        u32 y = (h - count * 9U) / 2U, line = 0U;
        for (; line < lines && rest && *rest; line++, y += 9U) {
            char words[12];
            u32 n = 0U, cut = 0U;
            while (*rest == ' ') rest++;
            while (rest[n] && n < room && n < 11U) {
                n++;
                if (!rest[n] || rest[n] == ' ') cut = n;
            }
            if (!cut) cut = n;
            for (n = 0U; n < cut; n++) words[n] = rest[n] >= 'a' && rest[n] <= 'z' ? (char)(rest[n] - 32) : rest[n];
            words[cut] = 0;
            if (pass) px_write(t->px, (int)w, (int)h, (int)(w - cut * 6U + 1U) / 2, (int)y, words, 0xf4f4ec, 1);
            rest += cut;
        }
        count = line;
    }
}

/* The front of one game's box. */
static struct sh_front_of *sh_front_for(u32 game, u32 console) {
    u32 bucket = (game ^ console << 7) & 1023U, at = sh_bucket[bucket], shape = 1U;
    if (at < SH_CACHE && sh_cache[at].game == game && sh_cache[at].console == console) {
        sh_cache[at].used = sh_frame_count;
        return &sh_cache[at];
    }
    u32 oldest = 0U;
    for (u32 i = 0U; i < SH_CACHE; i++) {
        if (sh_cache[i].game == game && sh_cache[i].console == console) {
            sh_bucket[bucket] = (u16)i, sh_cache[i].used = sh_frame_count;
            return &sh_cache[i];
        }
        if (sh_cache[i].used < sh_cache[oldest].used) oldest = i;
    }
    /* every one of them in this very picture: the rest stay plain cards, so
     * that no box takes another's place while both are looked at */
    if (sh_cache[oldest].used == sh_frame_count) return 0;
    struct sh_front_of *f = &sh_cache[oldest];
    f->game = game, f->console = (u8)console, f->used = sh_frame_count, f->art = 0U;
    shape = sh_lib->consoles ? sh_shape_of(sh_lib->console[console].name) : console % 3U + 1U;
    f->tex.w = sh_shapes[shape].tw, f->tex.h = sh_shapes[shape].th;
    if (sh_lib->consoles) sh_plain(&f->tex, game, sh_lib->title(game), shape);
    else { /* no library yet: a shop's own stock */
        const struct px_tex *from = &sh_cover[game % 24U];
        for (int y = 0; y < f->tex.h; y++)
            for (int x = 0; x < f->tex.w; x++)
                f->tex.px[y * f->tex.w + x] = from->px[y * from->h / f->tex.h * from->w + x * from->w / f->tex.w];
        f->art = 1U;
    }
    sh_bucket[bucket] = (u16)oldest;
    return f;
}

/* Boxes side by side as one strip, for further off: their colors and bands. */
#define SH_STRIP_PITCH 10
static struct px_tex sh_strip[SH_STRIPS];
static u32 sh_strips;

static void sh_textures(void) {
    sh_white = sh_grain(8, 8, 0xffffff, 0);
    sh_carpet = sh_grain(32, 32, 0x2c2f44, 14);
    for (u32 i = 0U; i < 40U; i++) sh_carpet.px[sh_noise(i, 1) % 32U * 32U + sh_noise(i, 2) % 32U] = i & 1U ? 0x6a4a58 : 0x3f6068;
    sh_wall = sh_grain(32, 32, 0x8c8a86, 7);
    sh_slat = sh_grain(32, 32, 0x6c6e76, 6);
    for (int y = 0; y < 32; y += 8) sh_fill(&sh_slat, 0, y, 32, 1, 0x34363c), sh_fill(&sh_slat, 0, y + 1, 32, 1, 0x9a9ca4);
    sh_ceiling = sh_grain(32, 32, 0x84847c, 10);
    sh_fill(&sh_ceiling, 0, 0, 32, 1, 0x50504a);
    sh_fill(&sh_ceiling, 0, 0, 1, 32, 0x50504a);
    sh_lamp = sh_grain(16, 16, 0xf8f8ee, 4);
    sh_fill(&sh_lamp, 0, 0, 16, 1, 0x707068);
    sh_fill(&sh_lamp, 7, 0, 2, 16, 0xc8c8c0);
    sh_board = sh_grain(16, 16, 0xb4b6bc, 5);
    sh_wood = sh_grain(32, 32, 0x7a5230, 9);
    for (int y = 0; y < 32; y += 5) sh_fill(&sh_wood, 0, y, 32, 1, 0x5a3a20);
    sh_dark = sh_grain(16, 16, 0x24252c, 5);
    sh_metal = sh_grain(16, 16, 0x585c66, 7);
    sh_door = sh_grain(16, 16, 0x8890a0, 4);
    sh_night = sh_grain(32, 32, 0x141c38, 3);
    sh_fill(&sh_night, 3, 20, 6, 12, 0x0a0c18), sh_fill(&sh_night, 14, 14, 9, 18, 0x0c0f1c);
    for (u32 i = 0U; i < 18U; i++) sh_fill(&sh_night, 14 + (int)(sh_noise(i, 30) % 8U), 15 + (int)(sh_noise(i, 31) % 15U), 1, 1, 0xf0c860);
    sh_screen = sh_new(64, 48);
    for (int y = 0; y < 48; y++) sh_fill(&sh_screen, 0, y, 64, 1, y < 30 ? sh_shade(0x3060c0, y * 3) : 0x208048);
    sh_fill(&sh_screen, 26, 20, 8, 12, 0xf0a030), sh_fill(&sh_screen, 40, 26, 14, 4, 0x804820), sh_fill(&sh_screen, 8, 8, 12, 4, 0xf8f8f8);
    sh_fill(&sh_screen, 2, 2, 3, 3, 0xf04040), sh_fill(&sh_screen, 7, 2, 3, 3, 0xf04040);
    sh_crt = sh_sign(48, 32, "OPEN", 0x0c2014, 0x50f080, 1);
    static const char *const poster[3][2] = {{"TRADE", "IN"}, {"SAVE", "OFTEN"}, {"MIDNIGHT", "LAUNCH"}};
    static const u32 poster_ground[3] = {0xd8a020, 0x2050a0, 0x901830};
    for (u32 i = 0U; i < 3U; i++) {
        sh_poster[i] = sh_new(56, 80);
        sh_fill(&sh_poster[i], 0, 0, 56, 80, poster_ground[i]);
        sh_fill(&sh_poster[i], 6, 8, 44, 40, sh_shade(poster_ground[i], -50));
        for (int k = 0; k < 18; k++) sh_fill(&sh_poster[i], 28 - k, 14 + k, 2 * k + 1, 1, sh_shade(poster_ground[i], 90 - k * 3));
        px_write(sh_poster[i].px, 56, 80, (56 - (int)sh_length(poster[i][0]) * 6 + 1) / 2, 54, poster[i][0], 0xf8f8f0, 1);
        px_write(sh_poster[i].px, 56, 80, (56 - (int)sh_length(poster[i][1]) * 6 + 1) / 2, 66, poster[i][1], 0xf8f8f0, 1);
    }
    sh_brand = sh_sign(72, 12, "PIPIT GAMES", 0x102838, 0xffd048, 1);
    for (u32 i = 0U; i < 24U; i++) sh_cover[i] = sh_make_cover(i);
    static const u32 spine[4] = {0x9098a8, 0x282c38, 0x1c4890, 0x8c2028};
    for (u32 k = 0U; k < 4U; k++) { /* a run of 32 spines, each two texels */
        sh_spines[k] = sh_new(64, 32);
        for (u32 i = 0U; i < 32U; i++) {
            u32 tone = sh_noise(i, k + 40U) < 170U ? spine[k] : sh_cover[sh_noise(i, k) % 24U].px[20 * 32 + 16];
            sh_fill(&sh_spines[k], (int)i * 2, 0, 2, 32, tone);
            sh_fill(&sh_spines[k], (int)i * 2 + 1, 0, 1, 32, sh_shade(tone, -34));
            sh_fill(&sh_spines[k], (int)i * 2, 4, 1, 3, 0xe8e8e8);
            sh_fill(&sh_spines[k], (int)i * 2, 10 + (int)(sh_noise(i, k + 9U) % 5U), 1, 10, sh_shade(tone, 90));
        }
    }
}

/* ---- light ---- */

struct sh_v { float x, y, z; };

/* What a corner gets: a little from everywhere, and more the nearer a lamp is
 * and the more the face is turned to it. Lamps hang in rows of three. */
static float sh_light(struct sh_v p, struct sh_v n) {
    float light = 118.0f;
    int near_row = px_floor((p.z - 2.2f) / 3.8f + 0.5f);
    for (int row = near_row - 1; row <= near_row + 1; row++) {
        float z = 2.2f + (float)row * 3.8f;
        if (row < 0 || z > sh_deep) continue;
        for (int col = -1; col <= 1; col++) {
            float dx = (float)col * 3.0f - p.x, dy = 3.0f - p.y, dz = z - p.z;
            float dot = dx * n.x + dy * n.y + dz * n.z;
            /* The distance is positive: a lamp behind this face cannot
             * contribute, so leave its square root out. */
            if (dot <= 0.0f) continue;
            float far2 = dx * dx + dy * dy + dz * dz, far = sh_sqrt(far2) + 0.001f;
            float toward = dot / far;
            if (toward > 0.0f) light += 190.0f * (0.35f + 0.65f * toward) / (1.0f + far2 * 0.55f);
        }
    }
    return light > 330.0f ? 330.0f : light;
}
/* ---- faces ---- */

static struct sh_v sh_at(struct sh_v o, struct sh_v across, struct sh_v up, float a, float b) {
    struct sh_v p = {o.x + across.x * a + up.x * b, o.y + across.y * a + up.y * b, o.z + across.z * a + up.z * b};
    return p;
}

/* A flat face from its bottom left corner, "across" to the right and "up" as
 * its front is seen, cut into pieces of about "piece" meters so that light and
 * texture hold up. reps: how often the texture is laid across and up.
 * glow: not 0 for a face that makes its own light. */
static void sh_face(struct sh_v o, struct sh_v across, struct sh_v up, const struct px_tex *tex,
                    float reps_x, float reps_y, float piece, float glow) {
    float w = sh_sqrt(across.x * across.x + across.y * across.y + across.z * across.z);
    float h = sh_sqrt(up.x * up.x + up.y * up.y + up.z * up.z);
    struct sh_v n = {(up.y * across.z - up.z * across.y) / (w * h), (up.z * across.x - up.x * across.z) / (w * h),
                     (up.x * across.y - up.y * across.x) / (w * h)};
    int nx = px_ceil(w / piece), ny = px_ceil(h / piece);
    if (nx < 1) nx = 1;
    if (ny < 1) ny = 1;
    for (int j = 0; j < ny; j++)
        for (int i = 0; i < nx; i++) {
            if (sh_quads >= SH_QUADS) return;
            struct px_quad *q = &sh_quad[sh_quads++];
            q->tex = tex;
            sh_range[sh_quads - 1U] = sh_ranging;
            sh_box_game[sh_quads - 1U] = SH_NO_GAME;
            sh_range_x[sh_quads - 1U] = sh_from_x, sh_range_z[sh_quads - 1U] = sh_from_z;
            for (u32 k = 0U; k < 4U; k++) {
                float a = (float)(i + (k == 1U || k == 2U)) / (float)nx;
                float b = (float)(j + (k >= 2U)) / (float)ny;
                struct sh_v p = sh_at(o, across, up, a, b);
                q->p[k].x = p.x, q->p[k].y = p.y, q->p[k].z = p.z;
                q->p[k].u = a * reps_x * (float)tex->w;
                q->p[k].v = (1.0f - b) * reps_y * (float)tex->h;
                q->p[k].light = glow != 0.0f ? glow : sh_light(p, n);
                /* keep the far edge inside the texture */
                if (k == 1U || k == 2U) q->p[k].u -= 0.02f;
                if (k < 2U) q->p[k].v -= 0.02f;
            }
        }
}

#define SH_P(x, y, z) ((struct sh_v){(x), (y), (z)})

/* A block from (x0,y0,z0) to (x1,y1,z1): its four sides and its top. */
static void sh_block(float x0, float y0, float z0, float x1, float y1, float z1, const struct px_tex *tex, float piece) {
    float w = x1 - x0, h = y1 - y0, d = z1 - z0;
    sh_face(SH_P(x0, y0, z0), SH_P(w, 0, 0), SH_P(0, h, 0), tex, w, h, piece, 0);
    sh_face(SH_P(x1, y0, z1), SH_P(-w, 0, 0), SH_P(0, h, 0), tex, w, h, piece, 0);
    sh_face(SH_P(x0, y0, z1), SH_P(0, 0, -d), SH_P(0, h, 0), tex, d, h, piece, 0);
    sh_face(SH_P(x1, y0, z0), SH_P(0, 0, d), SH_P(0, h, 0), tex, d, h, piece, 0);
    sh_face(SH_P(x0, y1, z0), SH_P(w, 0, 0), SH_P(0, 0, d), tex, w, d, piece, 0);
}

/* Signs: a colored board in the room, its words laid on at the end. */
static u8 sh_quiet; /* lights off: the signs' words are not read */
struct sh_word { float x, y, z; const char *text; u32 tone; };
static struct sh_word sh_word[SH_SPOTS + 8U];
static u32 sh_words;

static void sh_board_sign(struct sh_v o, struct sh_v across, float h, u32 ground, const char *text, u32 ink) {
    struct px_tex t = sh_grain(8, 8, ground, 4);
    static struct px_tex kept[SH_SPOTS + 8U];
    if (sh_words >= SH_SPOTS + 8U) return;
    kept[sh_words] = t;
    sh_face(o, across, SH_P(0, h, 0), &kept[sh_words], 1, 1, 0.4f, 240);
    struct sh_word *w = &sh_word[sh_words++];
    w->x = o.x + across.x / 2, w->y = o.y + h / 2, w->z = o.z + across.z / 2, w->text = text, w->tone = ink;
}

/* A hanging sign, readable from the front (-z). */
static void sh_hang(float x, float y, float z, float w, float h, u32 ground, const char *text) {
    sh_board_sign(SH_P(x - w / 2, y, z), SH_P(w, 0, 0), h, ground, text, 0xf4f4e8);
    for (int side = -1; side <= 1; side += 2)
        sh_face(SH_P(x + (float)side * w * 0.4f - 0.006f, y + h, z), SH_P(0.012f, 0, 0), SH_P(0, SH_TALL - y - h, 0), &sh_dark, 1, 1, 4.0f, 0);
}


/* ---- shelves of games ---- */

/* How many boxes of a shape one run of shelves shows. */
static u32 sh_rows(const struct sh_shape *s) {
    u32 rows = (u32)((2.02f - 0.16f) / (s->h + 0.085f));
    return rows > 9U ? 9U : rows;
}
static u32 sh_columns(const struct sh_shape *s) { return (u32)((SH_BAY - 0.04f) / (s->w + 0.018f)); }

struct sh_hand { u32 console, next, games, first, shape; };

/* A shelving run seen from one side: "o" is its bottom left corner on the
 * floor, "along" runs to the right, "out" points at the person looking. */
static void sh_shelves(struct sh_v o, struct sh_v along, struct sh_v out, struct sh_hand *hand) {
    const struct sh_shape *shape = &sh_shapes[hand->shape];
    float len = sh_sqrt(along.x * along.x + along.z * along.z);
    struct sh_v r = {along.x / len, 0, along.z / len};
    u32 columns = (u32)((len - 0.04f) / (shape->w + 0.018f)), rows = sh_rows(shape);
    float pitch = len / (float)columns, step = shape->h + 0.085f;
    for (u32 row = 0U; row < rows; row++) {
        /* from the top down: the first games are at the eyes */
        float y = 0.16f + step * (float)(rows - 1U - row);
        struct sh_v lip = {o.x + out.x * 0.14f, y - 0.025f, o.z + out.z * 0.14f};
        sh_face(lip, along, SH_P(0, 0.025f, 0), &sh_board, len, 1, 0.45f, 0);
        if (y > 1.55f) sh_face(lip, SH_P(out.x * -0.14f, 0, out.z * -0.14f), along, &sh_metal, 1, len, 0.45f, 0);
        else sh_face(SH_P(o.x, y, o.z), along, SH_P(out.x * 0.14f, 0, out.z * 0.14f), &sh_board, len, 1, 0.45f, 0);
        for (u32 column = 0U; column < columns; column += 4U) {
            u32 run = columns - column < 4U ? columns - column : 4U;
            float from = (float)column * pitch;
            struct px_tex strip = sh_new(run * SH_STRIP_PITCH, 4U);
            struct px_tex *kept = &sh_strip[sh_strips < SH_STRIPS ? sh_strips++ : 0U];
            *kept = strip;
            sh_fill(kept, 0, 0, strip.w, 4, 0xff000000U);
            sh_from_x = o.x + r.x * (from + pitch * 2.0f), sh_from_z = o.z + r.z * (from + pitch * 2.0f);
            sh_ranging = 1U;
            for (u32 k = 0U; k < run; k++) {
                u32 n = hand->games ? hand->next % hand->games : hand->next * 7U + hand->console * 5U;
                u32 game = hand->games ? hand->first + n : n;
                float a = from + (float)k * pitch + (pitch - shape->w) * 0.5f;
                struct sh_v c = {o.x + r.x * a + out.x * 0.09f, y, o.z + r.z * a + out.z * 0.09f};
                u32 at = sh_quads;
                sh_face(c, SH_P(r.x * shape->w, 0, r.z * shape->w), SH_P(out.x * -0.025f, shape->h, out.z * -0.025f),
                        &sh_cover[0], 1, 1, 1.0f, 0);
                if (sh_quads > at) {
                    sh_box_game[at] = game, sh_box_console[at] = (u8)hand->console;
                    /* the front's own dots are not known yet: corners as
                     * shares of it, made dots when it is drawn */
                    for (u32 v = 0U; v < 4U; v++)
                        sh_quad[at].p[v].u = v == 1U || v == 2U ? 1.0f : 0.0f, sh_quad[at].p[v].v = v < 2U ? 1.0f : 0.0f;
                }
                u32 tone = hand->games ? sh_tone_of(game, hand->shape) : sh_cover[game % 24U].px[20 * 32 + 16];
                sh_fill(kept, (int)k * SH_STRIP_PITCH, 0, SH_STRIP_PITCH - 1, 4, tone);
                sh_fill(kept, (int)k * SH_STRIP_PITCH, 0, SH_STRIP_PITCH - 1, 1, sh_band_of(game));
                sh_fill(kept, (int)k * SH_STRIP_PITCH + 2, 2, SH_STRIP_PITCH - 5, 1, sh_shade(tone, 80));
                hand->next++;
            }
            sh_ranging = 2U;
            struct sh_v c = {o.x + r.x * from + out.x * 0.09f, y, o.z + r.z * from + out.z * 0.09f};
            sh_face(c, SH_P(r.x * pitch * (float)run, 0, r.z * pitch * (float)run),
                    SH_P(out.x * -0.025f, shape->h, out.z * -0.025f), kept, 1, 1, 1.0f, 0);
            sh_ranging = 0U;
        }
    }
}

static void sh_stand_at(u8 kind, u8 arg, float x, float z, float tx, float ty, float tz) {
    if (sh_spots >= SH_SPOTS) return;
    struct sh_spot *s = &sh_spot[sh_spots++];
    float dx = tx - x, dz = tz - z;
    /* the angle from straight ahead, by halves: no maths library */
    float yaw = 0.0f;
    for (float step = 1.6f; step > 0.01f; step *= 0.5f) {
        float side = dx * px_sin(yaw + 1.5707963f) - dz * px_sin(yaw);
        float ahead = dx * px_sin(yaw) + dz * px_sin(yaw + 1.5707963f);
        yaw += (ahead < 0.0f ? (side < 0.0f ? -2.0f : 2.0f) : side < 0.0f ? -1.0f : 1.0f) * step;
    }
    s->kind = kind, s->arg = arg, s->x = x, s->z = z, s->yaw = yaw;
    s->tx = tx, s->ty = ty, s->tz = tz;
}

static void sh_wall_of(float x0, float z0, float x1, float z1) {
    if (sh_solids >= SH_SOLIDS) return;
    sh_solid[sh_solids].x0 = x0, sh_solid[sh_solids].z0 = z0;
    sh_solid[sh_solids].x1 = x1, sh_solid[sh_solids].z1 = z1;
    sh_solids++;
}

/* The six places a run of shelves can be, row by row into the room. */
static const struct { float x, way; } sh_column[6] = {
    {-1.37f, 1.0f}, {1.37f, -1.0f}, {-4.46f, 1.0f}, {4.46f, -1.0f}, {-1.83f, -1.0f}, {1.83f, 1.0f},
};

/* The consoles' shelves, and the depth of the room they need. */
static void sh_stock(const struct sh_library *lib) {
    u32 need[SH_CONSOLES], total = 0U, n = lib->consoles;
    for (u32 i = 0U; i < n; i++) {
        const struct sh_shape *shape = &sh_shapes[sh_shape_of(lib->console[i].name)];
        u32 bay = sh_rows(shape) * sh_columns(shape);
        need[i] = (lib->console[i].games + bay - 1U) / bay;
        if (!need[i]) need[i] = 1U;
        total += need[i];
    }
    /* More than the room holds: the longest runs give up a bay in turn. The
     * games left off the shelves are still all in that console's list. */
    for (; total > SH_BAYS; total--) {
        u32 most = 0U;
        for (u32 i = 1U; i < n; i++)
            if (need[i] > need[most]) most = i;
        need[most]--;
    }
    u32 rows = (total + 5U) / 6U;
    if (rows < 3U) rows = 3U;
    if (rows > 12U) rows = 12U;
    sh_deep = SH_FIRST_Z + (float)rows * SH_BAY + 1.6f;

    struct sh_hand hand[SH_CONSOLES];
    for (u32 i = 0U; i < n; i++) {
        hand[i].console = i, hand[i].next = 0U, hand[i].games = lib->console[i].games;
        hand[i].first = lib->console[i].first;
        hand[i].shape = sh_shape_of(lib->console[i].name);
    }
    struct sh_hand stock = {0U, 0U, 0U, 0U, 1U};
    static const u32 sign_tone[8] = {0x283848, 0x182850, 0x483060, 0x801830, 0x403088, 0x10483c, 0x704018, 0x285068};
    u32 console = 0U, left = n ? need[0] : 0U, again = 0U;
    for (u32 column = 0U; column < 6U; column++)
        for (u32 row = 0U; row < rows; row++) {
            struct sh_hand *h = &stock;
            int first = 0;
            if (n) {
                if (console < n) {
                    h = &hand[console];
                    first = left == need[console];
                    if (!--left && ++console < n) left = need[console];
                } else { /* room to spare: more of the same, no shelf stays empty */
                    h = &hand[again % n];
                    again++;
                }
            } else {
                stock.console = column;
                stock.shape = column % 3U + 1U;
            }
            float x = sh_column[column].x, way = sh_column[column].way;
            float z = SH_FIRST_Z + (float)row * SH_BAY;
            struct sh_v o = {x, 0, way > 0 ? z : z + SH_BAY};
            struct sh_v along = {0, 0, way > 0 ? SH_BAY : -SH_BAY};
            sh_shelves(o, along, SH_P(way, 0, 0), h);
            if (first) {
                u32 who = h->console;
                const char *name = lib->console[who].name;
                float wide = 0.2f + 0.085f * (float)sh_length(name);
                if (wide > 1.5f) wide = 1.5f;
                float at = z + SH_BAY * 0.5f;
                if (x < -4.0f || x > 4.0f)
                    sh_board_sign(SH_P(x + way * 0.02f, 2.25f, at - way * wide * 0.5f), SH_P(0, 0, way * wide), 0.24f,
                                  sign_tone[who % 8U], name, 0xf4f4e8);
                else
                    sh_hang(x - way * 0.23f, 2.3f, z + 0.3f, wide, 0.24f, sign_tone[who % 8U], name);
                sh_stand_at(SH_AT_CONSOLE, (u8)who, x + way * 1.35f, z + 0.1f, x, 1.2f, z + SH_BAY * 0.55f);
            }
        }
    /* the two free-standing runs: their backs, bases and ends */
    float z1 = SH_FIRST_Z + (float)rows * SH_BAY;
    for (int side = -1; side <= 1; side += 2) {
        float x = (float)side * 1.6f;
        sh_block(x - 0.04f, 0, SH_FIRST_Z, x + 0.04f, 2.05f, z1, &sh_slat, 0.4f);
        sh_block(x - 0.33f, 0, SH_FIRST_Z, x + 0.33f, 0.12f, z1, &sh_dark, 0.8f);
        sh_block(x - 0.33f, 0, SH_FIRST_Z - 0.08f, x + 0.33f, 2.05f, SH_FIRST_Z, &sh_slat, 0.4f);
        struct sh_hand end = stock;
        u32 who = n ? (side < 0 ? 0U : n > 1U ? 1U : 0U) : (u32)(side + 2);
        if (n) end = hand[who], end.next = 0U;
        else end.console = who;
        sh_shelves(SH_P(x - 0.31f, 0, SH_FIRST_Z - 0.09f), SH_P(0.62f, 0, 0), SH_P(0, 0, -1), &end);
        sh_wall_of(x - 0.36f, SH_FIRST_Z - 0.25f, x + 0.36f, z1 + 0.1f);
    }
}

/* ---- the rest of the shop: a corner for each part of the menu ---- */

static void sh_corners(const struct sh_library *lib) {
    u32 has = lib->corners;
    float deep = sh_deep;
#define SH_HAS(kind) (has >> (kind) & 1U)
    if (SH_HAS(SH_AT_NEW)) { /* the new arrivals table, ahead and left */
        sh_block(-2.0f, 0.0f, 3.3f, -1.9f, 0.72f, 3.4f, &sh_metal, 1);
        sh_block(-0.9f, 0.0f, 3.3f, -0.8f, 0.72f, 3.4f, &sh_metal, 1);
        sh_block(-2.1f, 0.72f, 3.2f, -0.7f, 0.8f, 4.0f, &sh_wood, 0.5f);
        for (u32 i = 0U; i < 6U; i++) {
            float x = -1.97f + (float)i * 0.21f;
            sh_block(x, 0.8f, 3.65f, x + 0.135f, 0.8f + 0.016f * (float)(2U + sh_noise(i, 51) % 4U), 3.84f, &sh_dark, 1);
            sh_face(SH_P(x, 0.8f, 3.42f), SH_P(0.135f, 0, 0), SH_P(0, 0.175f, 0.075f), &sh_cover[i * 3U], 1, 1, 1, 0);
        }
        sh_board_sign(SH_P(-1.85f, 0.52f, 3.19f), SH_P(0.9f, 0, 0), 0.18f, 0x905010, lib->label[SH_AT_NEW], 0xfff0c0);
        sh_stand_at(SH_AT_NEW, 0, -1.4f, 1.9f, -1.4f, 0.85f, 3.5f);
        sh_wall_of(-2.2f, 3.1f, -0.6f, 4.1f);
    }
    if (SH_HAS(SH_AT_COUNTER)) { /* the counter and its till, right */
        sh_block(1.7f, 0, 2.9f, 2.2f, 1.02f, 4.4f, &sh_wood, 0.6f);
        sh_block(1.65f, 1.02f, 2.85f, 2.25f, 1.07f, 4.45f, &sh_dark, 0.6f);
        sh_block(2.2f, 0, 3.9f, 3.7f, 1.02f, 4.4f, &sh_wood, 0.6f);
        sh_block(2.2f, 1.02f, 3.85f, 3.7f, 1.07f, 4.45f, &sh_dark, 0.6f);
        sh_block(1.84f, 1.07f, 3.35f, 2.12f, 1.34f, 3.65f, &sh_metal, 1);
        sh_face(SH_P(1.835f, 1.11f, 3.62f), SH_P(0, 0, -0.24f), SH_P(0, 0.19f, 0), &sh_crt, 1, 1, 1, 256);
        for (u32 i = 0U; i < 4U; i++)
            sh_block(1.78f, 1.07f, 2.92f + (float)i * 0.1f, 1.92f, 1.09f + 0.015f * (float)(i % 3U), 3.0f + (float)i * 0.1f, i & 1U ? &sh_board : &sh_dark, 1);
        sh_hang(2.0f, 2.4f, 3.9f, 1.2f, 0.26f, 0x104838, lib->label[SH_AT_COUNTER]);
        sh_stand_at(SH_AT_COUNTER, 0, 0.5f, 3.3f, 2.0f, 1.15f, 3.5f);
        sh_wall_of(1.55f, 2.75f, 4.5f, 4.55f);
    }
    if (SH_HAS(SH_AT_WATCH)) { /* a screen high on the right wall */
        sh_block(4.3f, 1.7f, 1.9f, 4.48f, 2.55f, 3.05f, &sh_dark, 1);
        sh_face(SH_P(4.29f, 1.76f, 2.99f), SH_P(0, 0, -1.03f), SH_P(0, 0.73f, 0), &sh_screen, 1, 1, 1, 256);
        sh_board_sign(SH_P(4.29f, 2.6f, 3.0f), SH_P(0, 0, -1.0f), 0.2f, 0x202830, lib->label[SH_AT_WATCH], 0xc0e0ff);
        sh_stand_at(SH_AT_WATCH, 0, 2.6f, 2.1f, 4.4f, 2.1f, 2.45f);
    }
    if (SH_HAS(SH_AT_LISTEN)) { /* a listening post, left */
        sh_block(-4.48f, 0, 3.0f, -4.05f, 1.0f, 3.9f, &sh_dark, 0.6f);
        for (u32 i = 0U; i < 3U; i++) { /* headphones on their hooks */
            float z = 3.15f + (float)i * 0.3f;
            sh_block(-4.44f, 1.42f, z - 0.09f, -4.38f, 1.45f, z + 0.09f, &sh_metal, 1);
            sh_block(-4.44f, 1.30f, z - 0.11f, -4.36f, 1.42f, z - 0.06f, &sh_dark, 1);
            sh_block(-4.44f, 1.30f, z + 0.06f, -4.36f, 1.42f, z + 0.11f, &sh_dark, 1);
        }
        sh_board_sign(SH_P(-4.44f, 1.75f, 2.95f), SH_P(0, 0, 1.0f), 0.22f, 0x202020, lib->label[SH_AT_LISTEN], 0x80d0ff);
        sh_stand_at(SH_AT_LISTEN, 0, -2.6f, 3.4f, -4.3f, 1.3f, 3.45f);
        sh_wall_of(-4.5f, 2.9f, -3.95f, 4.0f);
    }
    if (SH_HAS(SH_AT_READ)) { /* the magazine rack */
        sh_block(-4.48f, 0, 1.0f, -4.2f, 1.5f, 2.4f, &sh_wood, 0.6f);
        for (u32 row = 0U; row < 3U; row++)
            for (u32 i = 0U; i < 6U; i++)
                sh_face(SH_P(-4.19f, 0.3f + (float)row * 0.4f, 1.1f + (float)i * 0.21f), SH_P(0, 0, 0.17f), SH_P(-0.03f, 0.26f, 0),
                        &sh_cover[(row * 6U + i + 5U) % 24U], 1, 1, 1, 0);
        sh_board_sign(SH_P(-4.44f, 1.75f, 1.2f), SH_P(0, 0, 1.0f), 0.22f, 0x202020, lib->label[SH_AT_READ], 0xffc870);
        sh_stand_at(SH_AT_READ, 0, -2.6f, 1.6f, -4.2f, 1.1f, 1.7f);
        sh_wall_of(-4.5f, 0.9f, -4.1f, 2.5f);
    }
    if (SH_HAS(SH_AT_SEARCH)) { /* the desk with the catalogue */
        sh_block(-3.5f, 0, 4.3f, -2.9f, 1.0f, 4.8f, &sh_wood, 0.6f);
        sh_block(-3.35f, 1.0f, 4.45f, -3.05f, 1.3f, 4.7f, &sh_metal, 1);
        sh_face(SH_P(-3.33f, 1.04f, 4.44f), SH_P(0.26f, 0, 0), SH_P(0, 0.21f, 0), &sh_crt, 1, 1, 1, 256);
        sh_hang(-3.2f, 1.9f, 4.5f, 1.0f, 0.22f, 0x283848, lib->label[SH_AT_SEARCH]);
        sh_stand_at(SH_AT_SEARCH, 0, -3.0f, 3.1f, -3.2f, 1.15f, 4.5f);
        sh_wall_of(-3.6f, 4.2f, -2.8f, 4.9f);
    }
    if (SH_HAS(SH_AT_CREATE)) { /* a table to make things at */
        sh_block(3.0f, 0.0f, 1.0f, 3.1f, 0.72f, 1.1f, &sh_metal, 1);
        sh_block(3.0f, 0.72f, 0.9f, 4.2f, 0.78f, 1.7f, &sh_board, 0.6f);
        sh_block(4.1f, 0.0f, 1.0f, 4.2f, 0.72f, 1.1f, &sh_metal, 1);
        for (u32 i = 0U; i < 5U; i++)
            sh_block(3.15f + (float)i * 0.2f, 0.78f, 1.2f, 3.21f + (float)i * 0.2f, 0.9f, 1.26f, i & 1U ? &sh_door : &sh_wood, 1);
        sh_hang(3.6f, 1.9f, 1.3f, 0.9f, 0.2f, 0x704018, lib->label[SH_AT_CREATE]);
        sh_stand_at(SH_AT_CREATE, 0, 2.2f, 1.6f, 3.6f, 0.85f, 1.3f);
        sh_wall_of(2.9f, 0.8f, 4.5f, 1.8f);
    }
    if (SH_HAS(SH_AT_TOOLS)) { /* a board of tools on the right wall */
        sh_face(SH_P(4.47f, 0.9f, 5.0f - 0.05f), SH_P(0, 0, -0.5f), SH_P(0, 1.0f, 0), &sh_slat, 1, 1, 0.5f, 0);
        for (u32 i = 0U; i < 4U; i++)
            sh_block(4.42f, 1.0f + (float)(i % 2U) * 0.35f, 4.55f + (float)i * 0.09f, 4.46f, 1.45f + (float)(i % 2U) * 0.35f, 4.59f + (float)i * 0.09f, &sh_metal, 1);
        sh_board_sign(SH_P(4.45f, 1.95f, 5.05f), SH_P(0, 0, -0.7f), 0.2f, 0x202830, lib->label[SH_AT_TOOLS], 0xf4f4e8);
        sh_stand_at(SH_AT_TOOLS, 0, 2.9f, 4.95f, 4.45f, 1.4f, 4.7f);
    }
    if (SH_HAS(SH_AT_STAND)) { /* a display for whatever else is on Home */
        sh_block(-0.35f, 0, deep - 1.0f, 0.35f, 0.9f, deep - 0.6f, &sh_wood, 0.6f);
        for (u32 i = 0U; i < lib->stands && i < 4U; i++) {
            float x = ((float)i - (float)(lib->stands - 1U) * 0.5f) * 0.75f;
            sh_hang(x, 1.8f + (float)(i & 1U) * 0.3f, deep - 0.9f, 0.7f, 0.22f, 0x483060, lib->stand[i]);
            sh_stand_at(SH_AT_STAND, (u8)i, x, deep - 2.4f, x, 1.1f, deep - 0.9f);
        }
        sh_wall_of(-1.6f, deep - 1.1f, 1.6f, deep - 0.5f);
    }
    if (SH_HAS(SH_AT_DOOR)) sh_stand_at(SH_AT_DOOR, 0, 0.0f, 1.6f, 0.0f, 1.3f, 0.0f);
    sh_face(SH_P(4.47f, 1.0f, 1.4f), SH_P(0, 0, -0.7f), SH_P(0, 1.0f, 0), &sh_poster[0], 1, 1, 0.5f, 0);
#undef SH_HAS
}

/* The front wall, the same from both sides: two shop windows and an open door.
 * Outside, a pavement and the shop's name over the door. */
static void sh_pane(float x0, float x1, float y0, float y1, const struct px_tex *tex, float z, float glow) {
    sh_face(SH_P(x0, y0, z), SH_P(x1 - x0, 0, 0), SH_P(0, y1 - y0, 0), tex, x1 - x0, y1 - y0, 0.6f, glow);
}
static void sh_front(void) {
    static struct px_tex brick, paving, big;
    brick = sh_grain(32, 32, 0x6a3c34, 12);
    for (int y = 0; y < 32; y += 8) {
        sh_fill(&brick, 0, y, 32, 1, 0x9a8a7c);
        for (int x = (y / 8 & 1) * 8; x < 32; x += 16) sh_fill(&brick, x, y, 1, 8, 0x9a8a7c);
    }
    paving = sh_grain(32, 32, 0x54565c, 12);
    sh_fill(&paving, 0, 0, 32, 1, 0x34363c), sh_fill(&paving, 0, 0, 1, 32, 0x34363c);
    big = sh_sign(96, 18, "PIPIT GAMES", 0x102838, 0xffd048, 1);
    sh_face(SH_P(-6, 0, -6), SH_P(12, 0, 0), SH_P(0, 0, 6), &paving, 12, 6, 0.6f, 150);
    sh_pane(-4.5f, -3.9f, 0, 2.6f, &brick, 0, 150);
    sh_pane(3.9f, 4.5f, 0, 2.6f, &brick, 0, 150);
    sh_pane(-3.9f, -1.0f, 0, 0.55f, &brick, 0, 150);
    sh_pane(1.0f, 3.9f, 0, 0.55f, &brick, 0, 150);
    sh_pane(-4.5f, 4.5f, 2.6f, 4.3f, &brick, 0, 150);
    sh_face(SH_P(-2.1f, 2.86f, -0.04f), SH_P(4.2f, 0, 0), SH_P(0, 0.79f, 0), &big, 1, 1, 0.5f, 280);
    static const float post[] = {-3.9f, -2.45f, -1.0f, 0.94f, 2.39f, 3.84f};
    for (u32 i = 0U; i < 6U; i++) sh_block(post[i], 0.0f, -0.03f, post[i] + 0.06f, 2.6f, 0.03f, &sh_door, 1);
    for (int side = -1; side <= 1; side += 2) {
        float x = side < 0 ? -3.9f : 1.0f;
        sh_block(x, 0.55f, -0.05f, x + 2.9f, 0.62f, 0.05f, &sh_door, 1);
        sh_block(x, 2.5f, -0.05f, x + 2.9f, 2.6f, 0.05f, &sh_door, 1);
    }
    sh_block(-1.0f, 2.45f, -0.05f, 1.0f, 2.6f, 0.05f, &sh_door, 1);
    sh_face(SH_P(-3.5f, 0.9f, -0.02f), SH_P(0.7f, 0, 0), SH_P(0, 1.0f, 0), &sh_poster[2], 1, 1, 0.3f, 210);
    sh_face(SH_P(2.75f, 0.9f, -0.02f), SH_P(0.7f, 0, 0), SH_P(0, 1.0f, 0), &sh_poster[0], 1, 1, 0.3f, 210);
}

/* Which way each face of the room looks, worked out once: n and n.p, so that
 * a face seen from behind is left out before its corners are turned at all. */
static float sh_plane[SH_QUADS][4];
static void sh_face_ways(void) {
    for (u32 i = 0U; i < sh_quads; i++) {
        const struct px_point *p = sh_quad[i].p;
        float ax = p[1].x - p[0].x, ay = p[1].y - p[0].y, az = p[1].z - p[0].z;
        float bx = p[2].x - p[0].x, by = p[2].y - p[0].y, bz = p[2].z - p[0].z;
        float nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx;
        float len = sh_sqrt(nx * nx + ny * ny + nz * nz);
        if (len > 0.0f) nx /= len, ny /= len, nz /= len;
        sh_plane[i][0] = nx, sh_plane[i][1] = ny, sh_plane[i][2] = nz;
        sh_plane[i][3] = nx * p[0].x + ny * p[0].y + nz * p[0].z;
    }
}

static void sh_build(const struct sh_library *lib) {
    sh_used = 0, sh_quads = 0, sh_words = 0, sh_strips = 0, sh_ranging = 0;
    sh_spots = 0, sh_solids = 0;
    sh_lib = lib;
    sh_textures();
    for (u32 i = 0U; i < SH_CACHE; i++)
        sh_cache[i].tex = sh_new(1U, SH_CACHED), sh_cache[i].game = SH_NO_GAME, sh_cache[i].used = 0U;
    for (u32 i = 0U; i < 1024U; i++) sh_bucket[i] = 0xffffU;
    /* the depth first: the lamps follow it */
    u32 total = 0U;
    for (u32 i = 0U; i < lib->consoles; i++) {
        const struct sh_shape *shape = &sh_shapes[sh_shape_of(lib->console[i].name)];
        u32 bay = sh_rows(shape) * sh_columns(shape), need = (lib->console[i].games + bay - 1U) / bay;
        total += !need ? 1U : need > SH_BAYS ? SH_BAYS : need;
    }
    u32 rows = ((total > SH_BAYS ? SH_BAYS : total) + 5U) / 6U;
    rows = rows < 3U ? 3U : rows > 12U ? 12U : rows;
    sh_deep = SH_FIRST_Z + (float)rows * SH_BAY + 1.6f;
    float deep = sh_deep;

    /* the box, cut at a fixed depth: the front part is then the same dot for
     * dot however deep the library makes the room behind it */
    for (u32 part = 0U; part < 2U; part++) {
        float z = part ? SH_CUT : 0.0f, run = part ? deep - SH_CUT : SH_CUT;
        sh_face(SH_P(-4.5f, 0, z), SH_P(9, 0, 0), SH_P(0, 0, run), &sh_carpet, 9, run, 0.75f, 0);
        sh_face(SH_P(-4.5f, SH_TALL, z + run), SH_P(9, 0, 0), SH_P(0, 0, -run), &sh_ceiling, 15, run * 1.66f, 0.75f, 0);
        sh_face(SH_P(-4.5f, 0, z), SH_P(0, 0, run), SH_P(0, SH_TALL, 0), &sh_wall, run, 3, 0.75f, 0);
        sh_face(SH_P(4.5f, 0, z + run), SH_P(0, 0, -run), SH_P(0, SH_TALL, 0), &sh_wall, run, 3, 0.75f, 0);
    }
    sh_face(SH_P(-4.5f, 0, deep), SH_P(9, 0, 0), SH_P(0, SH_TALL, 0), &sh_wall, 9, 3, 0.75f, 0);
    for (float z = 2.2f; z < deep - 0.8f; z += 3.8f)
        for (int col = -1; col <= 1; col++) {
            float x = (float)col * 3.0f;
            sh_face(SH_P(x - 0.3f, SH_TALL - 0.01f, z + 0.6f), SH_P(0.6f, 0, 0), SH_P(0, 0, -1.2f), &sh_lamp, 1, 1, 0.3f, 300);
        }
    sh_face(SH_P(-4.48f, 0, SH_FIRST_Z), SH_P(0, 0, deep - SH_FIRST_Z - 1.6f), SH_P(0, 2.2f, 0), &sh_slat, deep - 6, 3, 0.45f, 0);
    sh_face(SH_P(4.48f, 0, deep - 1.6f), SH_P(0, 0, SH_FIRST_Z + 1.6f - deep), SH_P(0, 2.2f, 0), &sh_slat, deep - 6, 3, 0.45f, 0);
    sh_stock(lib);

    /* the back wall: the shop's name */
    sh_face(SH_P(-1.5f, 2.32f, deep - 0.1f), SH_P(3.0f, 0, 0), SH_P(0, 0.5f, 0), &sh_brand, 1, 1, 4, 270);
    sh_face(SH_P(-0.9f, 0.7f, deep - 0.05f), SH_P(0.8f, 0, 0), SH_P(0, 1.15f, 0), &sh_poster[2], 1, 1, 0.6f, 0);
    sh_face(SH_P(0.1f, 0.7f, deep - 0.05f), SH_P(0.8f, 0, 0), SH_P(0, 1.15f, 0), &sh_poster[1], 1, 1, 0.6f, 0);
    sh_corners(lib);
    sh_front();
    sh_face_ways();
}

/* Nearest first, so that what is behind is passed over at once: the faces are
 * put into bins by how far their middle is. */
static int sh_without = -1; /* the box that is in the hand: its place is empty */
static void sh_draw(void) {
    static u16 next[SH_QUADS];
    u16 head[64];
    for (u32 b = 0U; b < 64U; b++) head[b] = 0xffffU;
    for (u32 i = 0U; i < sh_quads; i++) {
        if ((int)i == sh_without) continue;
        if (sh_plane[i][0] * px_cam.x + sh_plane[i][1] * px_cam.y + sh_plane[i][2] * px_cam.z - sh_plane[i][3] > 0.01f)
            continue; /* seen from behind */
        const struct px_quad *q = &sh_quad[i];
        float dx = (q->p[0].x + q->p[2].x) * 0.5f - px_cam.x, dz = (q->p[0].z + q->p[2].z) * 0.5f - px_cam.z;
        float z = dx * px_cam.sin + dz * px_cam.cos;
        if (z < -2.0f) continue;
        if (sh_range[i]) {
            float rx = sh_range_x[i] - px_cam.x, rz = sh_range_z[i] - px_cam.z;
            if ((sh_range[i] == 2U) != (rx * rx + rz * rz > SH_FAR * SH_FAR)) continue;
        }
        if (sh_box_game[i] != SH_NO_GAME) {
            float x = dx * px_cam.cos - dz * px_cam.sin;
            if (z < -0.2f || x * PX_F > (z + 0.3f) * (float)(PX_W / 2) || x * PX_F < (z + 0.3f) * -(float)(PX_W / 2))
                continue;
        }
        int bin = (int)(z * 3.0f);
        bin = bin < 0 ? 0 : bin > 63 ? 63 : bin;
        next[i] = head[bin], head[bin] = (u16)i;
    }
    px_clear();
    sh_frame_count++;
    for (u32 b = 0U; b < 64U; b++)
        for (u32 i = head[b]; i != 0xffffU; i = next[i]) {
            if (sh_box_game[i] == SH_NO_GAME) {
                px_draw(&sh_quad[i]);
                continue;
            }
            const struct sh_front_of *f = sh_front_for(sh_box_game[i], sh_box_console[i]);
            struct px_quad q = sh_quad[i];
            q.tex = f ? &f->tex : &sh_board;
            for (u32 v = 0U; v < 4U; v++) {
                q.p[v].u = q.p[v].u > 0.5f ? (float)q.tex->w - 0.02f : 0.0f;
                q.p[v].v = q.p[v].v > 0.5f ? (float)q.tex->h - 0.02f : 0.0f;
            }
            px_draw(&q);
        }
    if (!sh_quiet) { /* signs, the nearest first: one behind another is left off */
        u8 done[SH_SPOTS + 8U] = {0};
        struct { int x0, y0, x1, y1; } taken[SH_SPOTS + 8U];
        u32 n = 0U;
        for (u32 turn = 0U; turn < sh_words; turn++) {
            float best = 1.0e9f;
            u32 pick = 0U;
            for (u32 i = 0U; i < sh_words; i++) {
                float dx = sh_word[i].x - px_cam.x, dz = sh_word[i].z - px_cam.z, z = dx * px_cam.sin + dz * px_cam.cos;
                if (!done[i] && z < best) best = z, pick = i;
            }
            done[pick] = 1U;
            if (best < 0.5f) continue;
            float dx = sh_word[pick].x - px_cam.x, dz = sh_word[pick].z - px_cam.z;
            int cx = PX_W / 2 + (int)((dx * px_cam.cos - dz * px_cam.sin) * PX_F / best);
            int cy = PX_H / 2 - (int)px_cam.pitch - (int)((sh_word[pick].y - px_cam.y) * PX_F / best);
            int half = (int)sh_length(sh_word[pick].text) * 3 + 2, hit = 0;
            for (u32 k = 0U; k < n; k++)
                hit |= cx - half < taken[k].x1 && cx + half > taken[k].x0 && cy - 5 < taken[k].y1 && cy + 5 > taken[k].y0;
            if (hit) continue;
            taken[n].x0 = cx - half, taken[n].x1 = cx + half, taken[n].y0 = cy - 5, taken[n].y1 = cy + 5, n++;
            px_label(sh_word[pick].x, sh_word[pick].y, sh_word[pick].z, sh_word[pick].text, sh_word[pick].tone, 1);
        }
    }
}

/* ---- a box in the hand ---- */

/* One face of a box turned about its upright middle: the face "out" away from
 * the middle along its own facing, "wide" across. */
static void sh_side(const struct px_tex *tex, float x, float y, float z, float yaw, float out, float wide,
                    float tall, float light) {
    float fx = -px_sin(yaw), fz = -px_sin(yaw + 1.5707963f); /* towards who looks */
    float rx = px_sin(yaw + 1.5707963f), rz = -px_sin(yaw);  /* and to their right */
    struct px_quad q;
    q.tex = tex;
    for (u32 k = 0U; k < 4U; k++) {
        float side = (k == 1U || k == 2U) ? 0.5f : -0.5f, top = k >= 2U ? 0.5f : -0.5f;
        q.p[k].x = x + fx * out + rx * wide * side, q.p[k].z = z + fz * out + rz * wide * side;
        q.p[k].y = y + tall * top;
        q.p[k].u = side > 0 ? (float)tex->w - 0.02f : 0.0f;
        q.p[k].v = top > 0 ? 0.0f : (float)tex->h - 0.02f;
        q.p[k].light = light;
    }
    px_draw(&q);
}

/* A box held up at (x,y,z): yaw is where its front faces (0: at someone looking
 * along +z), turn how far it is turned from there. */
static void sh_box(float x, float y, float z, float yaw, float w, float h, float d, float turn,
                   const struct px_tex *front, const struct px_tex *back, const struct px_tex *spine) {
    float a = yaw + turn;
    px_clear_near(); /* the hand is in front of the room */
    sh_side(front, x, y, z, a, d / 2, w, h, 262.0f);
    sh_side(back, x, y, z, a + 3.14159265f, d / 2, w, h, 262.0f);
    sh_side(spine, x, y, z, a + 1.5707963f, w / 2, d, h, 190.0f);
    sh_side(spine, x, y, z, a - 1.5707963f, w / 2, d, h, 190.0f);
}
