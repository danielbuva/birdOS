/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Tumbler: the menu on a Ferris wheel at dusk (apps/tumbler/README.md). On Home
 * the nine roots are its cabins, and Left and Right turn the wheel until the
 * one you want is at the bottom, where you board. Inside a root the wheel moves
 * to the side and the rows ride its rim: the list is a curve, and Up and Down
 * turn it. A new level spins the wheel on, B spins it back. The words are in
 * place at the end of each turn and no press waits for one. Nothing wakes at
 * rest.
 *
 * The sky is drawn once. A frame of a turn copies it and draws the wheel. Only
 * screen lines that differ from the last frame are written. Built only as a
 * look; part of bird-launcher.c. All drawing is our own; the letters and icons
 * are xmbird's generated tables. */

#define INK_PAPER 0x231b45U
#define INK_TEXT 0xfff3dfU
#define INK_SOFT 0xb9a8d0U
#define INK_BACK 0x17122eU
#include "../fantail/draw.h"

#ifndef TTURN_MS
#define TTURN_MS 160U       /* 0: every press cuts */
#endif
#define TFRAME_MS 16U
#define TSTEEL 0x8d7fb8U
#define TFAINT 0x5d5090U
#define TLAMP 0xffd36bU
#define TPINK 0xff7fa8U

static u32 tm_sky[INK_SW * INK_FOOT] __attribute__((aligned(16)));
static u32 tm_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static union {
    u32 sheet[INK_W * 384];
    u32 art[288 * 272];
} tm_scratch;

static struct {
    int shown, flip, sky;
    u32 view, page, place, level, chosen;
    float turn;                 /* degrees the wheel still has to go */
    u64 started, next, foot;
} tm_at;

/* Sine and cosine of an angle in degrees, good to a thousandth. */
static float tm_sin(float deg) {
    while (deg > 180.0f) deg -= 360.0f;
    while (deg < -180.0f) deg += 360.0f;
    if (deg > 90.0f) deg = 180.0f - deg;
    if (deg < -90.0f) deg = -180.0f - deg;
    float x = deg * 0.01745329f, x2 = x * x;
    return x * (1.0f - x2 / 6.0f * (1.0f - x2 / 20.0f * (1.0f - x2 / 42.0f)));
}
static float tm_cos(float deg) { return tm_sin(deg + 90.0f); }

/* The dusk, the town below and its lights: drawn once. */
static void tm_paint_sky(void) {
    static const struct { short y; u32 tone; } band[] = {
        {0, 0x17123aU}, {180, 0x3c2a6aU}, {300, 0x8a467cU}, {370, 0xe0785fU}, {440, 0xf7b267U},
    };
    ink_into(tm_sky, INK_SW, INK_FOOT);
    for (u32 b = 0U; b + 1U < sizeof(band) / sizeof(band[0]); b++)
        for (int y = band[b].y; y < band[b + 1U].y; y++)
            ink_fill(0, y, INK_SW, y + 1,
                     ink_mix(band[b].tone, band[b + 1U].tone,
                             (u32)((y - band[b].y) * 256 / (band[b + 1U].y - band[b].y))), 256U);
    u32 n = 12345U;
    for (int i = 0; i < 70; i++) {
        n = n * 1103515245U + 12345U;
        int x = (int)((n >> 8) % 718U), y = (int)((n >> 3) % 230U);
        ink_fill(x, y, x + 2, y + 2, 0xffffffU, 60U + (n & 127U));
    }
    /* Roofs, far and near, with windows lit. */
    for (int x = 0, i = 0; x < INK_SW; i++) {
        n = n * 1103515245U + 12345U;
        int w = 34 + (int)((n >> 9) % 40U), h = 24 + (int)((n >> 17) % 34U);
        ink_fill(x, INK_FOOT - h, x + w, INK_FOOT, i & 1 ? 0x2a1c46U : 0x201538U, 256U);
        for (int wy = INK_FOOT - h + 7; wy < INK_FOOT - 8; wy += 11)
            for (int wx = x + 6; wx + 4 < x + w - 4; wx += 11) {
                n = n * 1103515245U + 12345U;
                if ((n >> 13 & 7U) < 2U) ink_fill(wx, wy, wx + 4, wy + 5, TLAMP, 170U);
            }
        x += w;
    }
    tm_at.sky = 1;
}

