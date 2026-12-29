/* SPDX-License-Identifier: GPL-2.0-or-later */
/* birdcube, part of bird-launcher.c. The menu owns the tree, the card and
 * every action. The look turns Home into a glass cube and draws the pages
 * inside it on a grid. The processor draws it before the graphics driver. */
#include "../wheelbird/assets.generated.h" /* Inter SemiBold, SIL OFL 1.1 */

#define CW 720
#define CH 480
#define CUBE_COLUMNS 3       /* the home tiles in reading order, as the menu keeps them */
#define CUBE_X 360.0f
#define CUBE_Y 221.0f
#define CUBE_HALF 150.0f
#define CUBE_FAR 10.4f
#define CUBE_TOP 34
#define CUBE_END 414
#define CUBE_FRAME_MS 16U
#ifndef CUBE_IDLE_FRAME_MS
#define CUBE_IDLE_FRAME_MS 33U
#endif
#ifndef CUBE_SWAY_MS
#define CUBE_SWAY_MS 60000U  /* after the last press; then the cube rests. 0: still */
#endif
#ifndef CUBE_TURN_MS
#define CUBE_TURN_MS 367U
#endif
#ifndef CUBE_BURST_MS
#define CUBE_BURST_MS 1100U  /* from a face into its screen; 0: at once */
#endif
#ifndef CUBE_DIVE_FAITHFUL
#define CUBE_DIVE_FAITHFUL 0 /* 1: as the original, the rows wait for the squares */
#endif
#ifndef CUBE_BACK_MS
#define CUBE_BACK_MS 184U
#endif
#ifndef CUBE_INTRO_MS
#define CUBE_INTRO_MS 1100U   /* the cube tumbles in at start, under a live menu */
#endif
#define CUBE_VSYNC 0x40044620UL

enum { CUBE_STILL, CUBE_TURN_LEFT, CUBE_TURN_RIGHT, CUBE_TURN_UP, CUBE_TURN_DOWN,
       CUBE_DIVE, CUBE_BACK, CUBE_STEP, CUBE_INTRO };

static u32 cube_back[CW * CH] __attribute__((aligned(4096)));
static int cube_shown;
static u32 cube_anim;                          /* what is moving */
static u64 cube_anim_at, cube_input_ms, cube_next_ms, cube_sway_last;
static u32 cube_sway_ms;
static u64 cube_art_due;
static int cube_runs;                    /* a word or a lifted block is moving */
static struct { u32 home, view, page, level, selection, place; } cube_was = {
    1U, 99999U, 0U, 0U, 0U, 0U};

/* ---- pixels ---- */

static inline u32 cube_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void cube_fill(int x, int y, int w, int h, u32 tone, u32 share) {
    int right = x + w > CW ? CW : x + w, bottom = y + h > CH ? CH : y + h;
    if (share > 256U) share = 256U;
    for (int row = y < 0 ? 0 : y; row < bottom; row++)
        for (int column = x < 0 ? 0 : x; column < right; column++)
            cube_back[row * CW + column] =
                share == 256U ? tone : cube_mix(cube_back[row * CW + column], tone, share);
}

static float cube_wrap(float a) {
    const float tau = 6.2831853f;
    a -= tau * (float)(int)(a / tau);
    if (a > 3.14159265f) a -= tau;
    if (a < -3.14159265f) a += tau;
    return a;
}

/* Good to a few thousandths, which no eye sees in a turning cube. */
static float cube_sin(float a) {
    float b, y;
    a = cube_wrap(a);
    b = a < 0.0f ? -a : a;
    y = 1.2732395f * a - 0.4052847f * a * b;
    return 0.225f * (y * (y < 0.0f ? -y : y) - y) + y;
}

static float cube_cos(float a) { return cube_sin(a + 1.5707963f); }

#include "glass.h"

