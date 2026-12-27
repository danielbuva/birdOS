/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Warbler: the menu as a classic music player (apps/warbler/README.md). The top
 * window shows the clock, what is lit and where it is in the list; the list
 * window holds the menu's own rows. The menu is the launcher's: tree, lists,
 * settings, search and launches. This file only draws it. Part of
 * bird-launcher.c. Every frame is composed out of sight and copied.
 *
 * -DWARBLER_STILL: no bars that jump and no running title, to measure against. */

#define WB_X 4 /* the player stands left; the cover's window is beside it */
#include "../../apps/warbler-deck/skin.h"
#include "skin.generated.h"
#include "../xmbird/zones.generated.h"

#define WB_FRAME_MS 50U     /* while the bars fall */
#define WB_SCROLL_MS 250U   /* a step of a long title */
#define WB_SCROLL_FOR 8000U /* after the last press; then it rests */
#define WB_FBIO_WAIT_VSYNC 0x40044620UL
#ifndef WB_SKIN_PATH        /* Warbler Deck leaves a person's skin here */
#define WB_SKIN_PATH LIVE_STORAGE_ROOT "/.config/bird-apps/warbler-deck/skin.bin"
#endif

/* The chosen game's cover, read when nothing is pressed. */
#define INK_PAPER 0U
#define INK_TEXT 0U
#define INK_SOFT 0U
#define INK_BACK 0U
#include "../fantail/draw.h"
static union { u32 art[288 * 272]; } wb_scratch;
#define CV_W 142
#define CV_H 196
#define CV_SLOTS 4U
#define CV_SCRATCH wb_scratch.art
#include "../flock/covers.h"

#define WB_ART_X 560 /* the cover's window */
#define WB_ART_W 156

static struct wb_skin wb_skin;
static u32 wb_back[WB_W * WB_H] __attribute__((aligned(4096)));
static struct wb_now wb_state = {.minutes = -1, .position = -1, .kbps = -1, .khz = -1};
static char wb_title[192], wb_place[48];
static int wb_shown, wb_unpacked, wb_own_looked;
static u64 wb_input_ms, wb_next_ms, wb_scroll_ms, wb_minute_ms;
static u32 wb_jump;         /* frames of bars still to show */

static struct {
    char zone[64];
    u8 known, twelve;
} wb_clock;

static void wb_unpack(void) {
    u32 *out = (u32 *)&wb_skin;
    if (wb_unpacked) return;
    wb_unpacked = 1;
    for (u32 i = 0U; i < sizeof(wb_run); i += 2U) {
        u32 colour = wb_colour[wb_run[i + 1U]];
        for (u32 n = wb_run[i]; n; n--) *out++ = colour;
    }
}

/* A person's skin, made by the player from their .wsz: a whole block or nothing.
 * Looked for once, when applications are ready, so nothing waits for it. */
static __attribute__((noinline, minsize)) int wb_read_skin(void) {
    u32 header[2];
    u8 *to = (u8 *)&wb_skin;
    u64 done = 0U;
    long fd = fixed_open(WB_SKIN_PATH, O_RDONLY | O_NONBLOCK);
    if (fd < 0) return 0;
    if (sys_read((int)fd, header, sizeof(header)) != sizeof(header) ||
        header[0] != WB_MAGIC || header[1] != WB_PIXELS) {
        sys_close((int)fd);
        return 0;
    }
    ((u32 *)to)[0] = header[0], ((u32 *)to)[1] = header[1];
    for (done = sizeof(header); done < sizeof(wb_skin);) {
        long got = sys_read((int)fd, to + done, sizeof(wb_skin) - done);
        if (got <= 0) break;
        done += (u64)got;
    }
    sys_close((int)fd);
    if (done == sizeof(wb_skin)) return 1;
    wb_unpacked = 0;        /* a cut file: ours again */
    wb_unpack();
    return 0;
}

/* ---- the time ---- */

struct wb_date { u32 month, day, hour, minute, second; long year; };

static struct wb_date wb_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct wb_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = yoe + era * 400 + (date.month <= 2 ? 1 : 0);
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    date.second = (u32)(left % 60);
    return date;
}

