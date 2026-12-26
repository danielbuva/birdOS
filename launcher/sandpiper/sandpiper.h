/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Sandpiper: the menu as a shore (apps/sandpiper/README.md). On Home the last
 * games played lie as photos on the sand over a trail, and each part of the menu
 * is a shell on the tide line; in a list every row is a photo, the chosen one
 * taller, its name and facts over the sea. Nothing moves at rest. */

#define INK_PAPER 0xfffaf0U
#define INK_TEXT 0x3b2c17U
#define INK_SOFT 0x7d6035U
#define INK_BACK 0xfff3dcU
#define INK_HUE 0xd4603fU
#define LK_MS 130U
#define LK_RADIUS 8
#define LK_WORKS /* it reads the pictures on its photos itself */
/* The hints stand on the bare sand. */
#define INK_OWN_FOOT
#define FOOT_WORD 0x5a4424U
#define FOOT_DISC 0x5a4424U
#define FOOT_LETTER 0xfff3dcU
#define FOOT_TEXT 0x5a4424U
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"

#define SP_SAND 0xf1dcb4U
#define SP_PRINT 0x785a32U
#define SP_SEA 0x5fb3bdU
#define SP_DEEP 0x153c42U

/* Sky, sea and sand never move: painted once and kept. */
static void sp_paint_shore(void) {
    fk_gradient(0, 0, FW, 90, 0xc8e8ecU, 0xb6dde5U);
    fk_gradient(0, 90, FW, 156, 0x51a5b3U, 0x6cbfc3U);
    fk_gradient(0, 150, FW, FH, 0xefd8aeU, 0xf4e1bcU);
    fn_grain(0, 150, FW, FH, 4);
}

static void sp_shore(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (!painted) {
        sp_paint_shore();
        for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
        painted = 1;
        return;
    }
    for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
}

/* The edge of the sea: one scalloped line of foam, which runs a little along
 * the beach with each press. */
static void sp_surf(int phase) {
    int shift = (phase % 60 + 60) % 60;
    /* No scallop comes above 150: that much is one band, filled along its rows. */
    ink_fill(0, 138, FW, 150, 0xe9f7f5U, 256U);
    for (int x = 0; x < FW; x++) {
        int u = (x + shift) % 60 - 30;
        int edge = 150 + 9 * (900 - u * u) / 900;
        ink_fill(x, 150, x + 1, edge, 0xe9f7f5U, 256U);
        ink_fill(x, edge, x + 1, edge + 1, 0xe9f7f5U, 128U);
        ink_fill(x, edge + 2, x + 1, edge + 5, 0x8a6c44U, 34U);
    }
}

/* A scallop as the sketch has it: a half round, drawn to a point below, ribbed. */
static void sp_shell(int x, int y, int r, u32 tone) {
    u32 rib = ink_mix(tone, 0x000000U, 52U), lit = ink_mix(tone, 0xffffffU, 60U);
    int p[3][2] = {{x - r, y}, {x + r, y}, {x, y + r * 6 / 10}};
    ink_end = y;
    ink_disc((float)x, (float)y, (float)r, tone);
    ink_disc((float)x - (float)r * 0.18f, (float)y - (float)r * 0.18f, (float)r * 0.62f, ink_mix(tone, 0xffffffU, 26U));
    ink_end = FH;
    fk_poly(p, 3, tone, 256U);
    for (int k = -2; k <= 2; k++) {
        int tx = x + k * r * 4 / 10, ty = y - r * 3 / 4 + (k < 0 ? -k : k) * r * 15 / 100;
        fn_line(x, y + r / 2, tx, ty, rib, 256U);
        fn_line(x + 1, y + r / 2, tx + 1, ty, rib, 160U);
        fn_line(x - 1, y + r / 2, tx - 1, ty, lit, 110U);
    }
}

/* The trail: small prints, left and right by turns. */
static void sp_prints(int x0, int x1, int y, int shift) {
    int step = 21, at = x0 + ((shift % (step * 2)) + step * 2) % (step * 2) - step * 2;
    for (int x = at, k = 0; x < x1; x += step, k++) {
        if (x < x0) continue;
        int cy = y + (k & 1 ? 9 : -9);
        ink_box(x - 6, cy - 4, x + 6, cy + 4, 4, 0xc9ab79U);
    }
}

/* ---- the pictures on the photos ---- */

#define SP_WIDE 180
#define SP_HIGH 144
#define SP_SLOTS 9

static struct sp_slot {
    u32 item, used; /* item + 1; 0: empty */
    u32 w, h;       /* 0: the game has no picture */
    u32 pixels[SP_WIDE * SP_HIGH];
} sp_slot[SP_SLOTS];
static u32 sp_stamp;

static struct sp_slot *sp_find(u32 item) {
    for (u32 i = 0U; i < SP_SLOTS; i++)
        if (sp_slot[i].item == item + 1U) return &sp_slot[i];
    return 0;
}