/* Inter masks from wheelbird. The menu draws the glyphs a language adds. */
struct cube_font {
    const struct wb_glyph *glyphs;
    const u8 *bits;
    int middle, old_scale;
};
static const struct cube_font cube_big = {wb_big_glyphs, wb_big_bits, WB_BIG_MIDDLE, 3};
static const struct cube_font cube_small = {wb_small_glyphs, wb_small_bits, WB_SMALL_MIDDLE, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int cube_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static u32 cube_utf8(const char **text) {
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

static const struct wb_glyph *cube_next_glyph(const struct cube_font *font, const char **text) {
    u32 code = cube_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int cube_width(const struct cube_font *font, const char *text) {
    int width = 0;
    if (cube_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += cube_next_glyph(font, &text)->advance;
    return width;
}

/* A language's own fixed-cell letters. Keep their overflow path out of
 * the ordinary proportional font painter. */
static __attribute__((noinline, cold)) int cube_coded_text(int x, int y, const char *text,
                                                      u32 tone, u32 alpha, int limit, int scale) {
    int step = 6*scale;
    u32 fits = (u32)(limit / step), length = (u32)string_length(text);
    y -= scale*7/2;
    u32 colour = cube_mix(0x000000U, tone, alpha);
    if (length > fits && fits >= 3U) {
        u32 prefix = fits - 3U;
        if (prefix && menu_glyphs && (u8)text[prefix - 1U] > menu_glyphs[0] &&
            (u8)text[prefix - 1U] < 0x20U) prefix--;
        draw_text_limited(x, y, text, scale, colour, prefix);
        draw_text(x + (int)prefix*step, y, "...", scale, colour);
    } else draw_text_limited(x, y, text, scale, colour, fits);
    return x + (int)(length < fits ? length : fits)*step;
}

/* Words on the screen, their middle at y. Returns where they ended. */
static int cube_text(const struct cube_font *font, int x, int y, const char *text,
                     u32 tone, u32 alpha, int limit) {
    int top = y - font->middle, end = x + limit, cut;
    if (!alpha || limit <= 0) return x;
    if (cube_coded(text)) {
        /* A language's own letters, which only the menu's font knows. */
        return cube_coded_text(x, y, text, tone, alpha, limit, font->old_scale);
    }
    cut = cube_width(font, text) > limit;
    text = look_said(text);
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct wb_glyph *g = cube_next_glyph(font, &text);
        const u8 *mask = font->bits + g->at;
        if (x + g->advance > end) break;
        for (int row = 0; row < g->height; row++) {
            int at = top + g->top + row;
            if (at < 0 || at >= CH) continue;
            for (int column = 0; column < g->width; column++) {
                u32 a = mask[row * g->width + column];
                int px = x + g->left + column;
                if (a && px >= 0 && px < CW)
                    cube_back[at * CW + px] =
                        cube_mix(cube_back[at * CW + px], tone, a * alpha >> 8);
            }
        }
        x += g->advance;
    }
    if (cut && limit >= 3 * font->glyphs['.' - 32].advance)
        x = cube_text(font, x, y, "...", tone, alpha, limit);
    return x;
}

/* The menu's words are capitals; here they are written as a title is. */
static const char *cube_title(const char *label, char *out, u32 size) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (cube_coded(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        if (marked && look_accented(c, first, out + length)) {
            length += 2U;
            first = 0;
            continue;
        }
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = (c == ' ' || c == '&' || c == '/');
        out[length++] = c;
    }
    out[length] = 0;
    for (u32 i = 0U; i < sizeof(kept) / sizeof(kept[0]); i++)
        for (u32 at = 0U; at < length; at++) {
            u32 n = 0U;
            while (kept[i][0][n] && out[at + n] == kept[i][0][n]) n++;
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') || (out[at + n] && out[at + n] != ' ' && out[at + n] != ':'))
                continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

/* ---- the top: the home tiles, three across ---- */

static u32 cube_rows(u8 *row, u32 *muted) { return menu_page_rows(MENU_NODE_HOME, row, muted); }

/* The tile one step from here, round the end of its row or column. A tile alone
 * in its row (Quit, on a card with seven tiles) has nothing beside it, so Left
 * and Right go on to the tile before and after it in Home's order. */
static u32 cube_neighbour(u32 at, u32 count, int turn) {
    u32 column = at % CUBE_COLUMNS, row = at / CUBE_COLUMNS;
    u32 rows = (count + CUBE_COLUMNS - 1U) / CUBE_COLUMNS;
    if (!count) return 0U;
    if (turn == CUBE_TURN_LEFT || turn == CUBE_TURN_RIGHT) {
        u32 start = row * CUBE_COLUMNS, length = count - start;
        if (length > CUBE_COLUMNS) length = CUBE_COLUMNS;
        if (length == 1U) return (at + (turn == CUBE_TURN_LEFT ? count - 1U : 1U)) % count;
        return start + (column + (turn == CUBE_TURN_LEFT ? length - 1U : 1U)) % length;
    }
    row = (row + (turn == CUBE_TURN_UP ? rows - 1U : 1U)) % rows;
    at = row * CUBE_COLUMNS + column;
    return at < count ? at : count - 1U;
}

/* What a face would say: the card can change the tiles or the language under a
 * face that is already painted. */
static u32 cube_signature(const u8 *row, u32 count, u32 at) {
    u32 sum = 2166136261U ^ at;
    if (count && row[at] == MENU_NODE_MANAGE)
        sum ^= ((u32)(battery_percent + 1) << 8) ^ (u32)bar_battery_percent() ^ (language << 16);
    for (int turn = CUBE_STILL; turn <= CUBE_TURN_DOWN; turn++) {
        u32 tile = turn ? cube_neighbour(at, count, turn) : at;
        u32 node = count ? row[tile] : 0U;
        sum = (sum ^ node) * 16777619U;
        for (const char *c = menu_node[node].label; *c; c++) sum = (sum ^ (u8)*c) * 16777619U;
    }
    return sum;
}

#include "faces.h"

#include "letters.h"

/* ---- the corners and the foot ---- */

BAR_PUT(birdcube_mark_put, cube_fill(x, y, 1, 1, colour, share))

static void cube_status(void) {
    char text[24];
    u32 length, tone = charging_state == 1 ? 0x8ee08eU : 0xc0c0d0U;
    int x = 696;
    if (battery_percent >= 0 && battery_percent <= 100) {
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            x -= cube_width(&cube_small, text);
            (void)cube_text(&cube_small, x, 24, text, tone, 256U, 80);
            x -= 7;
        }
        if (bar_battery_icon()) {
            x -= 25;
            cube_fill(x, 18, 22, 2, tone, 256U), cube_fill(x, 28, 22, 2, tone, 256U);
            cube_fill(x, 18, 2, 12, tone, 256U), cube_fill(x + 20, 18, 2, 12, tone, 256U);
            cube_fill(x + 22, 22, 3, 4, tone, 256U);
            cube_fill(x + 4, 22, battery_percent * 14 / 100, 4, tone, 256U);
            x -= 8;
        }
    }
    (void)draw_bar_smooth(birdcube_mark_put, x, 15, 0xc0c0d0U, BAR_REGULAR);
}

static void cube_dot(int x, int y, int w, int h, u32 tone) { cube_fill(x, y, w, h, tone, 256U); }
#include "prompts.h"

static void cube_footer(int level, u64 now) {
    cube_hints(level, now);
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = cube_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                    ? WORD_REPLACE : WORD_QUEUED],
                                      title, sizeof(title));
        int end = cube_text(&cube_small, 24, 24, head, 0xffd860U, 256U, 120);
        (void)cube_text(&cube_small, end + 10, 24, pending_launch_name(&pending_launch),
                        0xffffffU, 220U, 260);
    }
}

/* ---- a screen inside a root ---- */

/* Which root this is, and how far down. */
static void cube_where(u32 *root, u32 *level) {
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    u32 depth = 0U;
    if (view == VIEW_MENU && !menu_page) {
        *root = menu_row_count ? menu_row[selection < menu_row_count ? selection : 0U] : 0U;
        *level = 0U;
        return;
    }
    while (node && menu_parent(node)) node = menu_parent(node), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    *root = node;
    *level = depth + 1U;
}

/* What the screen is called. */
static const char *cube_place(u32 root) {
    if (view == VIEW_MENU) return menu_node[menu_page].label;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    if (view == VIEW_MEDIA_ENTRIES) return catalog_media_category_name(active_media_category);
    if (view == VIEW_COLLECTION) return open_name;
    if (view == VIEW_SEARCH) return menu_node[menu_list_node[MENU_LIST_SEARCH]].label;
    return menu_node[view_node() ? view_node() : root].label;
}

/* Keep the departing glass or page in the quick panel's buffer during
 * the dissolve. The panel can take it back at any time. */
static int cube_kept;

static void cube_forget(void) {
    if (cube_kept && !saver) discard_pages(quick_page, sizeof(quick_page));
    cube_kept = 0;
}

static void cube_fade(int left, int right, int top, int bottom, u32 old) {
    if (!cube_kept || !old || saver) return;
    /* Two pixels, each byte in the low or high half of its own lane. */
    typedef u16 pairs __attribute__((vector_size(16), aligned(4), may_alias));
    u16 f = (u16)old, g = (u16)(256U-old);
    for (int y = top; y < bottom; y++) {
        const pairs *a = (const pairs *)(quick_page + y*CW);
        pairs *b = (pairs *)(cube_back + y*CW);
        for (int x = left/4; x < right/4; x++) {
            pairs low = (a[x] & 255U)*f + (b[x] & 255U)*g;
            pairs high = (a[x] >> 8)*f + (b[x] >> 8)*g;
            b[x] = (low >> 8) | (high & 0xff00U);
        }
    }
}

#include "pages.h"
#include "blocks.h"

static void cube_inside(u32 root, u64 now) {
    float enter = 1.0f;
    u32 age = (u32)(now-cube_input_ms);
    if (cube_anim == CUBE_DIVE) {
        enter = cube_sat((float)(now-cube_anim_at)/(CUBE_BURST_MS + !CUBE_BURST_MS));
    }
    cube_runs = age < 2800U;
    float grid = cube_cards() && cube_opened && look_may_animate() && CUBE_BURST_MS != 0U && CUBE_SWAY_MS != 0U ?
                 cube_sat(((float)(now-cube_opened) - 261.0f) / 425.0f) :
                 cube_sat((enter-.19f)*1.63f);
    int bank = cube_cards() && cube_columns ? 1 + (int)(cube_token%cube_columns/4U) : 0;
    cube_grid((u32)(256.0f*grid), bank);
    if (enter < .245f)
        cube_fade(128, 592, 0, 420, (u32)(117.0f*(1.0f - enter/.245f)));
    u32 alpha = CUBE_DIVE_FAITHFUL ? (u32)(256.0f*cube_sat((enter-.39f)*1.68f)) : 256U;
    u32 count = current_count();
    if (cube_cards() && selection < count) cube_board(root, count, now, age);
    else cube_page(root, age, enter, alpha);
}

/* ---- the frame ---- */

static void cube_clear(int top, int end) {
    for (u64 *to = (u64 *)(cube_back + top * CW), *stop = (u64 *)(cube_back + end * CW);
         to < stop; to++)
        *to = 0U;
}

static void cube_show(int top, int end) {
    u32 none = 0U;
    const u64 *from = (const u64 *)(cube_back + top * CW);
    volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)top * RG34XX_FB_STRIDE);
    (void)sys_ioctl(fb_fd, CUBE_VSYNC, &none);
    BIRD_PROFILE_RECTANGLE(0, top, CW, end - top);
    for (u32 n = (u32)(end - top) * CW / 2U; n; n -= 4U, from += 4, to += 4) {
        xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
        ((volatile xrgb_quad *)to)[0] = a;
        ((volatile xrgb_quad *)to)[1] = b;
    }
    framebuffer_barrier();
}

