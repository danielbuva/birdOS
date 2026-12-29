/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pipit: the card's library as a game shop walked in first person
 * (apps/pipit/README.md). Home is the shop: every console has its shelves, its
 * games on them in boxes of the shape they came in, and each other part of the
 * menu has a corner. A list of games is a box in your hand, in front of its
 * shelf. Everything else is read off a card held over the room. Nothing moves
 * unless a button is held or something is on its way. Part of bird-launcher.c. */

static u32 px_glyph(char c, int row) { return find_glyph(c)->row[row]; }
#include "psx.h"
#include "shop3d.h"
#include "door.generated.h"
struct xmb_glyph { unsigned int at; unsigned char width, height, advance; signed char left, top; };
struct ink_font { const struct xmb_glyph *glyphs; const unsigned char *bits; int ascent, old_scale; };
#include "assets.generated.h"
#include "read.h"

#define PP_MS 33U            /* a frame while something moves, at the most */
#define PP_SMOOTH_MS 16U     /* and in a library this small, */
#define PP_SMOOTH_GAMES 2000U /* where a frame is drawn in time for every refresh */
#define PP_DAWN_MS 160U      /* the lights coming up */
#define PP_DARK_MS 3000U     /* and on without the card after this */
#define PP_GLIDE_MS 280U     /* L1 and R1, and from box to box */
#define PP_TURN_MS 220U      /* a box turned over */
#define PP_LIFT_MS 220U      /* a box from its shelf to the hand, and back */
#define PP_TAP_MS 140U       /* what one tap walks */
#define PP_WALK 2.6f         /* meters a second */
#define PP_TURN 2.0f         /* radians a second */
#define PP_EYE 1.65f
#define PP_PI 3.14159265f
#define PP_VSYNC 0x40044620UL
#define PP_STICK 500
#define PP_EXIT_HOME 0x4000U /* EXIT_TO_HOME, further down in the menu */

struct pp_pose { float x, z, yaw, pitch; };

static struct {
    struct pp_pose me, from, to, at; /* feet on Home; where a move goes; what is drawn */
    u64 next, walked, glide, turned, until[4];
    u64 shop;                      /* what the shop was built for */
    int spot, stick_x, stick_y;
    u32 game;                      /* the box looked at on Home, or SH_NO_GAME */
    u32 held;                      /* the game in the hand, or SH_NO_GAME */
    u8 back, reading, built, seen, redraw;
    u32 view, page, place, sel;
    u32 out;          /* the box off its shelf, or SH_NO_GAME */
    int quad;         /* where it stood: the shelf's quad, or -1 */
    u64 fly;          /* on its way, since then */
    u8 home, made;    /* going back; the room behind it is drawn */
    float angle;      /* how it was turned in the hand */
    u8 lit;          /* the card's library is in the shop */
    u64 dawn, first; /* the lights coming up; the first picture */
} pp;

/* Standing where the game began, nothing pressed yet: the view from there with
 * the lights off is kept in the program (door.generated.h), so that the first
 * picture does not wait for the store to be built. The lights come on when the
 * card's library is in the shop. */
static u8 pp_at_door;

static struct sh_library pp_lib;
static u8 pp_row_of[SH_KINDS], pp_stand_row[4];
static u32 pp_system_of[SH_CONSOLES];
static u32 pp_full[720 * 480] __attribute__((aligned(16)));
static u32 pp_shown[PX_W * PX_H] __attribute__((aligned(16)));
static u8 pp_shown_right;

static float pp_abs(float v) { return v < 0.0f ? -v : v; }
static float pp_clamp(float v, float low, float high) { return v < low ? low : v > high ? high : v; }

/* ---- what things are called ---- */

static int pp_is_name(u32 item) { /* from the card, not one of the menu's words */
    return item < ITEM_NODE || item >= ITEM_SYSTEM;
}
static const char *pp_name(u32 item) {
    const char *name = item == ITEM_NONE ? 0 : item_name(item);
    return name ? name : "";
}
static const char *pp_title(u32 game) { return catalog_entry_name(game); }

/* A setting or a fact: its name, and its value in *value. */
static const char *pp_value(u32 item, char *name, u32 room, const char **value) {
    const char *full = pp_name(item);
    const struct menu_node *node;
    const char *text;
    u32 n = 0U;
    *value = 0;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return full;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return full;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return full;
    text += string_length(node->label) < string_length(text) ? string_length(node->label) : 0U;
    while (*text == ' ' || *text == ':') text++;
    *value = text;
    for (; node->label[n] && n + 1U < room; n++) name[n] = node->label[n];
    name[n] = 0;
    return name;
}

static char *pp_upper(char *out, u32 room, const char *text) {
    u32 n = 0U;
    for (; text[n] && n + 1U < room; n++)
        out[n] = text[n] >= 'a' && text[n] <= 'z' ? (char)(text[n] - 32) : text[n];
    out[n] = 0;
    return out;
}

/* ---- the shop, built from the card and from Home's rows ---- */

static u64 pp_signature(void) {
    u64 sum = (u64)catalog.id_a ^ (u64)catalog.entry_count << 40;
    for (u32 row = 0U; row < menu_row_count; row++) sum = sum * 1099511628211ULL ^ menu_row[row];
    return sum ^ 1ULL;
}

static u32 pp_kind_of(u32 node) {
    switch (node) {
    case MENU_NODE_PLAY: return SH_AT_SEARCH;
    case MENU_NODE_LISTEN: return SH_AT_LISTEN;
    case MENU_NODE_READ: return SH_AT_READ;
    case MENU_NODE_WATCH: return SH_AT_WATCH;
    case MENU_NODE_CREATE: return SH_AT_CREATE;
    case MENU_NODE_TOOLS: return SH_AT_TOOLS;
    case MENU_NODE_RECENT: return SH_AT_NEW;
    case MENU_NODE_MANAGE: return SH_AT_COUNTER;
    case MENU_NODE_QUIT: return SH_AT_DOOR;
    default: return SH_AT_STAND;
    }
}

/* Only on Home: the rows are Home's then. */
static int pp_home(void) { /* Home's rows: which corners the store has */
    int play = 0;
    pp_lib.consoles = 0U, pp_lib.corners = 0U, pp_lib.stands = 0U, pp_lib.title = pp_title;
    for (u32 row = 0U; row < menu_row_count; row++) {
        u32 item = item_on_row(row), kind = SH_AT_STAND;
        if (menu_row[row] >= HOME_TILE_FIRST) {
            play |= item != ITEM_NONE && (item < ITEM_MEDIA || (item >= ITEM_SYSTEM && item < ITEM_CATEGORY));
        } else {
            kind = pp_kind_of(menu_row[row]);
            play |= menu_row[row] == MENU_NODE_PLAY;
        }
        if (kind == SH_AT_STAND) {
            if (pp_lib.stands >= 4U) continue;
            pp_stand_row[pp_lib.stands] = (u8)row;
            pp_lib.stand[pp_lib.stands++] = pp_name(item);
        } else {
            pp_row_of[kind] = (u8)row;
            pp_lib.label[kind] = pp_name(item);
        }
        pp_lib.corners |= 1U << kind;
    }
    return play;
}