/* A line two pixels wide, stepped along its longer side. */
static void tm_line(float ax, float ay, float bx, float by, u32 tone) {
    float dx = bx - ax, dy = by - ay;
    float ex = dx < 0.0f ? -dx : dx, ey = dy < 0.0f ? -dy : dy;
    int steps = (int)(ex > ey ? ex : ey);
    if (steps < 1) return;
    float sx = dx / (float)steps, sy = dy / (float)steps;
    for (int i = 0; i <= steps; i++, ax += sx, ay += sy) {
        int x = (int)ax, y = (int)ay;
        if (x < 0 || y < ink_top || x >= ink_w - 1 || y >= ink_end - 1) continue;
        u32 *at = ink_to + y * ink_w + x;
        at[0] = tone, at[1] = tone, at[ink_w] = tone, at[ink_w + 1] = tone;
    }
}

/* The wheel's frame: legs, two rims, spokes and lamps, turned by `spin`. */
static void tm_wheel(float cx, float cy, float r, float spin) {
    float px = cx, py = cy;
    ink_segment(cx, cy, cx - r * 0.42f, (float)INK_FOOT + 6.0f, 4.0f, TFAINT);
    ink_segment(cx, cy, cx + r * 0.42f, (float)INK_FOOT + 6.0f, 4.0f, TFAINT);
    for (int i = 0; i < 12; i++) {
        float a = spin + (float)i * 30.0f;
        tm_line(cx, cy, cx + r * tm_cos(a), cy + r * tm_sin(a), TFAINT);
    }
    for (int ring = 0; ring < 2; ring++) {
        float rr = ring ? r : r - 14.0f;
        px = cx + rr, py = cy;
        for (int i = 1; i <= 60; i++) {
            float a = (float)i * 6.0f, x = cx + rr * tm_cos(a), y = cy + rr * tm_sin(a);
            tm_line(px, py, x, y, ring ? TSTEEL : TFAINT);
            px = x, py = y;
        }
    }
    for (int i = 0; i < 36; i++) {
        float a = spin + (float)i * 10.0f;
        float x = cx + r * tm_cos(a), y = cy + r * tm_sin(a);
        if (x < -4.0f || x > 724.0f || y < -4.0f || y > (float)INK_FOOT) continue;
        ink_disc(x, y, 2.6f, i % 3 ? TLAMP : TPINK);
    }
    ink_disc(cx, cy, 15.0f, TSTEEL);
    ink_disc(cx, cy, 6.0f, TLAMP);
}

/* A cabin hanging from (x, y): a domed roof, a painted body, a lit window. */
static void tm_cabin(int x, int y, int w, int h, u32 hue, u32 icon, int lit) {
    int x0 = x - w / 2, top = y + 6;
    tm_line((float)x, (float)y, (float)x, (float)top, TSTEEL);
    if (lit) ink_box(x0 - 4, top - 4, x0 + w + 4, top + h + 4, 16, TLAMP);
    ink_box(x0, top, x0 + w, top + h, 13, hue);
    ink_fill(x0 + 4, top + h / 4, x0 + w - 4, top + h / 4 + 2, 0xffffffU, 120U);
    ink_fill(x0, top + h - 10, x0 + w, top + h - 7, 0x000000U, 70U);
    ink_icon(x, top + h / 2 + 2, icon, h > 44 ? 34 : 22, 0xffffffU);
    ink_disc((float)x, (float)y, 3.5f, TLAMP);
}