static long wb_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    return era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long wb_change(long year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = wb_days(year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? wb_days(year + 1, 1, 1) : wb_days(year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long wb_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end, year;
    for (const char *at = wb_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = wb_date_of(utc + rule->std * 60L).year;
    start = wb_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = wb_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static __attribute__((noinline, minsize)) void wb_read_clock(void) {
    char text[1024];
    long count;
    if (wb_clock.known || !storage_ready) return;
    wb_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(wb_clock.zone) && line[5 + n] > ' ') {
                wb_clock.zone[n] = line[5 + n];
                n++;
            }
            wb_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) wb_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* ---- what is shown ---- */

static __attribute__((noinline, minsize)) u32 wb_append(char *out, u32 length, u32 room,
                                                        const char *text) {
    while (text && *text && length + 1U < room) out[length++] = *text++;
    out[length] = 0;
    return length;
}

/* A setting's value, and its name without it. */
static __attribute__((noinline, minsize)) const char *wb_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return 0;
    text += string_length(node->label) < string_length(text) ? string_length(node->label) : 0U;
    while (*text == ' ') text++;
    *name = node->label;
    return text;
}

/* Where we are: the row of Home this page hangs from, and the page itself. */
static __attribute__((noinline, minsize)) void wb_read_place(void) {
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    u32 root = node, length = 0U;
    while (root && menu_parent(root)) root = menu_parent(root);
    if (!node) {
#ifdef BIRD_GOODBYE
        (void)wb_append(wb_place, 0U, sizeof(wb_place), LOOK_SAYS("HOME"));
#else
        (void)wb_append(wb_place, 0U, sizeof(wb_place), menu_node[MENU_NODE_HOME].label);
#endif
        return;
    }
    if (root != node) {
        length = wb_append(wb_place, 0U, sizeof(wb_place), menu_node[root].label);
        length = wb_append(wb_place, length, sizeof(wb_place), " / ");
    }
    const char *name = view == VIEW_GAMES && active_system != ports_system(&catalog)
                           ? catalog_system_name(active_system) : menu_node[node].label;
    (void)wb_append(wb_place, length, sizeof(wb_place), name);
}

/* The running title: what matters most about the lit row. */
static __attribute__((noinline, minsize)) void wb_read_title(void) {
    u32 length = 0U, count = current_count();
    char number[12];
    const char *name, *value, *note;
    u32 item;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        length = wb_append(wb_title, 0U, sizeof(wb_title), menu_word[WORD_REPLACE]);
        length = wb_append(wb_title, length, sizeof(wb_title), "?  A: YES  B: ");
        (void)wb_append(wb_title, length, sizeof(wb_title), menu_word[WORD_KEEP]);
        return;
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        length = wb_append(wb_title, 0U, sizeof(wb_title), menu_word[WORD_QUEUED]);
        length = wb_append(wb_title, length, sizeof(wb_title), ": ");
        (void)wb_append(wb_title, length, sizeof(wb_title), pending_launch_name(&pending_launch));
        return;
    }
    if (view == VIEW_SEARCH) {
        length = wb_append(wb_title, 0U, sizeof(wb_title), menu_word[WORD_SEARCH_HINT]);
        if (search_length) {
            length = 0U;
            for (u32 i = 0U; i < search_length; i++) wb_title[length++] = search_query[i];
            wb_title[length++] = '_';
            wb_title[length] = 0;
        }
        return;
    }
    wb_title[0] = 0;
    if (!count) {
        if (view != VIEW_MENU) (void)wb_append(wb_title, 0U, sizeof(wb_title), menu_word[WORD_LOADING]);
        return;
    }
    item = view == VIEW_CHOICES ? choices.item : item_on_row(selection);
    name = item_name(item);
    if (!name) return;
    value = wb_value(item, &name);
    number[append_number(number, 0U, (view == VIEW_CHOICES ? 0U : selection) + 1U)] = 0;
    length = wb_append(wb_title, 0U, sizeof(wb_title), number);
    length = wb_append(wb_title, length, sizeof(wb_title), ". ");
    length = wb_append(wb_title, length, sizeof(wb_title), name);
    if (value) {
        length = wb_append(wb_title, length, sizeof(wb_title), " ");
        length = wb_append(wb_title, length, sizeof(wb_title), value);
    }
    note = view == VIEW_CHOICES ? choices_note() : selected_note();
    if (!note && item < ITEM_MEDIA && view != VIEW_GAMES)
        note = catalog_system_name(catalog_entry_system(item));
    if (note) {
        length = wb_append(wb_title, length, sizeof(wb_title), " (");
        length = wb_append(wb_title, length, sizeof(wb_title), note);
        length = wb_append(wb_title, length, sizeof(wb_title), ")");
    }
    /* A game's details ride along in the song title, as a player's do. */
    struct look_lines told;
    if (view != VIEW_CHOICES && view != VIEW_ADD && look_lines(&told, 0)) {
        length = wb_append(wb_title, length, sizeof(wb_title), " - ");
        length = wb_append(wb_title, length, sizeof(wb_title), told.who);
        if (told.what[0]) {
            length = wb_append(wb_title, length, sizeof(wb_title), " - ");
            (void)wb_append(wb_title, length, sizeof(wb_title), told.what);
        }
    }
}

static void wb_read_state(void) {
    struct timespec now = {0, 0};
    u32 count = current_count();
    struct wb_date date;
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    date = wb_date_of((long)now.sec + wb_offset((long)now.sec));
    wb_minute_ms = boot_ms() + (60U - date.second) * 1000U;
    /* Hours and minutes where a song has minutes and seconds. */
    wb_state.minutes = wb_clock.twelve ? (int)(date.hour % 12U ? date.hour % 12U : 12U)
                                       : (int)date.hour;
    wb_state.seconds = (int)date.minute;
    wb_state.title = wb_title;
    /* The slider: how far down the list. The volume bar: the battery. */
    wb_state.position = count > 1U ? (int)(selection * 1000U / (count - 1U)) : -1;
    wb_state.volume = battery_percent < 0 ? 0 : battery_percent > 100 ? 100 : battery_percent;
}

/* ---- the list ---- */

static __attribute__((noinline, minsize)) void wb_line(int row, const char *text, const char *right,
                                                       u32 color, int lit, int width) {
    int y = WB_ROW_Y + row * WB_ROW_H;
    u32 room = (u32)(width / 12), taken = 0U;
    if (lit) look_chosen(y - 2, y - 2 + WB_ROW_H);
    if (lit) rectangle(WB_ROW_X - 2, y - 2, width + 4, WB_ROW_H, wb_skin.selected);
    if (right) {
        taken = (u32)string_length(right);
        if (taken > room / 2U) taken = room / 2U;
        draw_text_limited(WB_ROW_X + width - (int)taken * 12, y, right, 2, color, taken);
        taken++;
    }
    draw_text_limited(WB_ROW_X, y, text, 2, color, room - taken);
}

/* A muted or locked row: half way to the ground behind it. */
static u32 wb_faint(u32 color) {
    return ((color & 0xfefefeU) >> 1) + ((wb_skin.ground & 0xfefefeU) >> 1);
}

static __attribute__((noinline, minsize)) void wb_rows(int width) {
    u32 count = view == VIEW_ADD ? add_rows() : current_count();
    u32 top = selection >= WB_ROWS ? selection - WB_ROWS + 1U : 0U;
    if (!count) {
        if (view != VIEW_MENU)
            wb_line(0, menu_word[WORD_LOADING], 0, wb_skin.text, 0, width);
        return;
    }
    for (u32 row = 0U; row < WB_ROWS && top + row < count; row++) {
        u32 i = top + row, item = item_on_row(i), color = wb_skin.text;
        const char *name = item_name(item), *value;
        char text[160], number[12];
        u32 length;
        if (!name) continue;
        value = wb_value(item, &name);
        number[append_number(number, 0U, i + 1U)] = 0;
        length = wb_append(text, 0U, sizeof(text), number);
        length = wb_append(text, length, sizeof(text), ". ");
        (void)wb_append(text, length, sizeof(text), name);
        if (view == VIEW_ADD && add_row_is_member(i)) value = "*";
        else if (!value && view != VIEW_FAVORITES && is_item_favorite(item)) value = "*";
        if (i == selection) color = wb_skin.current;
        if (view == VIEW_MENU && row_is_muted(i)) color = wb_faint(color);
        wb_line((int)row, text, value, color, i == selection, width);
    }
    wb_list_bar(wb_back, &wb_skin, selection < count ? selection : 0U, count);
}

/* A game's or a system's emulator and power. */
static __attribute__((noinline, minsize)) void wb_choose(int width) {
    for (u32 row = 0U; row < current_count(); row++) {
        u32 color = !row && !choices.emulators ? wb_faint(wb_skin.text)
                    : row == selection ? wb_skin.current : wb_skin.text;
        wb_line((int)row * 2, menu_word[row ? WORD_POWER : WORD_EMULATOR],
                row ? choices_power_text() : choices_core_text(), color, row == selection, width);
    }
}

/* What was found above, the keys below: together the nine rows. */
static __attribute__((noinline, minsize)) void wb_find(void) {
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    if (search_length && !search_count)
        wb_line(0, menu_word[WORD_NO_MATCH], 0, wb_skin.text, 0, WB_ROW_W);
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        const char *name = item_name(item_on_row(first + i));
        u32 lit = first + i == selection;
        if (name) wb_line((int)i, name, 0, lit ? wb_skin.current : wb_skin.text, (int)lit, WB_ROW_W);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = WB_ROW_X + (int)search_key_column(key) * 48;
        int y = WB_ROW_Y + (int)(SEARCH_ROWS + search_key_row(key)) * WB_ROW_H;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *label = !wide ? letter
                            : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
        if (lit) rectangle(x - 2, y - 2, wide ? 92 : 40, WB_ROW_H, wb_skin.selected);
        draw_text_limited(x + (wide ? 2 : 12), y, label, 2, lit ? wb_skin.current : wb_skin.text,
                          wide ? 7U : 1U);
    }
}

