/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A theme that is a program (docs/THEME_EDITOR.md). A pack may carry one, made
 * by tools/theme-script/compile.js. It is numbers for a small machine of ours,
 * not machine code: it can read what the menu shows and ask paint.h to draw,
 * and nothing else. It has no pointer, file, button or clock to set.
 *
 * The file is a stranger's: every word is checked once when it is loaded, every
 * index again when it is used, and a frame ends after MS_FUEL steps.
 *
 * Included by plumage.h, after its rows, pictures and letters. */

#define MS_MAGIC 0x3153524dU /* "MRS1" */
#define MS_BYTES (128U * 1024U)
#define MS_GLOBALS 4096U
#define MS_STACK 512U
#define MS_CALLS 32U
#define MS_FUEL 600000
#define MS_SLOTS 64U
#define MS_TEXT 6144U
#define MS_STATIC 0x40000000 /* a string of the program's own */
#define MS_DYNAMIC 0x20000000 /* one made during this frame */
#define MS_IDLE_MS 60000U /* nothing moves this long after the last press */
#define MS_FRAME_MOST_MS 100U /* steps and builtins of one frame, whatever they cost */
#define MS_STRING 1024U /* letters of a string that are looked at */
#define MS_VERSION 1U

/* version: the lowest menu that runs it. A newer one is refused. */
struct ms_head { u32 magic, version, words, strings, text, globals, names, entry, init; };
struct ms_name { u32 hash; int picture; };

enum { MS_PUSH = 1, MS_WIDE, MS_LOADG, MS_STOREG, MS_LOADL, MS_STOREL, MS_LOADX, MS_STOREX,
       MS_ADD, MS_SUB, MS_MUL, MS_DIV, MS_MOD, MS_NEG, MS_NOT, MS_INV, MS_AND, MS_OR, MS_XOR, MS_SHL, MS_SHR,
       MS_EQ, MS_NE, MS_LT, MS_LE, MS_GT, MS_GE, MS_JMP, MS_JZ, MS_CALL, MS_ENTER, MS_RET, MS_POP, MS_SYS, MS_OPS };

/* The order is tools/theme-script/compile.js's BUILTINS. */
enum { S_FILL, S_GRAD, S_CIRCLE, S_TRI, S_QUAD, S_LINE, S_PIC, S_PICSIZE, S_PICW, S_PICH, S_TEXT, S_TEXTW, S_NUM, S_GAMEPIC,
       S_COUNT, S_SEL, S_KIND, S_DEPTH, S_HOME, S_ROWNAME, S_ROWVALUE, S_ROWFAV, S_ROWPIC, S_ROWGAMES, S_TITLE, S_ROOT, S_DETAIL, S_POSITION,
       S_EASE, S_SNAP, S_WAKE, S_AGE, S_TIME, S_DIR, S_PLACE,
       S_HOUR, S_MINUTE, S_MONTH, S_DAY, S_WEEKDAY, S_BATTERY, S_CHARGING,
       S_SIN, S_COS, S_SQRT, S_RAND, S_ABS, S_MIN, S_MAX, S_CLAMP, S_MIX, S_ALPHA, S_DOTS, S_CHAR, S_LEN, S_CHAROF, S_SYSTEMS,
       S_TURN, S_PICCORNERS, S_GAMECORNERS, S_CLOUD, S_PLAYED, S_PLAYEDALL, S_WAVE, S_MIRROR };

static u8 ms_room[MS_BYTES] __attribute__((aligned(4)));
static struct {
    const u32 *code;
    const u32 *string; /* offsets into text */
    const char *text;
    const struct ms_name *name;
    u32 words, strings, text_bytes, globals, names, entry, init;
    int started, failed;
} ms;
static int ms_global[MS_GLOBALS];
static u32 ms_mark_of, ms_serial;
static int ms_stopped; /* a frame was cut short */
/* The clock is not the program's fault: one late frame is left out, and only
 * MS_LATE_MOST of them in a row stop it. Running out of work (MS_FUEL) does at once. */
#define MS_LATE_MOST 5U
static int ms_late;
static u32 ms_lates;
static struct { int from, to; u32 start, ms; u8 set; } ms_slot[MS_SLOTS];
static char ms_dynamic[MS_TEXT];
static u32 ms_dynamic_used;
static u64 ms_wake_at, ms_pressed_ms, ms_changed_ms;
static int ms_moving;
static int ms_fuel;
static u64 ms_deadline;
static int ms_most = MS_FRAME_MOST_MS; /* reader.c lowers it */

/* No C library. */
static void ms_clear(void *at, u32 bytes) {
    u8 *out = at;
    while (bytes--) {
        *out++ = 0;
        __asm__ volatile("" : : : "memory");
    }
}

/* How many arguments each takes, checked against the program's own count. */
static const u8 ms_arity[] = {6, 6, 4, 7, 9, 6, 4, 6, 1, 1, 7, 2, 1, 8,
                              0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 0, 0, 1, 0,
                              3, 2, 1, 0, 0, 0, 0,
                              0, 0, 0, 0, 0, 0, 0,
                              1, 1, 1, 1, 1, 2, 2, 3, 3, 2, 2, 2, 1, 2, 0,
                              5, 10, 12, 13, 1, 0, 5, 3};
_Static_assert(sizeof(ms_arity) == S_MIRROR + 1, "one for each");