static void pp_build(void) {
    u64 sum = pp_signature();
    if (pp.built && pp.shop == sum) return;
    pp.shop = sum, pp.built = 1U;
    pp.out = SH_NO_GAME, pp.home = pp.made = 0U, pp.fly = 0U; /* every box in its place */
    int play = pp_home();
    for (u32 i = 0U; play && i < catalog.system_count && pp_lib.consoles < SH_CONSOLES; i++) {
        if (!catalog_system_entry_count(i)) continue;
        u32 c = pp_lib.consoles++;
        pp_system_of[c] = i;
        pp_lib.console[c].name = catalog_system_name(i);
        pp_lib.console[c].first = catalog_system_first(i);
        pp_lib.console[c].games = catalog_system_entry_count(i);
    }
    sh_build(&pp_lib);
    pp_shown_right = 0U;
}

static int pp_free(float x, float z) {
    if (x < -4.2f || x > 4.2f || z < 0.45f || z > sh_deep - 0.45f) return 0;
    for (u32 i = 0U; i < sh_solids; i++)
        if (x > sh_solid[i].x0 && x < sh_solid[i].x1 && z > sh_solid[i].z0 && z < sh_solid[i].z1) return 0;
    return 1;
}

/* The place in front of the eyes, and the very box if one is near the middle. */
static void pp_look_for(void) {
    float sin = px_sin(pp.me.yaw), cos = px_sin(pp.me.yaw + PP_PI / 2), best = 0.0f;
    pp.spot = -1, pp.game = SH_NO_GAME;
    for (u32 i = 0U; i < sh_spots; i++) {
        float dx = sh_spot[i].tx - pp.me.x, dz = sh_spot[i].tz - pp.me.z;
        float ahead = dx * sin + dz * cos, side = pp_abs(dx * cos - dz * sin), mark;
        if (ahead < 0.2f || ahead > 7.0f || side > ahead * 0.6f) continue;
        mark = 3.0f - side / ahead * 3.0f - ahead * 0.2f;
        if (mark > best) best = mark, pp.spot = (int)i;
    }
    float near = 2.4f;
    for (u32 i = 0U; i < sh_quads; i++) {
        if (sh_box_game[i] == SH_NO_GAME || !pp_lib.consoles || !pp.lit) continue;
        float dx = (sh_quad[i].p[0].x + sh_quad[i].p[2].x) * 0.5f - pp.me.x;
        float dz = (sh_quad[i].p[0].z + sh_quad[i].p[2].z) * 0.5f - pp.me.z;
        float dy = (sh_quad[i].p[0].y + sh_quad[i].p[2].y) * 0.5f - PP_EYE;
        float ahead = dx * sin + dz * cos, side = pp_abs(dx * cos - dz * sin);
        if (ahead < 0.2f || ahead > near || side > ahead * 0.12f + 0.05f || pp_abs(dy + ahead * 0.06f) > 0.14f)
            continue;
        near = ahead, pp.game = sh_box_game[i];
        /* its console's place */
        for (u32 k = 0U; k < sh_spots; k++)
            if (sh_spot[k].kind == SH_AT_CONSOLE && sh_spot[k].arg == sh_box_console[i]) pp.spot = (int)k;
    }
}

/* The corner in front becomes Home's chosen row, so that A opens it. */
static void pp_choose(void) {
    u32 row = selection;
    if (pp.spot < 0) return;
    const struct sh_spot *s = &sh_spot[pp.spot];
    if (s->kind == SH_AT_CONSOLE) row = pp_lib.corners >> SH_AT_SEARCH & 1U ? pp_row_of[SH_AT_SEARCH] : selection;
    else row = s->kind == SH_AT_STAND ? pp_stand_row[s->arg] : pp_row_of[s->kind];
    if (row == selection || row >= current_count()) return;
    selection = row;
    preserve_early_handoff_state();
}

/* Where to stand with a game's box in hand: in front of its place on the shelf. */

/* ---- the box in the hand ---- */