/* The game whose picture is wanted next, ITEM_NONE where all are here. */
static u32 sp_next(void) {
    if (view == VIEW_MENU && !menu_page) {
        for (u32 i = 0U; i < 3U && i < recent_shown(); i++)
            if (recent_items[i] < ITEM_MEDIA && !sp_find(recent_items[i])) return recent_items[i];
        return ITEM_NONE;
    }
    if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH) return ITEM_NONE;
    static const int near[] = {0, 1, -1, 2, 3};
    u32 count = current_count();
    for (u32 k = 0U; k < 5U; k++) {
        int row = (int)selection + near[k];
        if (row < 0 || row >= (int)count) continue;
        u32 item = item_on_row((u32)row);
        if (item < ITEM_MEDIA && !sp_find(item)) return item;
    }
    return ITEM_NONE;
}

/* One game's picture, fitted into the slot used longest ago. */
static void sp_load(u32 item) {
    struct sp_slot *slot = &sp_slot[0];
    u32 w = 0U, h = 0U;
    for (u32 i = 1U; i < SP_SLOTS; i++)
        if (sp_slot[i].used < slot->used) slot = &sp_slot[i];
    slot->item = item + 1U;
    slot->used = ++sp_stamp;
    slot->w = slot->h = 0U;
    if (!look_read_picture(item, 0, picture_blocks, &w, &h) || w < 4U || h < 4U || w > 288U || h > 272U)
        return;
    art_draw(fk_scratch.art, w, picture_blocks, w, h);
    u32 wide = SP_WIDE, high = h * SP_WIDE / w;
    if (high > SP_HIGH) high = SP_HIGH, wide = w * SP_HIGH / h;
    for (u32 y = 0U; y < high; y++)
        for (u32 x = 0U; x < wide; x++) {
            const u32 *a = fk_scratch.art + (y * h / high) * w + x * w / wide;
            u32 right = (x * w / wide) + 1U < w, down = (y * h / high) + 1U < h ? w : 0U;
            slot->pixels[y * SP_WIDE + x] = ink_mix(ink_mix(a[0], a[right], 96U),
                                                    ink_mix(a[down], a[down + right], 96U), 96U);
        }
    slot->w = wide, slot->h = high;
}

static int lk_wants(void) { return sp_next() != ITEM_NONE || look_about_due(); }

static int lk_work(void) {
    if (look_about_due()) {
        look_read_about();
        return 1;
    }
    u32 item = sp_next();
    if (item == ITEM_NONE) return 0;
    sp_load(item);
    return 1;
}

/* A photo: white card, its picture fitted over a mat of sea, or the row's icon. */
static void sp_photo(int x, int y, int w, int h, int foot, u32 item, u32 icon) {
    fn_shadow(x, y, x + w, y + h, 7, 10, 70U);
    ink_box(x, y, x + w, y + h, 5, INK_PAPER);
    int ax = x + 9, ay = y + 9, aw = w - 18, ah = h - 9 - foot;
    fk_gradient(ax, ay, ax + aw, ay + ah, 0xbfe3e8U, 0x93ccd2U);
    struct sp_slot *slot = item < ITEM_MEDIA ? sp_find(item) : 0;
    if (!slot || !slot->w) {
        ink_icon(x + w / 2, ay + ah / 2, icon, ah * 6 / 10 < 56 ? ah * 6 / 10 : 56, SP_DEEP);
        return;
    }
    slot->used = ++sp_stamp;
    int wide = aw, high = (int)slot->h * aw / (int)slot->w;
    if (high > ah) high = ah, wide = (int)slot->w * ah / (int)slot->h;
    int px = ax + (aw - wide) / 2, py = ay + (ah - high) / 2;
    for (int row = 0; row < high; row++) {
        const u32 *from = slot->pixels + (u32)row * slot->h / (u32)high * SP_WIDE;
        for (int at = 0; at < wide; at++)
            if (px + at >= 0 && px + at < ink_w)
                ink_to[(py + row) * ink_w + px + at] = from[(u32)at * slot->w / (u32)wide];
    }
}

static void sp_status(void) { (void)ink_status(FW - 16, 28, SP_DEEP); }