static int ms_load(const u8 *blob, u32 bytes) {
    const struct ms_head *h = (const struct ms_head *)(const void *)blob;
    u64 need;
    ms.code = 0, ms.failed = 0, ms.started = 0, ms_lates = 0U;
    if (bytes < sizeof(*h) || h->magic != MS_MAGIC || h->version != MS_VERSION || h->words > bytes / 4U || h->strings > 4096U ||
        h->text > bytes || h->names > 1024U || h->globals > MS_GLOBALS || h->entry >= h->words || h->init >= h->words) return 0;
    need = sizeof(*h) + (u64)h->words * 4U + (u64)h->strings * 4U + (u64)h->names * sizeof(struct ms_name) + h->text;
    if (need > bytes || !h->text) return 0;
    ms.code = (const u32 *)(const void *)(blob + sizeof(*h));
    ms.string = ms.code + h->words;
    ms.name = (const struct ms_name *)(const void *)(ms.string + h->strings);
    ms.text = (const char *)(ms.name + h->names);
    ms.words = h->words, ms.strings = h->strings, ms.text_bytes = h->text, ms.globals = h->globals, ms.names = h->names;
    ms.entry = h->entry, ms.init = h->init;
    if (ms.text[ms.text_bytes - 1U]) return ms.code = 0, 0;
    for (u32 i = 0U; i < ms.words; i++) {
        u32 op = ms.code[i] & 255U;
        u32 arg = ms.code[i] >> 8;
        if (!op || op >= MS_OPS) return ms.code = 0, 0;
        if ((op == MS_JMP || op == MS_JZ || op == MS_CALL) && arg >= ms.words) return ms.code = 0, 0;
        /* a function of the menu's that this one does not have */
        if (op == MS_SYS && ((arg & 255U) >= sizeof(ms_arity) || arg >> 8 != ms_arity[arg & 255U])) return ms.code = 0, 0;
        if (op == MS_WIDE || op == MS_LOADX || op == MS_STOREX) i++; /* a number follows */
    }
    {   /* the same program from the card keeps what it had */
        u32 mark = 2166136261U;
        for (u32 i = 0U; i < (u32)need; i++) mark = (mark ^ blob[i]) * 16777619U;
        if (mark == ms_mark_of) ms.started = 1;
        else {
            ms_clear(ms_global, sizeof(ms_global));
            ms_clear(ms_slot, sizeof(ms_slot));
            ms_mark_of = mark;
        }
    }
    return 1;
}

/* The program's picture, if the pack has one. Called once a pack is open. */
static void ms_find(void) {
    const struct pl_place *place = pl_place_named(pl_name("program", ""));
    const struct pl_picture *p;
    /* A program comes from the start alone, which was tried before it was
     * chosen (themes.py). The card's file brings pictures and letters only,
     * and the start's program goes on over them. */
    if (pl_pack.from_card) return;
    ms.code = 0;
    if (!PL_PROGRAMS || !place || place->item[0] < 0 || (u32)place->item[0] >= pl_pack.pic_count) return;
    p = &pl_pack.pics[place->item[0]];
    if (p->raw > MS_BYTES || !pl_expand(p->at, p->stored, p->raw, ms_room, MS_BYTES)) return;
    if (ms_load(ms_room, p->raw)) ms_pressed_ms = boot_ms();
}

static const char *ms_string(int handle) {
    u32 at = (u32)handle & 0xffffffU;
    if (handle & MS_DYNAMIC) return at < ms_dynamic_used ? ms_dynamic + at : "";
    if (handle & MS_STATIC) return at < ms.strings && ms.string[at] < ms.text_bytes ? ms.text + ms.string[at] : "";
    return "";
}

/* How long, as far as anything looks; each letter of it is work. */
static u32 ms_length(const char *s) {
    u32 n = 0U;
    while (n < MS_STRING && s[n]) n++;
    ms_fuel -= (int)(n / 4U);
    return n;
}

static int ms_keep(const char *text) {
    u32 at = ms_dynamic_used, n = 0U;
    if (!text || !*text) return 0;
    while (text[n] && at + n + 1U < MS_TEXT) ms_dynamic[at + n] = text[n], n++;
    if (at + n + 1U > MS_TEXT) return 0;
    ms_dynamic[at + n] = 0;
    ms_dynamic_used = at + n + 1U;
    return (int)(MS_DYNAMIC | at);
}

/* A number from the program, kept near the screen so that sums don't overflow. */
static int ms_c(int v) { return v < -4096 ? -4096 : v > 4096 ? 4096 : v; }

static void ms_grad(int x, int y, int w, int h, u32 top, u32 bottom) {
    struct pl_thing t = {.box = {x, y, x + w, y + h}, .kind = PL_GRAD, .x = x, .y = y, .w = w, .h = h, .tone = top, .extra = (int)bottom};
    if (w <= 0 || h <= 0 || !((top | bottom) >> 24)) return;
    t.solid = top >> 24 == 255U && bottom >> 24 == 255U;
    pl_add(&t, 0U);
}

static void ms_shape(int sides, const int *p, u32 tone) {
    struct pl_thing t = {.box = {p[0], p[1], p[0], p[1]}, .kind = PL_TRI, .sides = sides, .tone = tone};
    u64 id = (u64)sides;
    int c[8] = {0};
    if (!(tone >> 24)) return;
    for (int i = 0; i < sides * 2; i++) {
        c[i] = ms_c(p[i]), id = pl_mark(id, (u64)(u32)c[i]);
        if (i & 1) t.box.y0 = pl_least(t.box.y0, c[i]), t.box.y1 = pl_most(t.box.y1, c[i] + 1);
        else t.box.x0 = pl_least(t.box.x0, c[i]), t.box.x1 = pl_most(t.box.x1, c[i] + 1);
    }
    t.x = c[0], t.y = c[1], t.w = c[2], t.h = c[3], t.extra = c[4], t.corner = c[5], t.x3 = c[6], t.y3 = c[7];
    pl_add(&t, id);
}

/* sin of a in 1024ths of a turn, -1024..1024. */
static int ms_sin(int a) {
    u32 at = (u32)a & 1023U, half = at & 511U;
    /* Bhaskara's approximation over half a turn. */
    int product = (int)(half * (512U - half)), value = (int)(((s64)4096 * product) / (327680 - product));
    return at & 512U ? -value : value;
}

/* What comes after is drawn turned and stretched round one spot, until the
 * program says otherwise or the frame ends. */
static struct { int x, y, cos, sin, sx, sy, on; } ms_way;

static void ms_turn(int x, int y, int angle, int sx, int sy) {
    ms_way.x = x, ms_way.y = y, ms_way.cos = ms_sin((int)((u32)angle + 256U)), ms_way.sin = ms_sin(angle);
    ms_way.sx = sx < -1024 ? -1024 : sx > 1024 ? 1024 : sx;
    ms_way.sy = sy < -1024 ? -1024 : sy > 1024 ? 1024 : sy;
    ms_way.on = (angle & 1023) || ms_way.sx != 256 || ms_way.sy != 256;
}