#define PP_FRONT 160
static u32 pp_front_px[PP_FRONT * PP_FRONT], pp_back_px[PP_FRONT * PP_FRONT], pp_spine_px[20 * PP_FRONT];
static struct px_tex pp_front_tex, pp_back_tex, pp_spine_tex;
static u8 pp_blocks[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT / 2U];
static u32 pp_art[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
static u32 pp_art_w, pp_art_h;       /* the held game's picture in pp_blocks' size */
static struct art_about pp_about;
static int pp_has_about;
static u32 pp_held_shape;

/* Into a box front from a picture, each dot the mean of what it covers. */
static void pp_shrink(const struct px_tex *t, const u32 *from, u32 fw, u32 fh) {
    for (u32 y = 0U; y < t->h; y++)
        for (u32 x = 0U; x < t->w; x++) {
            u32 r = 0U, g = 0U, b = 0U, n = 0U;
            u32 v0 = y * fh / t->h, u0 = x * fw / t->w;
            for (u32 v = v0; v < (y + 1U) * fh / t->h || v == v0; v++)
                for (u32 u = u0; u < (x + 1U) * fw / t->w || u == u0; u++) {
                    u32 tone = from[v * fw + u];
                    r += tone >> 16 & 255U, g += tone >> 8 & 255U, b += tone & 255U, n++;
                }
            t->px[y * t->w + x] = (r / n) << 16 | (g / n) << 8 | b / n;
        }
}

static void pp_fact(char *out, u32 room, const char *from, u32 length) {
    u32 n = 0U;
    for (; n < length && from[n] && n + 1U < room; n++) out[n] = from[n];
    out[n] = 0;
}

static struct { char year[6], maker[41], genre[29], players[4], system[32]; } pp_facts;

static void pp_take(u32 game) {
    if (pp.held == game) return;
    pp.held = game, pp.back = 0U, pp.turned = 0U;
    pp_art_w = pp_art_h = 0U, pp_has_about = 0;
    u32 system = catalog_entry_system(game), shape = sh_shape_of(catalog_system_name(system));
    const struct sh_shape *s = &sh_shapes[shape];
    pp_held_shape = shape;
    u32 w = s->w >= s->h ? PP_FRONT : (u32)((float)PP_FRONT * s->w / s->h);
    u32 h = s->w >= s->h ? (u32)((float)PP_FRONT * s->h / s->w) : PP_FRONT;
    pp_front_tex = (struct px_tex){pp_front_px, (u16)w, (u16)h};
    const struct art_entry *entry = entry_of_game(game);
    if (entry && entry->width && entry->height &&
        read_exact(art_pix_fd, pp_blocks, art_bytes(entry->width, entry->height), art_offset(entry, 0)) == 0) {
        pp_art_w = entry->width, pp_art_h = entry->height;
        art_draw(pp_art, pp_art_w, pp_blocks, pp_art_w, pp_art_h);
        pp_shrink(&pp_front_tex, pp_art, pp_art_w, pp_art_h);
    } else { /* a plain box, its title twice as large as on the shelf */
        static u32 small[80 * 80];
        struct px_tex t = {small, (u16)(w / 2U), (u16)(h / 2U)};
        sh_plain(&t, game, catalog_entry_name(game), shape);
        for (u32 y = 0U; y < h; y++)
            for (u32 x = 0U; x < w; x++) pp_front_px[y * w + x] = small[y / 2U * t.w + x / 2U];
    }
    if (entry && entry->about && read_exact(art_pix_fd, &pp_about, sizeof(pp_about), (u64)entry->about * ART_UNIT) == 0) {
        pp_has_about = 1;
        pp_about.text[sizeof(pp_about.text) - 1U] = 0; /* a damaged one has no end */
    }
    pp_facts.year[0] = pp_facts.players[0] = pp_facts.maker[0] = pp_facts.genre[0] = 0;
    if (pp_has_about) {
        if (pp_about.year) pp_facts.year[append_number(pp_facts.year, 0U, pp_about.year % 10000U)] = 0;
        if (pp_about.players) pp_facts.players[append_number(pp_facts.players, 0U, pp_about.players % 100U)] = 0;
        pp_fact(pp_facts.maker, sizeof(pp_facts.maker), pp_about.developer, sizeof(pp_about.developer));
        pp_fact(pp_facts.genre, sizeof(pp_facts.genre), pp_about.genre, sizeof(pp_about.genre));
    }
    pp_fact(pp_facts.system, sizeof(pp_facts.system), catalog_system_name(system), 31U);

    /* The back, ours: the title and what the card knows of the game. */
    u32 tone = sh_shade(s->tone, -40);
    pp_back_tex = (struct px_tex){pp_back_px, (u16)w, (u16)h};
    sh_fill(&pp_back_tex, 0, 0, (int)w, (int)h, tone);
    sh_fill(&pp_back_tex, 0, 0, (int)w, 4, sh_band_of(game));
    char line[48];
    u32 room = (w - 21U) / 6U;
    pp_upper(line, room + 1U < sizeof(line) ? room + 1U : sizeof(line), catalog_entry_name(game));
    px_write(pp_back_px, (int)w, (int)h, 16, 9, line, 0xfff0c0, 1);
    sh_fill(&pp_back_tex, 16, 20, (int)w - 21, 1, sh_shade(tone, 90));
    const char *const fact[4] = {pp_facts.year, pp_facts.maker, pp_facts.genre, pp_facts.players};
    int y = 27;
    for (u32 i = 0U; i < 4U; i++) {
        if (!fact[i][0]) continue;
        pp_upper(line, room + 1U < sizeof(line) ? room + 1U : sizeof(line), fact[i]);
        px_write(pp_back_px, (int)w, (int)h, 16, y, line, 0xe0e4f0, 1);
        if (i == 3U)
            px_write(pp_back_px, (int)w, (int)h, 16 + (int)string_length(line) * 6 + 6, y,
                     pp_facts.players[0] == '1' && !pp_facts.players[1] ? "PLAYER" : "PLAYERS", 0xe0e4f0, 1);
        y += 13;
    }

    pp_spine_tex = (struct px_tex){pp_spine_px, 20, (u16)h};
    sh_fill(&pp_spine_tex, 0, 0, 20, (int)h, sh_tone_of(game, shape));
    sh_fill(&pp_spine_tex, 0, 0, 20, 8, sh_band_of(game));
    pp_upper(line, sizeof(line), catalog_entry_name(game));
    for (u32 i = 0U; line[i] && 12U + i * 9U + 7U < h; i++) {
        char one[2] = {line[i], 0};
        px_write(pp_spine_px, 20, (int)h, 7, 12 + (int)i * 9, one, 0xf4f4ec, 1);
    }
}

/* ---- a frame ---- */

static int pp_in_room(void) { return view == VIEW_MENU && !menu_page; }
static int pp_in_list(void) {
    if (view != VIEW_GAMES && view != VIEW_FAVORITES && view != VIEW_RECENT && view != VIEW_COLLECTION) return 0;
    return selection < current_count() && item_on_row(selection) < ITEM_MEDIA;
}

static void pp_present(void) { px_show(fb, RG34XX_FB_STRIDE, pp_shown, &pp_shown_right); }

/* The picture onto the sharp sheet, and the sheet onto the screen. */
static void pp_sharpen(int dim) {
    for (u32 y = 0U; y < 480U; y++)
        for (u32 x = 0U; x < 720U; x++) {
            u32 c = px_screen[y / 2U * PX_W + x / 2U];
            pp_full[y * 720U + x] = dim ? (c >> 2 & 0x3f3f3fU) : c;
        }
}
static void pp_show_sharp(void) {
    for (u32 y = 0U; y < 480U; y++) {
        u32 *to = (u32 *)(fb + (u64)y * RG34XX_FB_STRIDE);
        for (u32 x = 0U; x < 720U; x++) to[x] = pp_full[y * 720U + x];
    }
    pp_shown_right = 0U;
}

static void pp_rect(int x, int y, int w, int h, u32 tone) {
    for (int j = y < 0 ? 0 : y; j < y + h && j < 480; j++)
        for (int i = x < 0 ? 0 : x; i < x + w && i < 720; i++) pp_full[j * 720 + i] = tone;
}

/* A line on the sheet: smooth where the letters are ours, the menu's own for
 * another language's codes. */
static void pp_words(int x, int y, const char *text, u32 tone, int limit, int large) {
    for (const char *c = text; *c; c++)
        if (language_byte(*c) || look_marked(text)) {
            volatile u8 *display = fb;
            fb = (volatile u8 *)pp_full;
            draw_text_limited(x, y - 20, text, 3, tone, (u32)(limit / 18));
            fb = display;
            return;
        }
    (void)rd_text(pp_full, large ? &pipit_big : &pipit_text, x, y, text, tone, limit);
}

/* How wide pp_words draws a text: the menu's own letters are all one width. */
static int pp_wide(const char *text) {
    for (const char *c = text; *c; c++)
        if (language_byte(*c) || look_marked(text)) return (int)string_length(text) * 18;
    return rd_width(&pipit_text, text);
}

/* A note under the list, on one line or broken between words onto two. */
static void pp_note(const char *note) {
    char head[31];
    u32 cut = 30U;
    if (pp_wide(note) <= 540) {
        pp_words(88, 410, note, 0x801830, 540, 0);
        return;
    }
    while (cut > 12U && note[cut] != ' ') cut--;
    for (u32 i = 0U; i < cut; i++) head[i] = note[i];
    head[cut] = 0;
    pp_words(88, 386, head, 0x801830, 540, 0);
    pp_words(88, 410, note + cut + (note[cut] == ' '), 0x801830, 540, 0);
}

/* The shop's card: what is looked at, and what the buttons do. */
static void pp_key_box(int x, int y, int w, int h, u32 tone) {
    struct px_tex screen = {px_screen, PX_W, PX_H};
    sh_fill(&screen, x, y, w, h, tone);
}
/* The price card's small hints, buttons as the person's layout names them. */
static void pp_keys(int x, int y, const char *hint, u32 tone) {
    for (u32 i = 0U; hint[i] && x < PX_W - 12; i++, x += 6) {
        char one[2] = {hint[i], 0};
        u32 ink = tone;
        if (rd_names_button(hint, i)) {
            char mark = bird_key_letter(one);
            ink = bird_key_fill(one, tone);
            if (!mark) {
                bird_key_shape(one, x + 3, y + 3, 7, ink, pp_key_box);
                continue;
            }
            one[0] = mark;
        }
        px_write(px_screen, PX_W, PX_H, x, y, one, ink, 1);
    }
}
/* A name too long for its `most` letters ends in three dots; a count after it
 * ("  3/40") stays whole. */
static void pp_cut(char *line, u32 most) {
    u32 len = string_length(line), tail = len;
    if (len <= most) return;
    for (u32 i = len; i > 2U; i--)
        if (line[i - 1U] == '/') {
            u32 from = i - 1U;
            while (from > 1U && line[from - 1U] >= '0' && line[from - 1U] <= '9') from--;
            if (line[from - 1U] == ' ' && line[from - 2U] == ' ') tail = from - 2U;
            break;
        }
    u32 keep = most - (len - tail) - 3U, at = keep;
    while (at && line[at - 1U] == ' ') at--;
    for (u32 i = 0U; i < 3U; i++) line[at++] = '.';
    for (u32 i = tail; i <= len; i++) line[at++] = line[i];
}
static void pp_mark_fill(int x, int y, int w, int h, u32 colour) { struct px_tex screen = {px_screen, PX_W, PX_H};
    sh_fill(&screen, x / 2, y / 2, (w + 1) / 2, (h + 1) / 2, colour); }

static void pp_tag(const char *name, const char *hint) {
    struct px_tex screen = {px_screen, PX_W, PX_H};
    char line[84], battery[8];
    u32 n = 0U, room = PX_W - 28U;
    sh_fill(&screen, 6, PX_H - 31, PX_W - 12, 26, 0x14141a);
    sh_fill(&screen, 5, PX_H - 33, PX_W - 12, 26, 0xe8dcb8);
    sh_fill(&screen, 5, PX_H - 33, 4, 26, 0x801830);
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        n = append_number(battery, 0U, (u32)battery_percent);
        battery[n++] = '%';
        room -= n * 6U + 6U;
    }
    room -= (u32)bar_marks_wide() / 2U;
    battery[n] = 0;
    pp_upper(line, sizeof(line), name);
    pp_cut(line, room / 6U);
    px_write(px_screen, PX_W, PX_H, 16, PX_H - 29, line, 0x201810, 1);
    pp_keys(16, PX_H - 17, pp_upper(line, 56U, hint), 0x6a5a40);
    if (n)
        px_write(px_screen, PX_W, PX_H, PX_W - 14 - (int)n * 6, PX_H - 29, battery,
                 charging_state > 0 ? 0x1c7a30 : 0x6a5a40, 1);
    (void)draw_bar_marks(pp_mark_fill, 2 * (PX_W - 14 - (int)n * 6) - (n ? 8 : 0), 420, 0x6a5a40);
}