/* A window beside the player for the chosen game: its cover, and its console
 * under it. Drawn while fb is the composed page. */
static __attribute__((noinline, minsize)) void wb_art(void) {
    u32 item = current_count() && view != VIEW_ADD && view != VIEW_SEARCH && view != VIEW_CHOICES
                   ? item_on_row(selection) : ITEM_NONE;
    rectangle(WB_ART_X, 0, WB_ART_W, WB_H, 0x66728aU);
    rectangle(WB_ART_X + 2, 2, WB_ART_W - 4, WB_H - 4, wb_skin.ground);
    /* the title bar, striped as the player's is */
    for (int y = 9; y < 24; y += 5) rectangle(WB_ART_X + 12, y, WB_ART_W - 24, 2, wb_faint(wb_skin.text));
    if (item >= ITEM_MEDIA) return;
    const struct cv_cover *art = cv_get(item);
    ink_into(wb_back, WB_W, WB_H);
    if (art && art->w) cv_put(art, WB_ART_X + (WB_ART_W - art->w) / 2, 34 + (CV_H - art->h) / 2);
    /* The console, a word or two to a line. */
    const char *name = catalog_system_name(catalog_entry_system(item));
    for (int y = 34 + CV_H + 14; *name && y < WB_H - 24; y += 20) {
        u32 length = 0U, cut = 0U;
        while (name[length] && length < 12U) {
            if (name[length] == ' ') cut = length;
            length++;
        }
        if (name[length] && name[length] != ' ' && cut) length = cut;
        draw_text_limited(WB_ART_X + (WB_ART_W - (int)length * 12) / 2, y, name, 2, wb_skin.text, length);
        name += length;
        while (*name == ' ') name++;
    }
}