static int ms_sqrt(int v) {
    u32 x = v > 0 ? (u32)v : 0U, root = 0U, bit = 1U << 30;
    while (bit > x) bit >>= 2;
    for (; bit; bit >>= 2) {
        if (x >= root + bit) x -= root + bit, root = (root >> 1) + bit;
        else root >>= 1;
    }
    return (int)root;
}

static u32 ms_fade(u32 tone, int share) { /* share of 256 */
    u32 a = (tone >> 24) * (u32)(share < 0 ? 0 : share > 256 ? 256 : share) >> 8;
    return (tone & 0xffffffU) | a << 24;
}

static int ms_row(int row) { return row >= 0 && (u32)row < current_count(); }

static int ms_row_picture(int row) {
    u32 item, hash;
    const char *key = 0;
    if (!ms_row(row)) return -1;
    item = item_on_row((u32)row);
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        key = menu_node[item & ITEM_INDEX].key;
        if (key && string_starts_with(key, "menu-")) key += 5;
    } else if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) key = catalog_system_name(item & ITEM_INDEX);
    else if (view == VIEW_GAMES) key = catalog_system_name(active_system);
    if (!key) return -1;
    hash = pl_name("", key);
    for (u32 i = 0U; i < ms.names; i++)
        if (ms.name[i].hash == hash) return ms.name[i].picture;
    return -1;
}

static int ms_ease(u32 slot, int to, int duration, u64 now) {
    int value;
    u32 t, left;
    if (slot >= MS_SLOTS) return to;
    if (duration <= 0 || !ms_slot[slot].set || now - ms_pressed_ms >= MS_IDLE_MS) {
        ms_slot[slot].set = 1, ms_slot[slot].from = ms_slot[slot].to = to, ms_slot[slot].ms = 0U;
        return to;
    }
    if (duration > 5000) duration = 5000;
    t = (u32)now - ms_slot[slot].start;
    if (t >= ms_slot[slot].ms) value = ms_slot[slot].to;
    else {
        left = 256U - t * 256U / ms_slot[slot].ms;
        value = (int)(ms_slot[slot].from + (((s64)ms_slot[slot].to - ms_slot[slot].from) * (16777216 - (int)(left * left * left)) >> 24));
    }
    if (to != ms_slot[slot].to) {
        ms_slot[slot].from = value, ms_slot[slot].to = to;
        ms_slot[slot].start = (u32)now - PL_FRAME_MS, ms_slot[slot].ms = (u32)duration;
        value = (int)(value + ((s64)to - value) * 3 * PL_FRAME_MS / duration); /* the first frame already answers */
        t = PL_FRAME_MS;
    }
    if (t < ms_slot[slot].ms && value != ms_slot[slot].to) ms_moving = 1;
    return value;
}

/* What a game's details say: 0 maker, 1 publisher, 2 genre, 3 year, 4 players, 5 about. */
static int ms_detail(int what) {
    static const u8 bind[] = {6, 7, 8, 10, 9, 5};
    static char out[420];
    if (what < 0 || what > 5) return 0;
    return ms_keep(pl_bound(bind[what], out, sizeof(out), 0U));
}

/* Where a point lands, in 1/16 of a pixel. */
static void ms_at(int x, int y, int *out_x, int *out_y) {
    if (ms_way.on) {
        s64 dx = (s64)(x - ms_way.x) * ms_way.sx, dy = (s64)(y - ms_way.y) * ms_way.sy; /* in 1/256 */
        *out_x = ms_way.x * 16 + (int)((dx * ms_way.cos - dy * ms_way.sin) / (1024 * 16));
        *out_y = ms_way.y * 16 + (int)((dx * ms_way.sin + dy * ms_way.cos) / (1024 * 16));
    } else *out_x = x * 16, *out_y = y * 16;
}

/* Into four corners, clockwise from its own top left, in 1/16. A thing seen
 * from behind is drawn as its mirror. */
static void ms_lay(struct pl_thing *t, const int *p, u64 id) {
    int x0 = p[0], y0 = p[1], x1 = p[0], y1 = p[1];
    for (int i = 0; i < 8; i++) {
        id = pl_mark(id, (u64)(u32)p[i]);
        if (i & 1) y0 = pl_least(y0, p[i]), y1 = pl_most(y1, p[i]);
        else x0 = pl_least(x0, p[i]), x1 = pl_most(x1, p[i]);
    }
    t->kind = PL_TURNED;
    t->box.x0 = x0 >> 4, t->box.y0 = y0 >> 4, t->box.x1 = (x1 + 15) >> 4, t->box.y1 = (y1 + 15) >> 4;
    t->x = p[0], t->y = p[1], t->w = p[2], t->h = p[3], t->extra = p[4], t->corner = p[5], t->x3 = p[6], t->y3 = p[7];
    /* what of it is on the screen: each side on its own, since one far away would overflow the product */
    int wide = pl_least(t->box.x1, PLW) - pl_most(t->box.x0, 0), high = pl_least(t->box.y1, PLH) - pl_most(t->box.y0, 0);
    if (wide <= 0 || high <= 0 || pl_enough()) return; /* and nothing is taken from a budget that is spent */
    pl_page.left -= 3 * wide * high; /* four points are read for each */
    pl_add(t, id);
}

/* The corners of a box, turned as asked. */
static void ms_box_corners(int x, int y, int w, int h, int *p) {
    ms_at(x, y, &p[0], &p[1]), ms_at(x + w, y, &p[2], &p[3]);
    ms_at(x + w, y + h, &p[4], &p[5]), ms_at(x, y + h, &p[6], &p[7]);
}

static void ms_picture_into(int id, const int *p, u32 share) {
    const struct pl_slot *slot = pl_get(id);
    struct pl_thing t = {.sides = PL_FROM_PICTURE, .tone = share};
    if (!slot || !share) return;
    t.what = slot, t.picture = &pl_pack.pics[id];
    ms_lay(&t, p, pl_slot_mark(slot));
}