static void pp_view_from(const struct pp_pose *p) { px_look_from(p->x, PP_EYE, p->z, p->yaw, p->pitch); }

/* How far up the lights are: 0 off, 256 on. */
static u32 pp_lift(u64 now) {
    if (!pp.lit) return 0U;
    if (!pp.dawn || now >= pp.dawn + PP_DAWN_MS) return 256U;
    return (u32)(now - pp.dawn) * 256U / PP_DAWN_MS;
}

/* The room as it stands, its lights as they are. */
static void pp_room(void) {
    u32 lift = pp_lift(boot_ms());
    sh_quiet = !pp.lit;
    pp_view_from(&pp.at);
    sh_draw();
    if (lift < 256U) px_unlit(lift);
}

static void pp_box_scene(float t, float angle);
static float pp_ease(u64 from, u64 now, u32 span);

static void pp_draw_shop(void) {
    char name[64], hint[64];
    if (pp_at_door && !pp.built && !pp.lit) {
        for (u32 i = 0U; i < PX_W * PX_H; i++) px_screen[i] = pp_door_tones[pp_door_dots[i]];
    } else {
        if (!pp.built) pp_build();
        if (pp.home) {
            pp_view_from(&pp.at);
            pp_box_scene(1.0f - pp_ease(pp.fly, boot_ms(), PP_LIFT_MS), pp.angle);
        } else {
            pp_room();
        }
    }
    const char *what = "WALK WITH THE D-PAD", *does = "L1 R1 NEXT PLACE";
    if (pp.game != SH_NO_GAME) what = catalog_entry_name(pp.game), does = "A PICK UP   L1 R1 NEXT PLACE";
    else if (pp.spot >= 0) {
        const struct sh_spot *s = &sh_spot[pp.spot];
        if (s->kind == SH_AT_CONSOLE && s->arg < pp_lib.consoles) what = pp_lib.console[s->arg].name;
        else if (s->kind == SH_AT_STAND) what = pp_lib.stand[s->arg];
        else if (s->kind != SH_AT_CONSOLE) what = pp_lib.label[s->kind];
        does = "A OPEN   L1 R1 NEXT PLACE";
    }
    if (pp_at_door) what = pp_name(item_on_row(selection)), does = "A OPEN   L1 R1 NEXT PLACE";
    /* A game among Home's rows (a games-first Home) starts with A. */
    if (pp.game == SH_NO_GAME && item_on_row(selection) < ITEM_MEDIA &&
        (pp_at_door || (pp.spot >= 0 && sh_spot[pp.spot].kind == SH_AT_STAND)))
        does = "A PLAY   L1 R1 NEXT PLACE";
    if (pending_launch.kind != PENDING_LAUNCH_NONE) what = pending_launch_name(&pending_launch);
    else if (selected_note()) what = selected_note();
    pp_upper(name, sizeof(name), what);
    pp_upper(hint, sizeof(hint), does);
    pp_tag(name, hint);
    pp_present();
}

static float pp_ease(u64 from, u64 now, u32 span) {
    float t = from && now < from + span ? (float)(u32)(now - from) / (float)span : 1.0f;
    return 1.0f - (1.0f - t) * (1.0f - t);
}

/* The room behind a box in the hand, and the same with the light on the box:
 * darker, paler and a little soft. The camera stands still while a box is
 * held, so both are made once. */
static u32 pp_clear_room[PX_W * PX_H], pp_soft_room[PX_W * PX_H];

static u32 pp_mean(u32 a, u32 b) { return ((a & 0xfefefeU) + (b & 0xfefefeU)) >> 1; }

static void pp_make_rooms(void) {
    sh_without = pp.quad;
    pp_view_from(&pp.at);
    sh_draw();
    sh_without = -1;
    for (u32 y = 0U; y < PX_H; y++) { /* soft across */
        const u32 *from = px_screen + y * PX_W;
        u32 *to = pp_clear_room + y * PX_W;
        /* Only the end pixels repeat a neighbor. Keep the same two
         * rounded averages, and leave the interior without edge checks. */
        to[0] = pp_mean(pp_mean(from[0], from[1]), from[0]);
        for (u32 x = 1U; x + 1U < PX_W; x++)
            to[x] = pp_mean(pp_mean(from[x - 1U], from[x + 1U]), from[x]);
        to[PX_W - 1U] = pp_mean(pp_mean(from[PX_W - 2U], from[PX_W - 1U]), from[PX_W - 1U]);
    }
    for (u32 y = 0U; y < PX_H; y++) { /* and down, then the light off it */
        const u32 *up = pp_clear_room + (y ? y - 1U : y) * PX_W, *at = pp_clear_room + y * PX_W,
                  *down = pp_clear_room + (y + 1U < PX_H ? y + 1U : y) * PX_W;
        for (u32 x = 0U; x < PX_W; x++) {
            u32 c = pp_mean(pp_mean(up[x], down[x]), at[x]);
            u32 r = c >> 16 & 255U, g = c >> 8 & 255U, b = c & 255U;
            u32 grey = (r * 2U + g * 5U + b) >> 3;
            r = (r + grey) * 5U >> 4, g = (g + grey) * 5U >> 4, b = (b + grey) * 5U >> 4;
            pp_soft_room[y * PX_W + x] = (r << 16 | g << 8 | b) & 0xf8f8f8U;
        }
    }
    for (u32 i = 0U; i < PX_W * PX_H; i++) pp_clear_room[i] = px_screen[i];
    pp.made = 1U;
}