/* The shut equalizer's bar says where we are, and how full the battery is. */
static __attribute__((noinline, minsize)) void wb_strip(void) {
    char battery[12];
    u32 length = 0U;
    wb_eq_shut(wb_back, &wb_skin);
    rectangle(WB_X + 40, WB_UNDER_Y + 4, 400, 20, wb_skin.ground);
    draw_text_limited(WB_X + 48, WB_UNDER_Y + 7, wb_place, 2, wb_skin.text, 24U);
    int end = WB_X + 434;
    if (battery_percent < 0 || battery_percent > 100 || !bar_battery()) {
        (void)draw_bar_marks(rectangle, end, WB_UNDER_Y + 5, wb_skin.current);
        return;
    }
    if (charging_state == 1) battery[length++] = '+';
    length = append_number(battery, length, (u32)battery_percent);
    battery[length++] = '%';
    battery[length] = 0;
    draw_text_limited(end - (int)length * 12, WB_UNDER_Y + 7, battery, 2, wb_skin.current, length);
    (void)draw_bar_marks(rectangle, end - (int)length * 12 - 8, WB_UNDER_Y + 5, wb_skin.current);
}

static __attribute__((noinline, minsize)) void wb_copy(int top, int end) {
    const xrgb_quad *from = (const xrgb_quad *)(wb_back + (u32)top * WB_W);
    volatile xrgb_quad *to = (volatile xrgb_quad *)(fb + (u64)(u32)top * RG34XX_FB_STRIDE);
    u32 ignored = 0U;
    (void)sys_ioctl(fb_fd, WB_FBIO_WAIT_VSYNC, &ignored);
    BIRD_PROFILE_RECTANGLE(0, top, WB_W, end - top);
    for (u32 n = (u32)(end - top) * WB_W / 4U; n; n -= 2U, from += 2, to += 2) {
        to[0] = from[0];
        to[1] = from[1];
    }
    framebuffer_barrier();
}