/* made: the size the game's picture is made at. It should stay the same while
 * the corners move, or the picture is made again each time. */
static int ms_game_into(int row, int w, int h, int fit, const int *p, u32 share) {
    const struct pl_slot *slot;
    struct pl_thing t = {.sides = PL_FROM_GAME, .tone = share};
    u32 item;
    if (!ms_row(row) || pl_kind() == 0U || w <= 0 || h <= 0 || w > PLW || h > PLH || !share) return 0;
    item = item_on_row((u32)row);
    slot = item < ITEM_MEDIA ? pl_game_picture(item, w, h, fit, 0) : 0;
    if (!slot) return 0;
    t.what = slot;
    ms_lay(&t, p, pl_slot_mark(slot));
    return 1;
}

/* Words one letter at a time, each in its own four corners. Our own lettering
 * for other scripts stays straight. */
static void ms_turned_words(const struct pl_font *font, const char *text, int x, int base, u32 tone, int limit) {
    int pen = x * 16;
    while (*text && !pl_enough()) {
        const struct pl_glyph *g = pl_letter(font, &text);
        struct pl_thing t = {.sides = (int)(PL_FROM_LETTER | (u32)g->w << 8 | (u32)g->h << 20), .tone = tone, .what = font->bits + g->at};
        int p[8];
        if (pen + g->advance > (x + limit) * 16 + 16) break;
        pl_page.left -= 100;
        if (g->w && g->h) {
            ms_box_corners((pen >> 4) + g->left, base + g->top, g->w, g->h, p);
            ms_lay(&t, p, pl_mark((u64)pl_pack.serial << 32, (u64)(font - pl_fonts) << 32 | g->at));
        }
        pen += g->advance;
    }
}

/* The same for the same number, 0..32767. */
static int ms_random(u32 n) {
    u32 v = n * 2654435761U + 12345U;
    v ^= v >> 15, v *= 0x2c1b3c6dU, v ^= v >> 12;
    return (int)(v & 0x7fffU);
}

/* Characters strewn over an oval, the same way for the same seed: leaves,
 * stars, snow. Written here because the same in the program's own steps cost
 * several times as much. s2, s3: how many of a hundred take the other colours. */
static void ms_cloud(const int *a) {
    const struct pl_font *font = pl_font_of(a[0]);
    const char *chars = ms_string(a[6]);
    int cx = ms_c(a[1]), cy = ms_c(a[2]), rx = ms_c(a[3]), ry = ms_c(a[4]), many = a[5] > 400 ? 400 : a[5];
    u32 count = ms_length(chars), seed = (u32)a[7];
    if (!count || count >= MS_STRING || rx <= 0 || ry <= 0) return;
    for (int i = 0; i < many && !pl_enough() && ms_fuel > 0; i++) {
        int r = ms_random(seed * 977U + (u32)i), q = ms_random(seed * 331U + (u32)i * 7U);
        int x = r % (rx * 2 + 1) - rx, y = q % (ry * 2 + 1) - ry, ex = x * 64 / rx, ey = y * 64 / ry;
        int share = (r >> 7) % 100, wide;
        u32 tone = (u32)(share < a[12] ? a[11] : share < (int)((u32)a[12] + (u32)a[10]) ? a[9] : a[8]);
        char one[2] = {chars[(u32)(r >> 3) % count], 0};
        ms_fuel -= 20;
        if (ex * ex + ey * ey > 4096 || !one[0]) continue;
        wide = pl_width(font, one);
        x += cx - (wide > 80 ? 80 : wide) / 2, y += cy;
        if (ms_way.on && !pl_coded(one)) ms_turned_words(font, one, x, y, tone, 80);
        else (void)pl_say(font, x, y, one, 0, tone, 80, 0);
    }
}

/* ---- what Playtime has counted ---- */

#define MS_PLAYED 1024U /* games it has room for */
#define MS_SYSTEMS_KEPT 64U
static struct { u32 name, seconds; } ms_played[MS_PLAYED];
static struct { u32 minutes; u8 known; } ms_system_played[MS_SYSTEMS_KEPT];
static u32 ms_played_count;
static u64 ms_played_all; /* seconds */
static int ms_played_read, ms_played_wanted;

static u32 ms_path_name(const char *text) {
    u32 hash = 2166136261U;
    while (*text) hash = (hash ^ (u8)*text++) * 16777619U;
    return hash ? hash : 1U;
}

static u32 ms_seconds_of(u32 name, u32 add) {
    for (u32 i = name % MS_PLAYED, n = 0U; n < MS_PLAYED; n++, i = (i + 1U) % MS_PLAYED) {
        if (ms_played[i].name == name) return ms_played[i].seconds += add;
        if (!ms_played[i].name) {
            if (!add || ms_played_count >= MS_PLAYED * 3U / 4U) return 0U;
            ms_played_count++;
            ms_played[i].name = name;
            return ms_played[i].seconds = add;
        }
    }
    return 0U;
}

/* "t SECONDS SESSIONS LAST PATH" */
static void ms_total_line(const char *line) {
    const char *at = line + 2;
    u64 seconds = 0U;
    if (line[0] != 't' || line[1] != ' ') return;
    while (*at >= '0' && *at <= '9' && seconds < 1000000000U) seconds = seconds * 10U + (u64)(*at++ - '0');
    for (int skip = 0; skip < 2; skip++) {
        while (*at == ' ') at++;
        while (*at && *at != ' ') at++;
    }
    while (*at == ' ') at++;
    if (!*at || !seconds) return;
    ms_played_all += seconds;
    (void)ms_seconds_of(ms_path_name(at), (u32)seconds);
}

/* Read once, after a program first asked and applications are ready: nothing of
 * it is near the start, and it is between frames, not inside one. It is what
 * Playtime has added up, so a game of this very boot may not be in it yet.
 * 0: not yet. */