static void tm_home(float turn) {
    u32 count = view == VIEW_MENU && !menu_page ? menu_row_count : 0U;
    float cx = 248.0f, cy = 214.0f, r = 158.0f;
    char words[96];
    if (count > 10U) count = 10U;
    float step = count ? 360.0f / (float)count : 36.0f;
    tm_wheel(cx, cy, r, 90.0f + turn);
    /* The others first, the one to board last, over them. */
    for (u32 n = 1U; n <= count; n++) {
        u32 i = (selection + n) % count, node = menu_row[i];
        float a = 90.0f + (float)((int)i - (int)selection) * step + turn;
        int lit = i == selection;
        u32 hue = ink_hue(node);
        if (row_is_muted(i)) hue = ink_mix(hue, INK_PAPER, 140U);
        if (lit) look_chosen((int)(cy + r) - 27, (int)(cy + r) + 27);
        tm_cabin((int)(cx + r * tm_cos(a)), (int)(cy + r * tm_sin(a)), lit ? 76 : 58,
                 lit ? 54 : 42, hue, ink_node_icon(node), lit);
    }
    (void)ink_text(&ink_big, 16, 28, ink_title(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24), INK_TEXT, 200);
    (void)ink_status(INK_SW - 16, 28, INK_TEXT);
    if (selection < count) {
        u32 node = menu_row[selection], muted = 0U, n = 0U;
        const struct menu_node *at = &menu_node[node];
        u8 behind[MENU_ROWS_MAX];
        if (at->kind == MENU_KIND_PAGE) n = menu_page_rows(node, behind, &muted);
        else if (at->kind == MENU_KIND_LIST && list_known(at->target)) n = list_count(at->target);
        /* The sign by the queue: what this cabin goes round with. */
        ink_box(478, 82, 704, 352, 14, INK_BACK);
        ink_box(484, 88, 698, 346, 10, 0x2b2052U);
        for (int i = 0; i < 9; i++) ink_disc(498.0f + (float)i * 23.3f, 82.0f, 3.0f, i & 1 ? TPINK : TLAMP);
        (void)ink_text(&ink_big, 500, 118, ink_title(at->label, words, sizeof(words)), TLAMP, 186);
        ink_fill(500, 140, 682, 142, TFAINT, 256U);
        if (at->kind == MENU_KIND_PAGE) {
            for (u32 j = 0U; j < n && j < 7U; j++)
                (void)ink_text(&ink_mid, 500, 166 + (int)j * 26,
                               ink_title(menu_node[behind[j]].label, words, sizeof(words)),
                               INK_TEXT, 186);
        } else if (n) {
            u32 length = append_number(words, 0U, n);
            words[length] = 0;
            (void)ink_text(&ink_big, 500, 190, words, INK_TEXT, 180);
            (void)ink_text(&ink_small, 500, 222, "inside", INK_SOFT, 180);
        }
    }
}

/* The game's picture, on a board at the hub. */
static void tm_board(void) {
    int wide = 168, high = (int)picture_height * wide / (int)picture_width;
    if (high > 190) high = 190, wide = (int)picture_width * high / (int)picture_height;
    int px = 104 - wide / 2, py = 230 - high / 2;
    ink_box(px - 8, py - 8, px + wide + 8, py + high + 8, 10, INK_BACK);
    for (int i = 0; i <= (wide + 16) / 24; i++)
        ink_disc((float)(px - 8 + i * 24), (float)(py - 8), 3.0f, i & 1 ? TPINK : TLAMP);
    art_draw(tm_scratch.art, picture_width, picture_blocks, picture_width, picture_height);
    u32 sx = (picture_width << 16) / (u32)wide, sy = (picture_height << 16) / (u32)high;
    for (int y = 0; y < high; y++) {
        const u32 *row = tm_scratch.art + (((u32)y * sy) >> 16) * picture_width;
        u32 *out = ink_to + (py + y) * ink_w + px;
        for (int x = 0; x < wide; x++) out[x] = row[((u32)x * sx) >> 16];
    }
}

#define TSTEP 11.5f         /* degrees between two rows on the rim */