static void sp_home(const struct fk *s) {
    char words[128], name[96], behind[9][48];
    struct fk_row row;
    sp_shore();
    sp_surf(((int)s->sel * 256 - s->off) * 15 / 256);
    sp_status();
    /* Where you left off: the last three games, once the list has been read. */
    u32 recent = recent_shown() < 3U ? recent_shown() : 3U;
    if (recent)
        (void)ink_text(&sandpiper_text, 24, 30,
                       "where you left off", 0x22545cU, 300);
    for (u32 i = 0U; i < recent; i++) {
        u32 item = recent_items[i];
        const char *title = item_name(item);
        if (!title) continue;
        title = item < ITEM_SYSTEM ? ink_name(title, name, sizeof(name)) : ink_title(title, name, sizeof(name));
        int x = FW >= 720 ? 30 + (int)i * 228 : 20 + (int)i * 206;
        sp_photo(x, 168, FW >= 720 ? 204 : 188, 138, 36, item, XI_GAME);
        (void)fk_text_c(&sandpiper_note, x + (FW >= 720 ? 102 : 94), 289, title, INK_TEXT, 180);
    }
    sp_prints(42, FW - 40, 328, 0);
    if (!s->count || !fk_row(s->sel, &row)) return;
    int count = (int)s->count, wide = (FW - 36) / count;
    if (wide > 86) wide = 86;
    int x0 = (FW - count * wide) / 2;
    for (int i = 0; i < count; i++) {
        int on = i == (int)s->sel, x = x0 + i * wide + wide / 2;
        int r = wide >= 40 ? 17 : wide * 2 / 5, lift = on ? 15 * s->t / 256 : 0;
        sp_shell(x, 361 - lift, on ? r * 27 / 17 : r, on ? 0xe76f51U : 0xc9a57aU);
    }
    look_chosen(340, 438);
    (void)fk_text_c(&sandpiper_title, FW / 2, 396, row.name, INK_TEXT, FW - 80);
    /* What lies under the chosen shell, on one line. */
    u32 n = fk_behind(s->sel, behind, 8U), length = 0U;
    for (u32 i = 0U; i < n; i++) {
        for (const char *c = i ? "  \xc2\xb7  " : ""; *c && length + 1U < sizeof(words); c++) words[length++] = *c;
        for (const char *c = behind[i]; *c && length + 1U < sizeof(words); c++) words[length++] = *c;
    }
    words[length] = 0;
    const char *under = n ? words : row.value;
    if (under[0]) (void)fk_text_c(&sandpiper_note, FW / 2, 427, under, 0x7d6035U, FW - 60);
}

static void sp_list(const struct fk *s) {
    char words[128], line[96], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    sp_shore();
    sp_surf(((int)s->sel * 256 - s->off) * 15 / 256);
    sp_status();
    if (!s->count) return;
    int pitch = 174, shift = s->off * pitch / 256;
    for (int k = -3; k <= 4; k++) {
        int i = (int)s->sel + k;
        if (i < 0 || i >= (int)s->count) continue;
        int x = 180 - (720 - FW) / 4 + k * pitch - shift;
        /* The chosen photo is the taller one. */
        int d = k * 256 - s->off, near = d < 0 ? 256 + d : 256 - d;
        if (near < 0) near = 0;
        int up = 24 * near / 256;
        if (x + 60 < 0 || x - 60 > FW || !fk_row((u32)i, &row)) continue;
        sp_photo(x - 60, 198 - up, 120, 138 + up, 9, item_on_row((u32)i), row.icon);
        if (row.star) ink_icon(x + 46, 212 - up, XI_STAR, 22, INK_HUE);
        (void)fk_text_c(&sandpiper_note, x, 362, row.name, k ? 0x7d6035U : INK_TEXT, pitch - 14);
    }
    sp_prints(0, FW, 396, -((int)s->sel * 58) + s->off * 58 / 256);
    if (!fk_row(s->sel, &row)) return;
    (void)ink_text(&sandpiper_title, 24, 44, row.name, SP_DEEP, FW - 200);
    int is_game = fk_game(&game);
    if (is_game) {
        u32 n = 0U;
        const char *facts[5] = {game.system, game.year, game.players[0] ? ink_note(game.players, words, sizeof(words)) : "",
                                game.genre, game.maker};
        for (u32 f = 0U; f < 5U; f++) {
            if (!facts[f][0]) continue;
            for (const char *c = n ? " \xc2\xb7 " : ""; *c && n + 1U < sizeof(line); c++) line[n++] = *c;
            for (const char *c = facts[f]; *c && n + 1U < sizeof(line); c++) line[n++] = *c;
        }
        line[n] = 0;
        (void)ink_text(&sandpiper_note, 24, 76, line, SP_DEEP, FW - 48);
    } else if (row.value[0]) {
        (void)ink_text(&sandpiper_note, 24, 76, row.value, SP_DEEP, FW - 48);
    } else {
        u32 n = fk_behind(s->sel, behind, 8U);
        int x = 24;
        for (u32 i = 0U; i < n && x < FW - 140; i++)
            x = ink_text(&sandpiper_note, x, 76, behind[i], SP_DEEP, 200) + 22;
    }
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    (void)fk_text_r(&sandpiper_note, FW - 24, 425, words, INK_TEXT, 140);
}

static void ink_own_foot(void) {
    fk_gradient(0, 0, INK_SW, INK_SH - INK_FOOT, 0xf4e1bcU, 0xf4e1bcU);
}

static void lk_draw(const struct fk *s) {
    if (s->home) sp_home(s);
    else sp_list(s);
}

static void lk_start(void) {
    sp_shore();
    sp_surf(0);
    sp_prints(42, FW - 40, 328, 0);
}