static int ms_fetch_played(void) {
    static char buffer[4096];
    u32 have = 0U, passing = 0U; /* passing: over the rest of a line too long */
    long fd, got;
    if (ms_played_read) return 1;
    if (!storage_ready) return 0;
    fd = fixed_open("/run/bird/application-contract-ready", O_RDONLY);
    if (fd < 0) return 0;
    sys_close((int)fd);
    ms_played_read = 1;
    fd = fixed_open(LIVE_STORAGE_ROOT "/.config/bird-apps/playtime/playtime-totals", O_RDONLY | O_NONBLOCK);
    if (fd < 0) return 1;
    for (u32 reads = 0U; reads < 256U && (got = sys_read((int)fd, buffer + have, sizeof(buffer) - 1U - have)) > 0; reads++) {
        u32 start = 0U;
        have += (u32)got;
        for (u32 i = 0U; i < have; i++) {
            if (buffer[i] != '\n') continue;
            buffer[i] = 0;
            if (!passing) ms_total_line(buffer + start);
            passing = 0U;
            start = i + 1U;
        }
        if (!start && have >= sizeof(buffer) - 1U) start = have, passing = 1U; /* a line too long */
        for (u32 i = start; i < have; i++) buffer[i - start] = buffer[i];
        have -= start;
    }
    sys_close((int)fd);
    return 1;
}

/* In a frame: what there is, and a note that it is wanted. */
static int ms_read_played(void) {
    ms_played_wanted = 1;
    return ms_played_read;
}

static u32 ms_item_seconds(u32 item) {
    if (item >= ITEM_MEDIA || item >= catalog.entry_count) return 0U;
    return ms_seconds_of(ms_path_name(catalog_entry_path(item)), 0U);
}

/* Minutes a row's game was played, or all the games of a row's system. */
static int ms_row_played(int row) {
    u32 item, system, first, count;
    u64 seconds = 0U;
    if (!ms_row(row) || !ms_read_played() || !ms_played_count) return 0;
    item = item_on_row((u32)row);
    if (item < ITEM_MEDIA) return (int)(ms_item_seconds(item) / 60U);
    if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) return 0;
    system = item & ITEM_INDEX;
    if (system >= MS_SYSTEMS_KEPT) return 0;
    if (!ms_system_played[system].known) {
        first = catalog_system_first(system), count = catalog_system_entry_count(system);
        for (u32 i = 0U; i < count && ms_fuel > 0; i++) seconds += ms_item_seconds(first + i), ms_fuel -= 4;
        ms_system_played[system].minutes = (u32)(seconds / 60U), ms_system_played[system].known = 1U;
    }
    return (int)ms_system_played[system].minutes;
}

/* An effect over the rows from y: it reads what was drawn before it. */
static void ms_effect(u8 kind, int y, int h, int w, int every, int along, u32 share) {
    struct pl_thing t = {.box = {0, y, PLW, y + h}, .kind = kind, .y = y, .h = h, .w = w, .extra = every, .corner = along, .tone = share};
    if (h <= 0 || pl_enough()) return;
    pl_effect = 1, pl_page.whole = 1;
    pl_add(&t, 0U);
}