static void tm_ride(u32 level, u32 root, float turn) {
    u32 count = current_count(), hue = root ? ink_hue(root) : TPINK;
    float cx = -36.0f, cy = 230.0f, r = 268.0f;
    char words[96], note[64];
    tm_wheel(cx, cy, r, turn);
    if (ink_picture_shown() && picture_width <= 288U && picture_height <= 272U) tm_board();
    struct game_facts facts;
    if (look_facts(&facts)) {
        /* The placard below the hub. */
        ink_box(6, 336, 164, 398, 10, INK_BACK);
        (void)ink_details_narrow(85, 348, 150, TLAMP, INK_TEXT);
    }
    for (int d = -5; d <= 5; d++) {
        int row = (int)selection + d;
        float a = (float)d * TSTEP + turn;
        if (row < 0 || row >= (int)count || a > 36.0f || a < -36.0f) continue;
        u32 item = item_on_row((u32)row);
        int lit = !d, muted, star;
        int x = (int)(cx + r * tm_cos(a)), y = (int)(cy + r * tm_sin(a));
        const char *name = item_name(item), *value;
        int left, right = INK_SW - 16;
        if (!name) continue;
        muted = view == VIEW_MENU && row_is_muted((u32)row);
        value = ink_row_value(item, &name);
        star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, words, sizeof(words));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, words, sizeof(words));
        else name = ink_system(name, words, sizeof(words));
        u32 paint = muted ? ink_mix(hue, INK_PAPER, 150U) : hue;
        left = x + (lit ? 42 : 26);
        if (lit) ink_box(left - 8, y - 23, right + 4, y + 23, 12, INK_BACK);
        else ink_box(left - 8, y - 17, right + 4, y + 17, 10, ink_mix(INK_PAPER, hue, 24U));
        tm_cabin(x, y - (lit ? 26 : 18), lit ? 60 : 38, lit ? 44 : 28, paint, ink_item_icon(item), lit);
        if (lit) left += 6;
        u32 ink = muted ? INK_SOFT : INK_TEXT;
        if (value) {
            char value_words[64];
            const char *text = ink_title(value, value_words, sizeof(value_words));
            int width = ink_width(&ink_mid, text);
            int chevrons = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
            if (width > 150) width = 150;
            if (chevrons) {
                (void)ink_text(&ink_mid, right - 14, y, ">", TLAMP, 16);
                (void)ink_text(&ink_mid, right - 32 - width, y, "<", TLAMP, 16);
                right -= 16;
            }
            (void)ink_text(&ink_mid, right - width, y, text, TLAMP, width + 4);
            right -= width + (chevrons ? 28 : 14);
        }
        int end = ink_text(lit ? &ink_big : &ink_mid, left, y, name, ink,
                           right - left - (star ? 28 : 0));
        if (star) ink_icon(end + 16, y, XI_STAR, 18, TLAMP);
    }
    if (level > 1U) {
        int end = ink_text(&ink_mid, 16, 30, ink_title(menu_node[root].label, words, sizeof(words)),
                           INK_SOFT, 160) + 10;
        end = ink_text(&ink_mid, end, 30, "/", INK_SOFT, 20) + 10;
        (void)ink_text(&ink_big, end, 28, ink_place(root, words, sizeof(words)), TLAMP, 520 - end);
    } else {
        (void)ink_text(&ink_big, 16, 28, ink_place(root, words, sizeof(words)), TLAMP, 480);
    }
    (void)ink_status(INK_SW - 16, 28, INK_TEXT);
    if (count) {
        u32 length = append_number(note, 0U, selection + 1U);
        note[length++] = ' ', note[length++] = '/', note[length++] = ' ';
        length = append_number(note, length, count);
        note[length] = 0;
        ink_box(12, INK_FOOT - 32, 24 + ink_width(&ink_small, note), INK_FOOT - 8, 8, INK_BACK);
        (void)ink_text(&ink_small, 18, INK_FOOT - 20, note, INK_TEXT, 100);
    } else if (view != VIEW_MENU) {
        (void)ink_text(&ink_mid, 300, 220, ink_note(menu_word[WORD_LOADING], words, sizeof(words)),
                       INK_SOFT, 300);
    }
    {
        const char *told = selected_note();
        if (told) {
            const char *shown = ink_note(told, words, sizeof(words));
            int width = ink_width(&ink_small, shown);
            if (width > 420) width = 420;
            ink_box(INK_SW - width - 32, INK_FOOT - 32, INK_SW - 12, INK_FOOT - 8, 8, INK_BACK);
            (void)ink_text(&ink_small, INK_SW - width - 22, INK_FOOT - 20, shown, TLAMP, 420);
        }
    }
}