/* The box's quad on the shelves as seen from here, the nearest, or -1. */
static int pp_shelf_quad(u32 game) {
    int found = -1;
    float best = 1000.0f;
    for (u32 i = 0U; i < sh_quads; i++) {
        if (sh_box_game[i] != game || !pp_lib.consoles) continue;
        float dx = (sh_quad[i].p[0].x + sh_quad[i].p[2].x) * 0.5f - pp.at.x;
        float dz = (sh_quad[i].p[0].z + sh_quad[i].p[2].z) * 0.5f - pp.at.z;
        if (dx * dx + dz * dz < best) best = dx * dx + dz * dz, found = (int)i;
    }
    return found;
}

/* Takes a box off its shelf; the one held before is back in its place. */
static void pp_lift_box(u32 game, u64 now) {
    pp_take(game);
    pp.home = 0U;
    if (pp.out == game) return;
    pp.out = game, pp.quad = pp_shelf_quad(game), pp.made = 0U;
    pp.fly = pp.seen && look_may_animate() && !saver && !menu_dim_level ? now : 0U;
}

/* The room and the box, `t` of the way from the shelf (0) to the hand (1),
 * turned `angle` there. From the shelf it goes as it is seen: across the
 * screen and growing, whatever the lens has to do meanwhile. */
static void pp_box_scene(float t, float angle) {
    const struct sh_shape *s = &sh_shapes[pp_held_shape];
    if (!pp.made) pp_make_rooms();
    u32 share = (u32)(t * 256.0f);
    for (u32 i = 0U; i < PX_W * PX_H; i++) {
        u32 a = pp_clear_room[i], b = pp_soft_room[i];
        px_screen[i] = share >= 256U ? b
                       : (((a & 0xff00ffU) * (256U - share) + (b & 0xff00ffU) * share) >> 8 & 0xff00ffU) |
                             (((a & 0xff00U) * (256U - share) + (b & 0xff00U) * share) >> 8 & 0xff00U);
    }
    pp_view_from(&pp.at);
    float sin = px_sin(pp.at.yaw), cos = px_sin(pp.at.yaw + PP_PI / 2);
    /* in the hand: the longer side 150 dots of the shop's, a little above the middle */
    float large = s->w > s->h ? s->w : s->h, held = large * PX_F * 3.0f / 150.0f;
    float u1 = 0.0f, v1 = -(pp.at.pitch - 4.0f), size1 = s->h * PX_F * 3.0f / held;
    /* on the shelf, or from below when it has no place in sight */
    float u0 = 0.0f, v0 = -(float)PX_H, size0 = size1 * 0.6f, tall = s->h, yaw0 = pp.at.yaw + angle;
    float wide = s->w;
    if (pp.quad >= 0) {
        const struct px_point *p = sh_quad[pp.quad].p;
        float dx = (p[0].x + p[2].x) * 0.5f - pp.at.x, dz = (p[0].z + p[2].z) * 0.5f - pp.at.z;
        float rx = p[1].x - p[0].x, rz = p[1].z - p[0].z, len = sh_sqrt(rx * rx + rz * rz);
        float z = dx * sin + dz * cos, high = pp_abs(p[2].y - p[0].y);
        if (z > 0.15f && len > 0.0f && high > 0.0f) {
            float outx = rz / len, outz = -rx / len; /* a quarter turn: towards who looks */
            u0 = (dx * cos - dz * sin) / z * PX_F;
            v0 = ((p[0].y + p[2].y) * 0.5f - PP_EYE) / z * PX_F;
            tall = high, wide = len, size0 = high * PX_F / z;
            yaw0 = outx > 0.5f ? -PP_PI / 2 : outx < -0.5f ? PP_PI / 2 : outz > 0.5f ? PP_PI : 0.0f;
        }
    }
    float way = pp.at.yaw + angle - yaw0;
    while (way > PP_PI) way -= 2 * PP_PI;
    while (way < -PP_PI) way += 2 * PP_PI;
    float focal = PX_F * (1.0f + 2.0f * t), size = size0 + (size1 - size0) * t;
    float h = tall + (s->h - tall) * t, z = h * focal / size;
    float x = (u0 + (u1 - u0) * t) * z / focal, y = (v0 + (v1 - v0) * t) * z / focal;
    px_focal = focal;
    sh_box(pp.at.x + x * cos + z * sin, PP_EYE + y, pp.at.z - x * sin + z * cos, yaw0, wide + (s->w - wide) * t, h,
           s->d * h / s->h, way * t, &pp_front_tex, &pp_back_tex, &pp_spine_tex);
    px_focal = PX_F;
}

static void pp_draw_box(u64 now) {
    u32 game = item_on_row(selection), count = current_count();
    pp_lift_box(game, now);
    float turn = pp_ease(pp.turned, now, PP_TURN_MS);
    float angle = pp.back ? 0.38f + (PP_PI - 0.68f) * turn : PP_PI - 0.30f - (PP_PI - 0.68f) * turn;
    if (!pp.turned) angle = pp.back ? PP_PI - 0.30f : 0.38f;
    float t = pp.fly ? pp_ease(pp.fly, now, PP_LIFT_MS) : 1.0f;
    if (pp.fly && now >= pp.fly + PP_LIFT_MS) pp.fly = 0U, t = 1.0f;
    if (pp.reading) { /* read, the box is shown flat instead */
        if (!pp.made) pp_make_rooms();
        for (u32 i = 0U; i < PX_W * PX_H; i++) px_screen[i] = pp_soft_room[i];
    } else {
        pp.angle = angle;
        pp_box_scene(t, angle);
    }
    char name[80], hint[64];
    const char *note = pending_launch.kind != PENDING_LAUNCH_NONE ? pending_launch_name(&pending_launch) : selected_note();
    u32 n = append_number(hint, 0U, selection + 1U);
    hint[n++] = '/';
    n = append_number(hint, n, count);
    hint[n] = 0;
    if (!pp.reading) {
        pp_upper(name, 64U, note ? note : catalog_entry_name(game));
        u32 at = string_length(name);
        if (at + n + 4U < sizeof(name)) {
            name[at++] = ' ', name[at++] = ' ';
            for (u32 i = 0U; i <= n; i++) name[at + i] = hint[i];
        }
        pp_tag(name, "A PLAY  L1 R1 TURN  X LOOK  Y ADD TO  B BACK");
        pp_present();
        return;
    }
    pp_sharpen(1);
    if (pp_art_w) {
        int x = 208 - (int)pp_art_w / 2, y = 196 - (int)pp_art_h / 2;
        pp_rect(x - 4, y - 4, (int)pp_art_w + 8, (int)pp_art_h + 8, 0xffd048);
        for (u32 j = 0U; j < pp_art_h; j++)
            for (u32 i = 0U; i < pp_art_w; i++) pp_full[(y + (int)j) * 720 + x + (int)i] = pp_art[j * pp_art_w + i];
    } else { /* no art: the box's front, three times as large */
        u32 w = pp_front_tex.w * 2U, h = pp_front_tex.h * 2U;
        int x = 208 - (int)w / 2, y = 196 - (int)h / 2;
        for (u32 j = 0U; j < h; j++)
            for (u32 i = 0U; i < w; i++)
                pp_full[(y + (int)j) * 720 + x + (int)i] = pp_front_px[j / 2U * pp_front_tex.w + i / 2U];
    }
    struct rd_game g = {catalog_entry_name(game), pp_facts.system, pp_facts.year, pp_facts.maker,
                        pp_facts.genre, pp_facts.players, pp_has_about ? pp_about.text : "",
                        "A  Play      B or X  Back to the box      Y  Add to"};
    rd_facts(pp_full, &g);
    pp_show_sharp();
}