static int ms_call_out(u32 id, const int *a, u64 now) {
    static char out[160];
    struct pl_words w;
    const char *value = 0;
    switch (id) {
    case S_FILL:
        if (ms_way.on) { /* turned, its corners are sharp */
            int x = ms_c(a[0]), y = ms_c(a[1]), w_ = ms_c(a[2]), h_ = ms_c(a[3]), p[8];
            if (w_ <= 0 || h_ <= 0) break;
            ms_box_corners(x, y, w_, h_, p);
            for (int i = 0; i < 8; i++) p[i] = (p[i] + 8) >> 4;
            ms_shape(4, p, (u32)a[4]);
        } else pl_fill(ms_c(a[0]), ms_c(a[1]), ms_c(a[2]), ms_c(a[3]), ms_c(a[5]), (u32)a[4]);
        break;
    case S_GRAD: ms_grad(ms_c(a[0]), ms_c(a[1]), ms_c(a[2]), ms_c(a[3]), (u32)a[4], (u32)a[5]); break;
    case S_CIRCLE: { /* turned, it stays round */
        int r = ms_c(a[2]) > PLH / 2 ? PLH / 2 : ms_c(a[2]), x, y;
        ms_at(ms_c(a[0]), ms_c(a[1]), &x, &y);
        pl_fill(ms_c((x + 8) >> 4) - r, ms_c((y + 8) >> 4) - r, r * 2, r * 2, r, (u32)a[3]);
    } break;
    case S_TURN: ms_turn(ms_c(a[0]), ms_c(a[1]), a[2], ms_c(a[3]), ms_c(a[4])); break;
    case S_PICCORNERS: {
        int p[8];
        for (int i = 0; i < 4; i++) ms_at(ms_c(a[1 + i * 2]), ms_c(a[2 + i * 2]), &p[i * 2], &p[i * 2 + 1]);
        ms_picture_into(a[0], p, (u32)(a[9] < 0 ? 0 : a[9] > 256 ? 256 : a[9]));
    } break;
    case S_GAMECORNERS: {
        int p[8];
        for (int i = 0; i < 4; i++) ms_at(ms_c(a[3 + i * 2]), ms_c(a[4 + i * 2]), &p[i * 2], &p[i * 2 + 1]);
        return ms_game_into(a[0], a[1], a[2], 1, p, (u32)(a[11] < 0 ? 0 : a[11] > 256 ? 256 : a[11]));
    }
    case S_TRI: ms_shape(3, a, (u32)a[6]); break;
    case S_QUAD: ms_shape(4, a, (u32)a[8]); break;
    case S_LINE: {
        int x0 = ms_c(a[0]), y0 = ms_c(a[1]), x1 = ms_c(a[2]), y1 = ms_c(a[3]), wide = ms_c(a[4]);
        int dx = x1 - x0, dy = y1 - y0, length = ms_sqrt(dx * dx + dy * dy), nx, ny;
        if (!length || wide <= 0) break;
        nx = -dy * wide / length, ny = dx * wide / length;
        if (!nx && !ny) { if (dx > dy || dx < -dy) ny = 1; else nx = 1; }
        const int p[8] = {x0 - nx / 2, y0 - ny / 2, x0 + (nx - nx / 2), y0 + (ny - ny / 2), x1 + (nx - nx / 2), y1 + (ny - ny / 2), x1 - nx / 2, y1 - ny / 2};
        ms_shape(4, p, (u32)a[5]);
    } break;
    case S_PIC: {
        u32 share = (u32)(a[3] < 0 ? 0 : a[3] > 256 ? 256 : a[3]);
        if (ms_way.on && a[0] >= 0 && (u32)a[0] < pl_pack.pic_count) {
            const struct pl_picture *q = &pl_pack.pics[a[0]];
            int p[8];
            ms_box_corners(ms_c(a[1]), ms_c(a[2]), q->w, q->h, p);
            ms_picture_into(a[0], p, share);
        } else pl_draw(a[0], ms_c(a[1]), ms_c(a[2]), share);
    } break;
    case S_PICSIZE: {
        const struct pl_slot *slot = pl_get(a[0]);
        int w_ = ms_c(a[3]), h_ = ms_c(a[4]);
        if (slot && w_ > 0 && h_ > 0 && w_ <= 2 * PLW && h_ <= 2 * PLH && !pl_enough()) {
            /* a scaled point is several times the work of a copied one */
            pl_page.left -= 3 * (w_ > PLW ? PLW : w_) * (h_ > PLH ? PLH : h_);
            if (ms_way.on) {
                int p[8];
                ms_box_corners(ms_c(a[1]), ms_c(a[2]), w_, h_, p);
                ms_picture_into(a[0], p, (u32)(a[5] < 0 ? 0 : a[5] > 256 ? 256 : a[5]));
            } else pl_put_scaled(slot, &pl_pack.pics[a[0]], ms_c(a[1]), ms_c(a[2]), w_, h_, (u32)(a[5] < 0 ? 0 : a[5] > 256 ? 256 : a[5]));
        }
    } break;
    case S_PICW: return a[0] >= 0 && (u32)a[0] < pl_pack.pic_count ? pl_pack.pics[a[0]].w : 0;
    case S_PICH: return a[0] >= 0 && (u32)a[0] < pl_pack.pic_count ? pl_pack.pics[a[0]].h : 0;
    case S_TEXT: {
        const struct pl_font *font = pl_font_of(a[0]);
        const char *text = ms_string(a[1]);
        int x = ms_c(a[2]), limit = ms_c(a[5]) > 0 ? ms_c(a[5]) : PLW, wide;
        if (!*text || ms_length(text) >= MS_STRING) return x;
        wide = pl_width(font, text);
        if (wide > limit) wide = limit;
        if (a[6] == 1) x -= wide / 2;
        if (a[6] == 2) x -= wide;
        if (ms_way.on && !pl_coded(text)) {
            ms_turned_words(font, text, x, ms_c(a[3]), (u32)a[4], limit);
            return x + wide;
        }
        return pl_say(font, x, ms_c(a[3]), text, 0, (u32)a[4], limit, 0);
    }
    case S_TEXTW: { const char *s = ms_string(a[1]); return ms_length(s) < MS_STRING ? pl_width(pl_font_of(a[0]), s) : 0; }
    case S_NUM: { u32 n = 0U; if (a[0] < 0) out[n++] = '-'; (void)append_number(out, n, (u32)(a[0] < 0 ? -(s64)a[0] : a[0])); return ms_keep(out); }
    case S_GAMEPIC: {
        const struct pl_slot *slot;
        u32 item;
        int x = ms_c(a[1]), y = ms_c(a[2]), w_ = ms_c(a[3]), h_ = ms_c(a[4]);
        if (ms_way.on) {
            int p[8];
            ms_box_corners(x, y, w_, h_, p);
            return ms_game_into(a[0], w_, h_, a[5] >= 0 && a[5] <= 2 ? a[5] : 0, p, (u32)(a[7] < 0 ? 0 : a[7] > 256 ? 256 : a[7]));
        }
        if (!ms_row(a[0]) || pl_kind() == 0U || w_ <= 0 || h_ <= 0 || w_ > PLW || h_ > PLH) return 0;
        item = item_on_row((u32)a[0]);
        slot = item < ITEM_MEDIA ? pl_game_picture(item, w_, h_, a[5] >= 0 && a[5] <= 2 ? a[5] : 0, 0) : 0;
        if (!slot) return 0;
        pl_put_game(slot, x + w_ / 2, y + h_ / 2, 256, ms_c(a[6]), (u32)(a[7] < 0 ? 0 : a[7] > 256 ? 256 : a[7]));
        return 1;
    }
    case S_COUNT: return (int)current_count();
    case S_SEL: return (int)selection;
    case S_KIND: return (int)pl_kind();
    case S_DEPTH:
        if (view == VIEW_MENU) { u32 at = menu_page, n = 0U; while (at && n < 8U) at = menu_parent(at), n++; return (int)n; }
        return view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES ? 3 : 2;
    case S_HOME: return view == VIEW_MENU && !menu_page;
    case S_ROWNAME: return ms_row(a[0]) ? ms_keep(pl_row(item_on_row((u32)a[0]), 0U, &w, &value)) : 0;
    case S_ROWVALUE:
        if (!ms_row(a[0])) return 0;
        (void)pl_row(item_on_row((u32)a[0]), 0U, &w, &value);
        return value ? ms_keep(value) : 0;
    case S_ROWFAV: return ms_row(a[0]) && view != VIEW_FAVORITES && is_item_favorite(item_on_row((u32)a[0]));
    case S_ROWPIC: return ms_row_picture(a[0]);
    case S_ROWGAMES: {
        u32 item = ms_row(a[0]) ? item_on_row((u32)a[0]) : ITEM_NONE;
        return item >= ITEM_SYSTEM && item < ITEM_CATEGORY ? (int)catalog_system_entry_count(item & ITEM_INDEX) : 0;
    }
    case S_TITLE: return ms_keep(pl_bound(2, out, sizeof(out), 0U));
    case S_ROOT: {
        u32 root = pl_root();
        for (u32 i = 0U; i < menu_row_count; i++)
            if (menu_row[i] == root) return (int)i;
        return 0;
    }
    case S_DETAIL: return ms_detail(a[0]);
    case S_POSITION: return ms_keep(pl_bound(12, out, sizeof(out), 0U));
    case S_EASE: return ms_ease((u32)a[0], a[1], a[2], now);
    case S_SNAP: if ((u32)a[0] < MS_SLOTS) ms_slot[a[0]].set = 1, ms_slot[a[0]].from = ms_slot[a[0]].to = a[1], ms_slot[a[0]].ms = 0U; break;
    case S_WAKE: { /* something keeps moving: ask again in this many ms */
        u64 at = now + (u32)(a[0] < 16 ? 16 : a[0]);
        if (now - ms_pressed_ms < MS_IDLE_MS && (!ms_wake_at || at < ms_wake_at)) ms_wake_at = at;
    } break;
    case S_AGE: return (int)(now - ms_changed_ms < 1000000U ? now - ms_changed_ms : 1000000U);
    case S_TIME: return (int)(now & 0x3fffffffU);
    case S_DIR: return pl_at.direction;
    case S_PLACE: return (int)(pl_at.place & 0x7fffffffU);
    case S_HOUR: return (int)pl_now().hour;
    case S_MINUTE: return (int)pl_now().minute;
    case S_MONTH: return (int)pl_now().month;
    case S_DAY: return (int)pl_now().day;
    case S_WEEKDAY: { struct pl_date d = pl_now(); return (int)((pl_days(d.year, d.month, d.day) + 4) % 7); }
    case S_BATTERY: return (int)battery_percent;
    case S_CHARGING: return charging_state != 0;
    case S_SIN: return ms_sin(a[0]);
    case S_COS: return ms_sin((int)((u32)a[0] + 256U));
    case S_SQRT: return ms_sqrt(a[0]);
    case S_RAND: return ms_random((u32)a[0]);
    case S_CLOUD: ms_cloud(a); break;
    case S_PLAYED: return ms_row_played(a[0]);
    case S_WAVE: {
        int far = ms_c(a[2]) > 64 ? 64 : a[2] < -64 ? -64 : ms_c(a[2]);
        if (far && ms_c(a[3]) > 0) ms_effect(PL_WAVE, ms_c(a[0]), ms_c(a[1]) > PLH ? PLH : ms_c(a[1]), far, ms_c(a[3]), (int)((u32)a[4] & 1023U), 0U);
    } break;
    case S_MIRROR:
        if (a[2] > 0) ms_effect(PL_MIRROR, ms_c(a[0]), ms_c(a[1]) > PLH ? PLH : ms_c(a[1]), 0, 0, 0, (u32)(a[2] > 256 ? 256 : a[2]));
        break;
    case S_PLAYEDALL: return ms_read_played() ? (int)(ms_played_all / 60U > 100000000U ? 100000000U : ms_played_all / 60U) : 0;
    case S_ABS: return a[0] < 0 ? (int)(0U - (u32)a[0]) : a[0];
    case S_MIN: return a[0] < a[1] ? a[0] : a[1];
    case S_MAX: return a[0] > a[1] ? a[0] : a[1];
    case S_CLAMP: return a[0] < a[1] ? a[1] : a[0] > a[2] ? a[2] : a[0];
    case S_MIX: { int s = a[2] < 0 ? 0 : a[2] > 256 ? 256 : a[2]; return (int)pl_between((u32)a[0], (u32)a[1], (u32)s); }
    case S_ALPHA: return (int)ms_fade((u32)a[0], a[1]);
    case S_DOTS: { /* one row of a letter of the menu's own 5x7, five bits, the left one highest */
        char c = (char)a[0];
        if (c >= 'a' && c <= 'z') c = (char)(c - 32);
        if (c < ' ' || c > 'Z' || a[1] < 0 || a[1] > 6) return 0;
        return font[c - ' '].row[a[1]];
    }
    case S_CHAR: { const char *s = ms_string(a[0]); return a[1] >= 0 && a[1] < (int)ms_length(s) ? (u8)s[a[1]] : 0; }
    case S_LEN: return (int)ms_length(ms_string(a[0]));
    case S_CHAROF: { /* that one character as a string of its own */
        int c = 0;
        const char *s = ms_string(a[0]);
        if (a[1] >= 0 && a[1] < (int)ms_length(s)) c = (u8)s[a[1]];
        out[0] = (char)c, out[1] = 0;
        return ms_keep(out);
    }
    case S_SYSTEMS: return view == VIEW_SYSTEMS;
    default: break;
    }
    return 0;
}