static void cube_compose(int top, int end) {
    u32 root, level;
    u64 now = boot_ms();
    volatile u8 *display = fb;
    cube_where(&root, &level);
    if (view == VIEW_MENU && !menu_page) cube_runs = 0;
    cube_clear(top, end);
    fb = (volatile u8 *)cube_back;
    if (view == VIEW_MENU && !menu_page) {
        cube_scene(now, 1.0f);
        if (top == 0) {
            cube_status();
            cube_footer(0, now);
        }
    } else {
        cube_inside(root, now);
        cube_status();
        cube_footer((int)level, now);
    }
    fb = display;
    if (cube_kept) {
        u32 age = (u32)(now-cube_anim_at);
        if (cube_anim == CUBE_BACK && age < CUBE_BACK_MS) {
            u32 amount = age*256U/(CUBE_BACK_MS + !CUBE_BACK_MS);
            cube_fade(0, CW, 0, 420, 256U - amount);
            if (amount < 102U) cube_fade(0, CW, 420, CH, 256U-amount*5U/2U);
        } else if (cube_anim != CUBE_DIVE || age >= CUBE_BURST_MS/4U)
            cube_forget();
    }
    cube_show(top, end);
}

static u32 cube_length(u32 anim) {
    return anim == CUBE_DIVE ? CUBE_BURST_MS : anim == CUBE_INTRO ? CUBE_INTRO_MS
           : anim == CUBE_BACK || anim == CUBE_STEP ? CUBE_BACK_MS
           : anim ? CUBE_TURN_MS : 0U;
}