/* ---- the card held over the room: every other list, and the sheets ---- */

#define PP_ROWS 8U

static void pp_card(const char *title) {
    pp_rect(70, 34, 588, 424, 0x14141a);
    pp_rect(64, 28, 588, 424, 0xeee4c4);
    pp_rect(64, 28, 588, 58, 0x801830);
    pp_words(88, 68, title, 0xfff4d8, 540, 1);
}
static void pp_line(u32 i, const char *text, const char *value, int lit, int marked) {
    int y = 98 + (int)i * 38;
    if (lit) pp_rect(76, y, 564, 34, 0x283858);
    if (marked) pp_words(82, y + 25, "*", lit ? 0xffd048 : 0x801830, 14, 0);
    pp_words(98, y + 25, text, lit ? 0xffffff : 0x201810, value ? 330 : 520, 0);
    if (value) pp_words(442, y + 25, value, lit ? 0xffd048 : 0x6a3010, 190, 0);
}
static void pp_hint_line(const char *hint) { rd_hint(pp_full, &pipit_text, 88, 434, hint, 0x5a4a30, 540); }

static const char *pp_place(void) {
    if (view == VIEW_COLLECTION) return open_name;
    if (view == VIEW_GAMES) return catalog_system_name(active_system);
    if (view == VIEW_MEDIA_ENTRIES) return pp_name(ITEM_CATEGORY | active_media_category);
    return menu_node[view == VIEW_MENU ? menu_page : view_node()].label;
}

static void pp_draw_card(void) {
    char words[64];
    u32 count = current_count(), sel = selection < count ? selection : 0U;
    pp_room();
    pp_sharpen(1);
    if (view == VIEW_ADD) {
        u32 rows = add_rows(), first = selection >= PP_ROWS ? selection - PP_ROWS + 1U : 0U;
        pp_card(pp_name(add_item));
        for (u32 i = first; i < rows && i < first + PP_ROWS; i++)
            pp_line(i - first, pp_name(item_on_row(i)), 0, i == selection, add_row_is_member(i));
        pp_hint_line("A  Add or remove      B  Back");
    } else if (view == VIEW_CHOICES) {
        pp_card(menu_word[WORD_EMULATOR]);
        pp_line(0U, menu_word[WORD_EMULATOR], choices_core_text(), selection == 0U, 0);
        pp_line(1U, menu_word[WORD_POWER], choices_power_text(), selection == 1U, 0);
        if (choices_note()) pp_words(98, 214, choices_note(), 0x5a4a30, 520, 0);
        pp_hint_line("Left and right  Change      B  Back");
    } else if (view == VIEW_SEARCH) {
        char text[SEARCH_MAX + 8U];
        u32 length = 0U, first = selection == SEARCH_KEYS ? 0U : selection / 4U * 4U;
        while (length < search_length) text[length] = search_query[length], length++;
        text[length++] = '_', text[length] = 0;
        pp_card(text);
        for (u32 i = 0U; i < 4U && first + i < search_count; i++)
            pp_line(i, pp_name(item_on_row(first + i)), 0, first + i == selection, 0);
        if (search_length && !search_count) pp_words(98, 123, menu_word[WORD_NO_MATCH], 0x5a4a30, 520, 0);
        for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
            int x = 96 + (int)search_key_column(key) * 54, y = 262 + (int)search_key_row(key) * 38;
            int wide = key >= SEARCH_LETTERS;
            char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
            int lit = selection == SEARCH_KEYS && key == search_key;
            pp_rect(x, y, wide ? 104 : 46, 34, lit ? 0x283858 : 0xd8ccA8);
            pp_words(x + 12, y + 25, !wide ? letter : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                     lit ? 0xffffff : 0x201810, wide ? 88 : 32, 0);
        }
    } else {
        const char *note = pending_replacement == PENDING_REPLACEMENT_CONFIRM ? 0
                           : pending_launch.kind != PENDING_LAUNCH_NONE ? pending_launch_name(&pending_launch)
                                                                        : selected_note();
        /* A note under the list takes rows from it: one, or two for a long one. */
        u32 long_note = note && pp_wide(note) > 540;
        u32 rows = PP_ROWS - (note ? 1U + long_note : 0U);
        u32 first = sel >= rows ? sel - rows + 1U : 0U;
        pp_card(pp_place());
        if (!count) pp_words(98, 123, menu_word[WORD_LOADING], 0x5a4a30, 520, 0);
        for (u32 i = first; i < count && i < first + rows; i++) {
            const char *value, *name = pp_value(item_on_row(i), words, sizeof(words), &value);
            pp_line(i - first, name, value, i == sel, 0);
        }
        if (pending_replacement == PENDING_REPLACEMENT_CONFIRM)
            pp_hint_line("A  Replace      B  Keep");
        else {
            if (note) pp_note(note);
            pp_hint_line("A  Choose      B  Back");
        }
    }
    pp_show_sharp();
}

static void pp_compose(u64 now) {
    if (pp.glide) {
        float t = pp_ease(pp.glide, now, PP_GLIDE_MS), way = pp.to.yaw - pp.from.yaw;
        while (way > PP_PI) way -= 2 * PP_PI;
        while (way < -PP_PI) way += 2 * PP_PI;
        pp.at.x = pp.from.x + (pp.to.x - pp.from.x) * t;
        pp.at.z = pp.from.z + (pp.to.z - pp.from.z) * t;
        pp.at.yaw = pp.from.yaw + way * t;
        pp.at.pitch = pp.from.pitch + (pp.to.pitch - pp.from.pitch) * t;
        if (now >= pp.glide + PP_GLIDE_MS) pp.glide = 0U, pp.at = pp.to;
    }
    if (pp.home && (now >= pp.fly + PP_LIFT_MS || pp.walked || pp.glide || !pp_in_room()))
        pp.home = 0U, pp.fly = 0U, pp.out = SH_NO_GAME; /* back on its shelf */
    if (pp_in_room()) {
        pp_draw_shop();
        return;
    }
    if (!pp.built) pp_build();
    pp.lit = 1U, pp.dawn = 0U, sh_quiet = 0U; /* a list or a page: the lights are on */
    if (pp_in_list()) pp_draw_box(now);
    else pp_draw_card();
}

static void pp_frame(u64 now) { pp_compose(now); }