/* The player window alone: a step of the bars or of the title. */
static void wb_top(void) {
    wb_main(wb_back, &wb_skin, &wb_state);
    wb_copy(WB_MAIN_Y, WB_UNDER_Y);
}

static __attribute__((noinline, minsize)) void wb_compose(void) {
    volatile u8 *display = fb;
    wb_read_state();
    wb_read_title();
    wb_read_place();
    xrgb_quad *clear = (xrgb_quad *)wb_back;
    for (u32 i = 0U; i < WB_W * WB_H / 4U; i += 2U) {
        clear[i] = 0U;
        clear[i + 1U] = 0U;
    }
    wb_main(wb_back, &wb_skin, &wb_state);
    fb = (volatile u8 *)wb_back;
    wb_strip();
    wb_list(wb_back, &wb_skin);
    if (view == VIEW_SEARCH) wb_find();
    else if (view == VIEW_CHOICES) wb_choose(WB_ROW_W);
    else wb_rows(WB_ROW_W);
    wb_art();
    fb = display;
    wb_copy(0, WB_H);
}

/* ---- the six ---- */

static int look_frame(void) {
    if (!look_screen()) return 0;
    wb_unpack();
    wb_read_clock();
    cv_want = ITEM_NONE; /* this frame says what it lacks */
    wb_compose();
    wb_shown = 1;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the windows, with an empty list. */
static int look_startup(void) {
    volatile u8 *display = fb;
    if (!look_screen()) return 0;
    /* The pad is there: the whole first frame follows at once. */
    if (input_fd >= 0) return 1;
    wb_unpack();
#ifdef BIRD_GOODBYE
    wb_state.title = LOOK_SAYS("HOME");
#else
    wb_state.title = menu_node[MENU_NODE_HOME].label;
#endif
    wb_main(wb_back, &wb_skin, &wb_state);
    fb = (volatile u8 *)wb_back;
    wb_eq_shut(wb_back, &wb_skin);
    wb_list(wb_back, &wb_skin);
    wb_art();
    fb = display;
    wb_copy(0, WB_H);
    pending_render_invalid = 0U;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {
    u64 now = boot_ms();
    wb_input_ms = now;
    wb_state.scroll = 0U;
    wb_scroll_ms = now + 1000U;
#ifndef WARBLER_STILL
    if (look_may_animate()) {
        wb_jump = 10U;
        wb_next_ms = now + WB_FRAME_MS;
    }
#endif
}

static int wb_lit(void) { return wb_shown && !menu_dim_level && !saver; }

static int wb_bars_moving(void) {
    if (wb_jump) return 1;
    for (int i = 0; i < WB_BARS; i++)
        if (wb_state.bar[i] | wb_state.peak[i]) return 1;
    return 0;
}

static int wb_title_runs(u64 now) {
#ifdef WARBLER_STILL
    (void)now;
    return 0;
#else
    return look_may_animate() && now - wb_input_ms < WB_SCROLL_FOR &&
           wb_length(wb_title) > WB_TITLE_CHARS;
#endif
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!wb_lit()) return timeout_ms;   /* dimmed: nothing wakes for us */
    if (lk_idle_wanted()) return 0U;
    due = wb_minute_ms;                 /* the clock, while somebody may look */
    if (wb_bars_moving() && wb_next_ms < due) due = wb_next_ms;
    if (wb_title_runs(now) && wb_scroll_ms < due) due = wb_scroll_ms;
    due = due > now ? due - now : 0U;
    return due < timeout_ms ? due : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int changed = 0;
    if (look_hold_over(now) && wb_shown) look_input();
    /* Applications are ready: a person's own skin, once. */
    if (!wb_own_looked && storage_ready && wb_shown) {
        long ready = fixed_open("/run/bird/application-contract-ready", O_RDONLY);
        if (ready >= 0) {
            sys_close((int)ready);
            wb_own_looked = 1;
            if (wb_read_skin()) wb_compose();
        }
    }
    if (!wb_lit()) return;
    if (lk_idle_wanted()) {
        lk_idle();
        if (look_screen()) wb_compose();
        return;
    }
    if (now >= wb_minute_ms) {
        wb_read_state();
        changed = 1;
    }
    if (wb_bars_moving() && now >= wb_next_ms) {
        /* Not sound: the bars jump at a press and fall back. */
        u32 seed = (u32)selection * 2654435761U + wb_jump * 40503U;
        for (int i = 0; i < WB_BARS; i++) {
            int bar = wb_state.bar[i] > 2 ? wb_state.bar[i] - 2 : 0;
            if (wb_jump > 6U) {
                seed = seed * 1103515245U + 12345U;
                int up = 4 + (int)((seed >> 16) % 13U) - i / 3;
                if (up > bar) bar = up;
            }
            wb_state.bar[i] = (u8)bar;
            if (bar >= wb_state.peak[i]) wb_state.peak[i] = (u8)bar;
            else if (wb_state.peak[i]) wb_state.peak[i]--;
        }
        if (wb_jump) wb_jump--;
        wb_next_ms = now + WB_FRAME_MS;
        changed = 1;
    }
    if (wb_title_runs(now) && now >= wb_scroll_ms) {
        wb_state.scroll++;
        wb_scroll_ms = now + WB_SCROLL_MS;
        changed = 1;
    }
    if (changed) wb_top();
}

/* ---- the panel on the Menu button (bird-quick.h) ---- */

static struct quick_rect look_panel_draw(const struct quick_view *v) {
    const struct { int x, y, w, h; } at = {108, 52, 504, 376};
    rectangle(at.x, at.y, at.w, at.h, wb_skin.text);
    rectangle(at.x + 3, at.y + 3, at.w - 6, at.h - 6, wb_skin.ground);
    /* the title bar, striped as the player's is */
    for (int y = at.y + 14; y < at.y + 44; y += 6) rectangle(at.x + 16, y, at.w - 32, 2, wb_faint(wb_skin.text));
    int title = (int)string_length(v->title) * 18;
    rectangle(at.x + (at.w - title) / 2 - 14, at.y + 10, title + 28, 38, wb_skin.ground);
    draw_text_limited(at.x + (at.w - title) / 2, at.y + 19, v->title, 3, wb_skin.current, 16);
    for (int i = 0; i < v->count; i++) {
        int y = at.y + 62 + i * (v->count > 5 ? 46 : 50);
        u32 color = i == v->at ? wb_skin.current : wb_skin.text;
        char number[3] = {(char)('1' + i), '.', 0};
        if (i == v->at) rectangle(at.x + 14, y, at.w - 28, 44, wb_skin.selected);
        draw_text_limited(at.x + 30, y + 12, number, 3, color, 2);
        draw_text_limited(at.x + 84, y + 12, v->label[i], 3, color, 14);
        if (i == v->light) {
            int width = (int)string_length(v->value) * 18, end = at.x + at.w - 52;
            draw_text_limited(end - width, y + 12, v->value, 3, color, 6);
            /* the menu's own letters have no "<": both chevrons by hand */
            for (int k = 0; k < 7; k++) {
                int out = k < 3 ? 3 - k : k - 3;
                rectangle(end - width - 24 + out * 3, y + 12 + k * 3, 3, 3, color);
                rectangle(end + 17 - out * 3, y + 12 + k * 3, 3, 3, color);
            }
        }
    }
    draw_text_limited(at.x + 28, at.y + at.h - 36, "A", 2, wb_skin.current, 1);
    draw_text_limited(at.x + 50, at.y + at.h - 36, v->open, 2, wb_skin.text, 10);
    draw_text_limited(at.x + 190, at.y + at.h - 36, "B", 2, wb_skin.current, 1);
    draw_text_limited(at.x + 212, at.y + at.h - 36, v->back, 2, wb_skin.text, 10);
    if (v->battery[0])
        draw_text_limited(at.x + at.w - 28 - (int)string_length(v->battery) * 12, at.y + at.h - 36,
                          v->battery, 2, wb_skin.text, 6);
    return (struct quick_rect){at.x, at.y, at.x + at.w, at.y + at.h};
}