/* A whole new frame, after anything changed: notes what changed and starts the
 * movement that belongs to it. 0: not the handheld's screen. */
static int look_frame(void) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, root, level, count, home, anim = cube_anim;
    u64 now = boot_ms();
    if (!look_screen()) return 0;
    count = cube_rows(row, &muted);
    cube_where(&root, &level);
    home = view == VIEW_MENU && !menu_page;
    u32 place = view == VIEW_GAMES ? active_system : view == VIEW_MEDIA_ENTRIES
                    ? active_media_category : menu_page;
    if (!cube_shown) {
        cube_input_ms = now;
        anim = CUBE_INTRO_MS ? CUBE_INTRO : CUBE_STILL;
    } else if (home && !cube_was.home) {
        anim = CUBE_BACK;
    } else if (!home && cube_was.home) {
        anim = CUBE_BURST_MS ? CUBE_DIVE : CUBE_STILL;
    } else if (!home && (view != cube_was.view || place != cube_was.place)) {
        anim = CUBE_STEP;
    } else if (!home && selection != cube_was.selection) {
        anim = CUBE_STILL;
    }
    if (cube_shown && home != cube_was.home && !saver && cube_length(anim)) {
        if (anim == CUBE_DIVE && cube_departing.radius > 0) {
            struct cube_shell shell;
            cube_clear(0, 420);
            cube_shell(&shell, &cube_departing);
            cube_edges(&shell, cube_departing.radius, 0);
            cube_edges(&shell, cube_departing.radius, 1);
        }
        copy_screen(quick_page, cube_back);
        cube_kept = 1;
    }
    if (home) {
        u32 at = selection < count ? selection : 0U;
        if (!cube_shown || !cube_was.home || cube_face->says != cube_signature(row, count, at)) {
            if (anim >= CUBE_TURN_LEFT && anim <= CUBE_TURN_DOWN) {
                struct cube_face *next = cube_from;
                cube_from = cube_face;
                cube_face = next;
            }
            cube_face_at = anim == CUBE_BACK ? now-1650U : now;
            cube_paint(row, count, at);
        }
    }
    if (anim != cube_anim || !cube_shown ||
        selection != cube_was.selection || place != cube_was.place)
        cube_anim_at = now - CUBE_FRAME_MS; /* one step in, so the first frame shows the press */
    cube_anim = cube_length(anim) ? anim : CUBE_STILL;
    cube_prepare(now);
    cube_was.home = home, cube_was.view = view, cube_was.page = menu_page;
    cube_was.level = level, cube_was.selection = selection, cube_was.place = place;
    cube_compose(0, CH);
    cube_shown = 1;
    cube_next_ms = boot_ms() + CUBE_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: black. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    cube_clear(0, CH);
    cube_show(0, CH);
    pending_render_invalid = 0U;
    return 1;
}