static void pp_go(struct pp_pose to, int may, u64 now) {
    if (to.x == pp.at.x && to.z == pp.at.z && to.yaw == pp.at.yaw && to.pitch == pp.at.pitch) may = 0;
    pp.from = pp.at, pp.to = to;
    float dx = to.x - pp.at.x, dz = to.z - pp.at.z;
    if (may && dx * dx + dz * dz < 16.0f) pp.glide = now;
    else pp.glide = 0U, pp.at = to;
}

static const struct pp_pose pp_door = {PP_DOOR_X, PP_DOOR_Z, PP_DOOR_YAW, PP_DOOR_PITCH};


/* Before anything that looks or moves away from where the game began. */
static void pp_leave_door(void) {
    if (!pp_at_door) return;
    pp_at_door = 0U;
    pp_build();
}

/* The time from one frame to the next while something moves. */
static u32 pp_ms(void) { return catalog.entry_count <= PP_SMOOTH_GAMES ? PP_SMOOTH_MS : PP_MS; }

static int look_frame(void) {
    u64 now = boot_ms();
    int may, room;
    if (!look_screen()) return 0;
    may = pp.seen && look_may_animate() && !saver && !menu_dim_level;
    room = pp_in_room();
    if (!pp.seen) pp.me = pp.at = pp_door, pp.held = SH_NO_GAME, pp.spot = -1, pp.game = SH_NO_GAME, pp_at_door = 1U;
    if (!pp.seen) pp.out = SH_NO_GAME;
    if (room && pp.lit) pp_build();
    else if (room && !pp_at_door) pp_build(); /* walked off in the dark */
    else if (!pp.built) pp_build(); /* started inside a list: the shop from what there is */
    int same = pp.seen && view == pp.view && menu_page == pp.page;
    if (!same) pp.reading = 0U, pp_shown_right = 0U;
    if (room) {
        pp.held = SH_NO_GAME;
        /* A box in the hand goes back to where it came from. */
        if (!same && pp.out != SH_NO_GAME && !pp.home) {
            if (may) pp.home = 1U, pp.fly = now;
            else pp.out = SH_NO_GAME;
        }
        /* from a list or a page, back to where the feet are */
        if (!same) {
            pp_go(pp.me, may, now);
            if (!pp_at_door) pp_look_for(), pp_choose();
        }
    } else if (pp_in_list() && pp.glide) {
        pp.glide = 0U, pp.at = pp.to; /* the camera holds still while a box is up */
    }
    pp.view = view, pp.page = menu_page, pp.sel = selection;
    pp_frame(now);
    pp.seen = 1U;
    pp.next = now + pp_ms();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    pp.me = pp.at = pp_door, pp.held = SH_NO_GAME, pp.spot = -1, pp.game = SH_NO_GAME, pp_at_door = 1U;
    pp.first = boot_ms();
    pp_draw_shop();
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* ---- walking ---- */

static const u32 pp_pad[4] = {BTN_DPAD_UP, BTN_DPAD_DOWN, BTN_DPAD_LEFT, BTN_DPAD_RIGHT};

/* How hard each way is asked for: forward, and turning right, -1..1. */
static void pp_wishes(u64 now, float *ahead, float *turn) {
    u64 held[12] = {0};
    int down[4];
    if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) < 0)
        for (u32 i = 0U; i < 12U; i++) held[i] = 0U;
    for (u32 i = 0U; i < 4U; i++)
        down[i] = (held[pp_pad[i] / 64U] >> (pp_pad[i] % 64U) & 1U) || now < pp.until[i];
    *ahead = (float)(down[0] - down[1]);
    *turn = (float)(down[3] - down[2]);
    if (*ahead == 0.0f && (pp.stick_y > PP_STICK || pp.stick_y < -PP_STICK))
        *ahead = pp_clamp((float)-pp.stick_y / 1700.0f, -1.0f, 1.0f);
    if (*turn == 0.0f && (pp.stick_x > PP_STICK || pp.stick_x < -PP_STICK))
        *turn = pp_clamp((float)pp.stick_x / 1700.0f, -1.0f, 1.0f);
}

static void pp_walk(u64 now) {
    float ahead, turn, dt;
    if (!pp.walked) return;
    pp_wishes(now, &ahead, &turn);
    dt = (float)(u32)(now - pp.walked < 60U ? now - pp.walked : 60U) * 0.001f;
    if (ahead == 0.0f && turn == 0.0f) {
        pp.walked = 0U;
        return;
    }
    pp.walked = now;
    pp.me.yaw += turn * PP_TURN * dt;
    if (pp.me.yaw > PP_PI) pp.me.yaw -= 2 * PP_PI;
    if (pp.me.yaw < -PP_PI) pp.me.yaw += 2 * PP_PI;
    if (ahead != 0.0f) {
        float far = ahead * PP_WALK * dt;
        float x = pp.me.x + px_sin(pp.me.yaw) * far;
        float z = pp.me.z + px_sin(pp.me.yaw + PP_PI / 2) * far;
        /* One way at a time, so that one slides along what one walks into. */
        if (pp_free(x, pp.me.z)) pp.me.x = x;
        if (pp_free(pp.me.x, z)) pp.me.z = z;
    }
    pp.me.pitch = 6.0f;
    pp.at = pp.me;
    pp_look_for();
    pp_choose();
}

static void pp_start_walking(u64 now) {
    pp_leave_door();
    if (!pp.walked) pp.walked = now - PP_MS;
    pp.glide = 0U, pp.at = pp.me;
    pp.next = now;
}

static int look_stick(const struct input_event *event) {
    if (event->type != 3U || event->code > 1U) return 0;
    *(event->code ? &pp.stick_y : &pp.stick_x) = event->value;
    if (pp_in_room() && pp.seen && !saver && !menu_dim_level &&
        (event->value > PP_STICK || event->value < -PP_STICK) && !pp.walked)
        pp_start_walking(boot_ms());
    return 0;
}

static int look_press(u32 code, int *redraw) {
    u64 now = boot_ms();
    *redraw = 0;
    if (!pp.seen) return 0;
    if (pp_in_list()) {
        if (code == BTN_WEST) { /* X: look closer, and back */
            pp.reading = !pp.reading, pp_shown_right = 0U;
            *redraw = 1;
            return 1;
        }
        if (code == BTN_SOUTH && pp.reading) {
            pp.reading = 0U, pp_shown_right = 0U;
            *redraw = 1;
            return 1;
        }
        return 0;
    }
    if (!pp_in_room()) return 0;
    for (u32 i = 0U; i < 4U; i++) {
        if (code != pp_pad[i]) continue;
        pp.until[i] = now + PP_TAP_MS;
        pp_start_walking(now);
        return 1;
    }
    if (code != BTN_EAST) return 0;
    if (pp_at_door) return 0; /* the menu's own A: the row the price card names */
    if (pp.spot < 0 && pp.game == SH_NO_GAME) return 1; /* facing nothing */
    if (pp.spot >= 0 && sh_spot[pp.spot].kind != SH_AT_CONSOLE && pp.game == SH_NO_GAME) return 0;
    /* A console's shelves, or one box off them: its list of games. */
    u32 system, at = 0U;
    if (pp.game != SH_NO_GAME) system = catalog_entry_system(pp.game), at = pp.game - catalog_system_first(system);
    else if (sh_spot[pp.spot].arg < pp_lib.consoles) system = pp_system_of[sh_spot[pp.spot].arg];
    else return 1;
    u32 home = selection;
    active_system = system;
    view = VIEW_GAMES;
    selection = at;
    favorite_exit = (home + 1U | PP_EXIT_HOME) << 16 | view_code(); /* B comes back to the shop */
    *redraw = 1;
    return 1;
}