/* The screen with the wheel `turn` degrees short of its place, into `to`. */
static void tm_draw(u32 *to, float turn) {
    u32 root, level;
    int sheet = view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH;
    if (!tm_at.sky) tm_paint_sky();
    ink_where(&root, &level);
    for (int i = 0; i < INK_SW * INK_FOOT / 2; i++) ((u64 *)to)[i] = ((const u64 *)tm_sky)[i];
    if (level && sheet) {
        ink_sheet(tm_scratch.sheet, 384, TPINK);
        ink_into(to, INK_SW, INK_FOOT);
        ink_box((INK_SW - INK_W) / 2 - 8, 20, (INK_SW + INK_W) / 2 + 8, 420, 16, INK_BACK);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(28 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = tm_scratch.sheet[y * INK_W + x];
        return;
    }
    ink_into(to, INK_SW, INK_FOOT);
    if (!level) tm_home(turn);
    else tm_ride(level, root, turn);
}

static void tm_frame_at(u64 now) {
    int shown = tm_at.shown;
    float turn = 0.0f;
#ifdef TUMBLER_ALWAYS_WHOLE /* for the test: every line written */
    shown = 0;
#endif
    if (tm_at.turn != 0.0f && now < tm_at.started + TTURN_MS) {
        u32 left = 256U - (u32)(now - tm_at.started) * 256U / (TTURN_MS ? TTURN_MS : 1U);
        turn = tm_at.turn * (float)(left * left) / 65536.0f;
    } else {
        tm_at.turn = 0.0f;
    }
    tm_draw(tm_back[!tm_at.flip], turn);
    ink_present(tm_back[!tm_at.flip], tm_back[tm_at.flip], shown);
    tm_at.flip = !tm_at.flip;
}

static int look_frame(void) {
    u32 root, level, place;
    u64 now = boot_ms();
    int may, same;
    float turn = 0.0f;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    may = tm_at.shown && look_may_animate() && !saver && !menu_dim_level;
    same = tm_at.shown && view == tm_at.view && menu_page == tm_at.page && place == tm_at.place;
    if (may && !same) {
        int sheet = view == VIEW_ADD || tm_at.view == VIEW_ADD || view == VIEW_CHOICES ||
                    tm_at.view == VIEW_CHOICES || view == VIEW_SEARCH;
        /* On a level: the wheel spins on. Back: the other way. */
        if (!sheet && level != tm_at.level) turn = level > tm_at.level ? 60.0f : -60.0f;
    } else if (may && selection != tm_at.chosen) {
        /* The same place, another row: turn from the one to the other, the
         * short way round on Home. */
        int moved = (int)selection - (int)tm_at.chosen;
        if (!level) {
            int count = menu_row_count > 10U ? 10 : (int)menu_row_count;
            if (moved > count / 2) moved -= count;
            if (moved < -count / 2) moved += count;
            turn = count ? (float)moved * 360.0f / (float)count : 0.0f;
        } else {
            if (moved > 3) moved = 3;
            if (moved < -3) moved = -3;
            turn = (float)moved * TSTEP;
        }
    }
    tm_at.turn = turn;
    /* One step already, so the first frame shows the press. */
    tm_at.started = now - TFRAME_MS;
    tm_at.view = view, tm_at.page = menu_page, tm_at.place = place, tm_at.level = level;
    tm_at.chosen = selection;
    tm_frame_at(now);
    ink_show_foot(&tm_at.foot, tm_at.shown, level);
    tm_at.shown = 1;
    tm_at.next = now + TFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the wheel against the evening, no cabins. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    tm_paint_sky();
    for (int i = 0; i < INK_SW * INK_FOOT / 2; i++) ((u64 *)tm_back[1])[i] = ((const u64 *)tm_sky)[i];
    ink_into(tm_back[1], INK_SW, INK_FOOT);
    tm_wheel(248.0f, 214.0f, 158.0f, 90.0f);
    ink_show(tm_back[1], 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

/* The d-pad on Home turns the wheel: Right and Down bring the next cabin. */
static int look_press(u32 code, int *redraw) {
    u32 count = menu_row_count > 10U ? 10U : menu_row_count, next = selection;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state || !count) return 0;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_UP) next = (selection + count - 1U) % count;
    else if (code == BTN_DPAD_RIGHT || code == BTN_DPAD_DOWN) next = (selection + 1U) % count;
    else return 0;
    if (next == selection) return 1;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, menu_row[next]);
    *redraw = 1;
    chime(CHIME_MOVE);
    return 1;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (tm_at.turn == 0.0f || saver || menu_dim_level) return timeout_ms;
    wait = tm_at.next > now ? tm_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (tm_at.turn == 0.0f || saver || menu_dim_level || now < tm_at.next) return;
    tm_at.next = now + TFRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    tm_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* The evening at the wheel: a string of lamps, and each thing in a cabin of its
 * own that hangs from the rim. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u32 hue[QUICK_ROWS] = {0xd9486eU, 0x2f8f8aU, 0xc9821fU, 0x4f63c4U, 0x8a4fb0U, 0x4f6d7aU};
    char text[64];
    int h = 118 + v->count * 50, x0 = 170, x1 = 550, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_box(x0 - 3, top - 3, x1 + 3, bottom + 3, 27, TSTEEL);
    ink_box(x0, top, x1, bottom, 24, INK_PAPER);
    ink_text(&ink_mid, x0 + 24, top + 28, v->title, INK_TEXT, 200);
    if (v->battery[0])
        ink_text(&ink_small, x1 - 24 - ink_width(&ink_small, v->battery), top + 28, v->battery, INK_SOFT, 80);
    for (int x = x0 + 20; x < x1 - 14; x += 26)
        ink_disc((float)x, (float)(top + 52), 3.5f, ((x - x0) / 26 & 1) ? TPINK : TLAMP);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 88 + row * 50, lit = row == v->at, left = lit ? x0 + 22 : x0 + 34;
        int right = lit ? x1 - 22 : x1 - 34;
        ink_segment((float)INK_SW / 2, (float)(mid - 24), (float)INK_SW / 2, (float)(mid - 18), 2.0f, TSTEEL);
        if (lit) ink_box(left - 4, mid - 23, right + 4, mid + 24, 19, TLAMP);
        ink_box(left, mid - 19, right, mid + 20, 15, lit ? hue[row] : ink_mix(INK_PAPER, hue[row], 150U));
        ink_fill(left + 6, mid - 11, right - 6, mid - 9, 0xffffffU, 90U);
        ink_text(&ink_mid, left + 18, mid + 2, ink_title(v->label[row], text, sizeof(text)), INK_TEXT, 190);
        if (row == v->light) {
            int at = right - 10 - 16 - ink_width(&ink_small, v->value);
            ink_text(&ink_small, at, mid + 2, v->value, INK_TEXT, 80);
            ink_text(&ink_small, at - 16, mid + 2, "<", INK_TEXT, 20);
            ink_text(&ink_small, right - 10 - 10, mid + 2, ">", INK_TEXT, 20);
        }
    }
    int x = x0 + 30, y = bottom - 24;
    x = ink_text(&ink_small, x, y, "A  ", TLAMP, 40);
    x = ink_text(&ink_small, x, y, ink_note(v->open, text, sizeof(text)), INK_SOFT, 130) + 24;
    x = ink_text(&ink_small, x, y, "B  ", TLAMP, 40);
    ink_text(&ink_small, x, y, ink_note(v->back, text, sizeof(text)), INK_SOFT, 130);
    return (struct quick_rect){x0 - 3, top - 3, x1 + 3, bottom + 3};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    ink_into(tm_back[1], INK_SW, INK_FOOT);
    (void)ink_text(&ink_big, 360 - ink_width(&ink_big, goodbye_title()) / 2, 80, goodbye_title(), 0xffffffU, 640);
    ink_show(tm_back[1], 0, INK_FOOT);
    goodbye_foot(INK_FOOT);
}
#endif