/* Someone is here. Nothing waits for a movement to end: every press acts at
 * once, and the frame after it shows where it led. */
static void look_input(void) { cube_input_ms = boot_ms(); }

/* The d-pad at the top: a quarter turn to the neighbouring tile. 1: done. */
static int look_press(u32 code, int *redraw) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, next;
    int turn = code == BTN_DPAD_LEFT ? CUBE_TURN_LEFT : code == BTN_DPAD_RIGHT ? CUBE_TURN_RIGHT
               : code == BTN_DPAD_UP ? CUBE_TURN_UP : code == BTN_DPAD_DOWN ? CUBE_TURN_DOWN : 0;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state) return 0;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) return 0;
    if (code == BTN_SOUTH) {
        if (selection) {
            count = cube_rows(row, &muted);
            cube_anim = CUBE_TURN_LEFT;
            for (int d = CUBE_TURN_LEFT; d <= CUBE_TURN_DOWN; d++)
                if (cube_neighbour(selection, count, d) == 0U) {
                    cube_anim = (u32)d;
                    break;
                }
            (void)go_to_menu_page(MENU_NODE_HOME, 0U);
            chime(CHIME_BACK);
            *redraw = 1;
        }
        return 1;
    }
    if (!turn) return 0;
    count = cube_rows(row, &muted);
    next = cube_neighbour(selection, count, turn);
    if (next == selection) return 1;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, row[next]);
    cube_anim = (u32)turn;
    *redraw = 1;
    chime('1'); /* the look's sideways sound */
    return 1;
}