/* 1: it ran to its end. 0: it was stopped. */
static int ms_run(u32 pc, u64 now) {
    static int stack[MS_STACK];
    static struct { u32 pc, base; } call[MS_CALLS];
    u32 sp = 0U, base = 0U, depth = 0U;
    u32 tick = 0U;
    int fuel = ms_fuel; /* kept here while it runs: it is counted at every step */
#define MS_NEED(n) do { if (sp < (n)) return 0; } while (0)
#define MS_PUSHV(v) do { int value_ = (v); if (sp >= MS_STACK) return 0; stack[sp++] = value_; } while (0)
#define MS_BINARY(expr) do { MS_NEED(2U); int b = stack[--sp], a = stack[sp - 1U]; stack[sp - 1U] = (expr); } while (0)
    for (;;) {
        u32 word, op;
        int arg;
        if (pc >= ms.words || --fuel < 0) return 0;
        if (!(++tick & 1023U) && boot_ms() > ms_deadline) return ms_late = 1, 0;
        word = ms.code[pc++], op = word & 255U, arg = (int)word >> 8;
        switch (op) {
        case MS_PUSH: MS_PUSHV(arg); break;
        case MS_WIDE: if (pc >= ms.words) return 0; MS_PUSHV((int)ms.code[pc++]); break;
        case MS_LOADG: MS_PUSHV((u32)arg < ms.globals ? ms_global[arg] : 0); break;
        case MS_STOREG: MS_NEED(1U); sp--; if ((u32)arg < ms.globals) ms_global[arg] = stack[sp]; break;
        case MS_LOADL: if (base + (u32)arg >= sp) return 0; MS_PUSHV(stack[base + (u32)arg]); break;
        case MS_STOREL: MS_NEED(1U); sp--; if (base + (u32)arg >= sp) return 0; stack[base + (u32)arg] = stack[sp]; break;
        case MS_LOADX: case MS_STOREX: { /* an array: the next word is its length */
            u32 length, at;
            if (pc >= ms.words) return 0;
            length = ms.code[pc++];
            if (op == MS_LOADX) {
                MS_NEED(1U);
                at = (u32)stack[sp - 1U];
                stack[sp - 1U] = at < length && (u32)arg + at < ms.globals ? ms_global[(u32)arg + at] : 0;
            } else {
                MS_NEED(2U);
                sp -= 2U, at = (u32)stack[sp];
                if (at < length && (u32)arg + at < ms.globals) ms_global[(u32)arg + at] = stack[sp + 1U];
            }
        } break;
        case MS_ADD: MS_BINARY((int)((u32)a + (u32)b)); break;
        case MS_SUB: MS_BINARY((int)((u32)a - (u32)b)); break;
        case MS_MUL: MS_BINARY((int)((u32)a * (u32)b)); break;
        case MS_DIV: MS_BINARY(b == 0 ? 0 : b == -1 ? (int)(0U - (u32)a) : a / b); break;
        case MS_MOD: MS_BINARY(b == 0 || b == -1 ? 0 : a % b); break;
        case MS_AND: MS_BINARY(a & b); break;
        case MS_OR: MS_BINARY(a | b); break;
        case MS_XOR: MS_BINARY(a ^ b); break;
        case MS_SHL: MS_BINARY((int)((u32)a << (b & 31))); break;
        case MS_SHR: MS_BINARY(a >> (b & 31)); break;
        case MS_EQ: MS_BINARY(a == b); break;
        case MS_NE: MS_BINARY(a != b); break;
        case MS_LT: MS_BINARY(a < b); break;
        case MS_LE: MS_BINARY(a <= b); break;
        case MS_GT: MS_BINARY(a > b); break;
        case MS_GE: MS_BINARY(a >= b); break;
        case MS_NEG: MS_NEED(1U); stack[sp - 1U] = (int)(0U - (u32)stack[sp - 1U]); break;
        case MS_NOT: MS_NEED(1U); stack[sp - 1U] = !stack[sp - 1U]; break;
        case MS_INV: MS_NEED(1U); stack[sp - 1U] = ~stack[sp - 1U]; break;
        case MS_JMP: pc = (u32)arg; break;
        case MS_JZ: MS_NEED(1U); if (!stack[--sp]) pc = (u32)arg; break;
        case MS_CALL: /* the arguments are on the stack; MS_ENTER says how many */
            if (depth >= MS_CALLS) return 0;
            call[depth].pc = pc, call[depth].base = base, depth++, pc = (u32)arg;
            break;
        case MS_ENTER: { /* arguments | locals << 12 */
            u32 args = (u32)arg & 4095U, locals = (u32)arg >> 12;
            if (sp < args || locals > MS_STACK) return 0;
            base = sp - args;
            for (u32 i = 0U; i < locals; i++) MS_PUSHV(0);
        } break;
        case MS_RET: { /* the value on top goes back */
            int result;
            MS_NEED(1U);
            result = stack[sp - 1U];
            if (!depth) return ms_fuel = fuel, 1;
            sp = base, depth--, pc = call[depth].pc, base = call[depth].base;
            MS_PUSHV(result);
        } break;
        case MS_POP: MS_NEED(1U); sp--; break;
        case MS_SYS: {
            u32 id = (u32)arg & 255U, count = (u32)arg >> 8;
            int result;
            if (id >= sizeof(ms_arity) || count != ms_arity[id] || sp < count) return 0;
            sp -= count, ms_fuel = fuel - 40;
            result = ms_call_out(id, stack + sp, now);
            fuel = ms_fuel; /* it takes what it cost */
            if (!(++tick & 63U) && boot_ms() > ms_deadline) return ms_late = 1, 0;
            MS_PUSHV(result);
        } break;
        default: return 0;
        }
    }
#undef MS_NEED
#undef MS_PUSHV
#undef MS_BINARY
}