/* L1 and R1: in the shop to the place before or after, with a box to turn it. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u64 now = boot_ms();
    u32 count = current_count(), at = selection, target = at;
    int shoulder = code == H700_BTN_TL || code == H700_BTN_TR;
    if (!look_screen() || view == VIEW_ADD || !pp.seen) return 0;
    if (pp_in_room()) {
        if (code != BTN_DPAD_UP && code != BTN_DPAD_DOWN && code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT && !shoulder)
            return 0;
        *direction = 0, *steps = 0U;
        if (shoulder) pp_leave_door();
        if (shoulder && sh_spots) {
            u32 spot = pp.spot < 0 ? 0U : (u32)pp.spot;
            if (pp.spot >= 0) spot = (spot + (code == H700_BTN_TR ? 1U : sh_spots - 1U)) % sh_spots;
            const struct sh_spot *s = &sh_spot[spot];
            pp.me.x = s->x, pp.me.z = s->z, pp.me.yaw = s->yaw, pp.me.pitch = 6.0f;
            pp.walked = 0U;
            pp_go(pp.me, look_may_animate(), now);
            pp.spot = (int)spot, pp.game = SH_NO_GAME;
            pp.next = now;
            pp_choose();
            if (!pp.glide) pp_frame(now);
        }
        return 1;
    }
    if (!pp_in_list()) return 0;
    if (shoulder) {
        *direction = 0, *steps = 0U;
        pp.back = !pp.back;
        pp.turned = look_may_animate() ? now : 0U;
        pp.next = now;
        if (!pp.turned) pp_frame(now);
        return 1;
    }
    if (!count) return 0;
    if (code == BTN_DPAD_LEFT) target = at >= 10U ? at - 10U : 0U;
    else if (code == BTN_DPAD_RIGHT) target = at + 10U < count ? at + 10U : count - 1U;
    else if (code == BTN_DPAD_UP) target = at ? at - 1U : count - 1U;
    else if (code == BTN_DPAD_DOWN) target = at + 1U < count ? at + 1U : 0U;
    else return 0;
    *direction = target > at ? 1 : target < at ? -1 : 0;
    *steps = target > at ? target - at : at - target;
    return 1;
}

static void look_input(void) {}

/* ---- the card's own box art, as the boxes are come to ---- */

/* The next box near the player still without its picture, or SH_CACHE. */
static u32 pp_waiting(void) {
    if (!pp.seen || !pp_lib.consoles || !pictures_installed || saver || menu_dim_level || !(pp_in_room() || pp_in_list()))
        return SH_CACHE;
    for (u32 i = 0U; i < SH_CACHE; i++)
        if (!sh_cache[i].art && sh_cache[i].game != SH_NO_GAME && sh_cache[i].used == sh_frame_count) return i;
    return SH_CACHE;
}

static void pp_fetch(u32 i) {
    struct sh_front_of *f = &sh_cache[i];
    u32 w = 0U, h = 0U;
    f->art = 1U;
    if (!look_read_picture(f->game, 1, pp_blocks, &w, &h) || !w || !h) return;
    static u32 small[(PICTURE_MAX_WIDTH / 4U + 4U) * (PICTURE_MAX_HEIGHT / 4U + 4U)];
    if (w > PICTURE_MAX_WIDTH / 4U + 4U || h > PICTURE_MAX_HEIGHT / 4U + 4U) return;
    art_draw(small, w, pp_blocks, w, h);
    pp_shrink(&f->tex, small, w, h);
    pp.redraw = 1U;
}

static int pp_moving(u64 now) {
    if (saver || menu_dim_level || !pp.seen) return 0;
    if (pp.glide || pp.fly || pp.dawn) return 1;
    if (pp.turned && now < pp.turned + PP_TURN_MS + PP_MS) return 1;
    return pp_in_room() && pp.walked;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    /* pictures wait while something moves: the loop sleeps until the next frame */
    if (pp.seen && !pp.lit) { /* waiting for the card, or PP_DARK_MS at most */
        u64 left = storage_ready || now >= pp.first + PP_DARK_MS ? 0U : pp.first + PP_DARK_MS - now;
        if (left < timeout_ms) timeout_ms = left;
    }
    if (!pp_moving(now)) return pp_waiting() < SH_CACHE || pp.redraw ? 0U : timeout_ms;
    wait = pp.next > now ? pp.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* The card's library into the shop, and the lights up: over PP_DAWN_MS, or at
 * once where the menu is to hold still. */
static void pp_light(u64 now) {
    pp_build();
    pp.lit = 1U;
    if (!pp_at_door) pp_look_for(), pp_choose();
    pp.dawn = pp_in_room() && look_may_animate() && !saver && !menu_dim_level ? now : 0U;
    pp.next = now;
    if (!pp.dawn) pp_frame(now);
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now);
    if (pp.dawn && (now >= pp.dawn + PP_DAWN_MS || saver || menu_dim_level)) {
        pp.dawn = 0U; /* all the way up */
        pp_frame(now);
        return;
    }
    if (pp_moving(now)) {
        if (now < pp.next) return;
        pp.next = now + pp_ms();
        if (pp_in_room()) pp_walk(now);
        (void)sys_ioctl(fb_fd, PP_VSYNC, &unused);
        pp_frame(now);
        return;
    }
    if (pp.seen && !pp.lit && (storage_ready || now >= pp.first + PP_DARK_MS)) {
        pp_light(now);
        return;
    }
    /* one picture each turn of the loop, so that a press never waits for them */
    u32 i = pp_waiting();
    if (i < SH_CACHE) {
        pp_fetch(i);
    } else if (pp.redraw) {
        pp.redraw = 0U, pp.made = 0U; /* a picture has come in */
        pp_frame(now);
    }
}

#ifdef LOOK_PANEL
/* The quick panel in the shop's colors, in the menu's own letters. */
static void look_panel(struct quick_style *s) {
    s->back = 0xeee4c4, s->edge = 0x14141a, s->title_bar = 0x801830, s->title = 0xfff4d8;
    s->line = 0x801830, s->text = 0x201810, s->lit = 0x283858, s->lit_ink = 0xffffff;
    s->lit_bar = 0xffd048, s->quiet = 0x6a5a40, s->badge = 0xffd048, s->badge_ink = 0x201810;
    s->radius = 0, s->row_radius = 0;
}
static int look_panel_glyph(int small, u8 c, struct quick_glyph *g) {
    (void)small, (void)c, (void)g;
    return 0;
}
#endif

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_screen()) return;
    char line[48];
    px_clear();
    pp_upper(line, sizeof(line), goodbye_word);
    px_write(px_screen, PX_W, PX_H, PX_W / 2 - (int)string_length(line) * 3, 116, line, 0xffd048, 1);
    pp_shown_right = 0U;
    pp_present();
    framebuffer_barrier();
}
#endif