static int cube_moving(void) {
    /* Even if a frame was late, paint the end of the turn exactly once. */
    return cube_shown && cube_anim && !saver && !menu_dim_level;
}

/* The cube sways while someone is here: not dimmed, not behind a screensaver. */
static int cube_swaying(u64 now) {
    return cube_shown && ((view == VIEW_MENU && !menu_page) || cube_runs) &&
           !menu_dim_level && !saver &&
           look_may_animate() && now - cube_input_ms < CUBE_SWAY_MS;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (cube_art_due && !cube_art_wait && storage_ready && !menu_dim_level && !saver) {
        wait = cube_art_due > now ? cube_art_due - now : 0U;
        if (wait < timeout_ms) timeout_ms = wait;
    }
    if (!cube_moving() && !cube_swaying(now)) {
        cube_sway_last = 0U;
        return timeout_ms;
    }
    wait = cube_next_ms > now ? cube_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    int moving, swaying;
    if (look_hold_over(now)) cube_next_ms = now; /* the sway may begin */
    if (cube_art_due && storage_ready && !menu_dim_level && !saver && now >= cube_art_due) {
        /* Until ready, try only on frames the sway is already drawing. */
        cube_art_wait = !cube_assets_ready(now);
        if (!cube_art_wait) cube_art_due = 0;
        if (!cube_art_wait && cube_fetch()) {
            cube_art_due = now + CUBE_FRAME_MS;
            cube_compose(0, CH);
            cube_next_ms = now + CUBE_FRAME_MS;
            return;
        }
    }
    moving = cube_moving(), swaying = cube_swaying(now);
    if ((!moving && !swaying) || now < cube_next_ms) return;
    if (swaying && view == VIEW_MENU && !menu_page) cube_tick(now);
    if (swaying && cube_sway_last)
        cube_sway_ms += (u32)(now - cube_sway_last < 100U ? now - cube_sway_last : 100U);
    cube_sway_last = swaying ? now : 0U;
    cube_next_ms = now + (moving ? CUBE_FRAME_MS : CUBE_IDLE_FRAME_MS);
    if (view == VIEW_MENU && !menu_page && cube_anim == CUBE_STILL)
        cube_compose(CUBE_TOP, CUBE_END);
    else
        cube_compose(0, CH);
    if (cube_anim && now >= cube_anim_at + cube_length(cube_anim)) cube_anim = CUBE_STILL;
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 73 + (int)v->count*46, left = 144, width = 432, right = left+width;
    int top = (434-h)/2, bottom = top+h;
    struct quick_rect at = {left, top, right, bottom};
    volatile u8 *hold = fb;
    fb = (volatile u8 *)cube_back;
    cube_kept = 0;
    char words[128];
    /* A smaller version of the game's banner over smoked glass. */
    cube_fill(left, top, width, h, 0x01061aU, 239U);
    for (int i = 0; i < 56; i++) {
        u32 color = cube_mix(0x000f89U, 0x390454U, (u32)i*4);
        cube_fill(left, top+i, width, 1, color, 256U);
    }
    cube_outline(left, top, width, h, 0xb3b9d5U);
    cube_fill(left+1, top+55, width-2, 1, 0x909fc8U, 218U);
    const char *title = cube_title(v->title, words, sizeof(words));
    cube_text(&cube_big, left+26, top+28, title, 0xffffffU, 256U, width-126);
    if (*v->battery)
        cube_text(&cube_small, right-23-cube_width(&cube_small, v->battery), top+28,
                  v->battery, 0xd4e6ffU, 256U, 80);
    for (int i = 0; i < v->count; i++) {
        int y = top+85 + i*46, lit = i == v->at, end = right-25;
        if (lit) {
            cube_fill(left+9, y-20, width-18, 41, 0x94acebU, 56U);
            cube_bead((struct cube_xy){left+32,y}, 10.0f, 0x7ce984U, 252U);
        }
        if (i == v->light) {
            u32 c = lit ? 0x9eee43U : 0xa8bed8U;
            cube_arrow(end, y, 1, c);
            cube_middle(&cube_small, end-52, y, 64, v->value, c, 256U);
            cube_arrow(end-104, y, -1, c);
            end -= 126;
        }
        int x = left+58;
        const char *name = cube_title(v->label[i], words, sizeof(words));
        const struct cube_font *font = lit && cube_width(&cube_big, name) <= end-x ?
                                       &cube_big : &cube_small;
        cube_text(font, x, y, name, lit ? 0xffffffU : 0xc7d4eaU, 256U, end-x);
    }
    /* Replace the screen's actions instead of leaving them visible
     * underneath the panel's own buttons. */
    fb = hold;
    quick_swap(cube_back, at);
    fb = (volatile u8 *)cube_back;
    cube_fill(0, 420, CW, CH-420, 0, 256U);
    for (int i = 0; i < 2; i++) {
        int x = left+97+i*191, y = 444;
        const char *name = cube_title(i ? v->open : v->back, words, sizeof(words));
        cube_key(x, y, i ? "A" : "B", i ? 0x00e397U : 0xe40052U, 256U);
        cube_text(&cube_small, x+43, y, name, 0xfafafeU, 256U, 127);
    }
    fb = hold;
    quick_swap(cube_back, (struct quick_rect){0, 420, CW, CH});
    return (struct quick_rect){0, top, CW, CH};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(cube_back);
    (void)cube_text(&cube_big, 360 - cube_width(&cube_big, goodbye_title()) / 2, 250, goodbye_title(), 0xffffffU, 256U, 600);
    goodbye_give(cube_back);
}
#endif