/* One frame of the theme's own. 0: nothing to show; it is stopped when
 * ms.failed, else it was only late and is asked again. */
static int ms_frame(u64 now) {
    ms_dynamic_used = 0U, ms_wake_at = 0U, ms_moving = 0;
    ms_fuel = MS_FUEL, ms_deadline = boot_ms() + (u64)ms_most; /* for init and the frame together */
    ms_way.on = 0;
    ms_late = 0;
    if (!ms.started) {
        ms.started = 1;
        if (!ms_run(ms.init, now)) {
            if (ms_late) ms.started = 0; /* from the beginning next time */
            else ms.failed = 1;
        }
    }
    if (!ms_late && !ms_run(ms.entry, now) && !ms_late) ms_stopped = 1, ms.failed = 1;
    if (ms_late) {
        if (++ms_lates >= MS_LATE_MOST) ms_stopped = 1, ms.failed = 1;
        ms_wake_at = now + 30U, ms_moving = 0;
        return 0;
    }
    ms_lates = 0U;
    return !ms.failed;
}

/* The program's "columns": 0 a list (Up and Down, as the menu does), 1 a row
 * (Left and Right), more a grid. The compiler puts it first. */
static int ms_move(u32 code, int *direction, u32 *steps) {
    int columns = ms.globals && !ms.failed ? ms_global[0] : 0;
    u32 count = current_count(), step = 1U;
    int sideways = code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT;
    if (columns < 1 || columns > 64 || (columns == 1 && !sideways)) return 0;
    *direction = code == BTN_DPAD_LEFT || code == BTN_DPAD_UP ? -1 : 1;
    if (columns > 1 && !sideways) {
        step = (u32)columns;
        if (*direction < 0 && selection < step) step = 0U;
        else if (*direction > 0 && selection + step >= count) step = selection / step == (count ? count - 1U : 0U) / step ? 0U : count - 1U - selection;
    }
    *steps = step;
    return 1;
}
