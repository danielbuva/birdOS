/* SPDX-License-Identifier: GPL-2.0-or-later
 * Jotter's words, time and moving between roots. Copied from xmbird/xmbird.h,
 * which keeps them to itself for now (docs/FRONTENDS.md, Adding a look). */

#include "../xmbird/zones.generated.h"

static u16 jot_memory[MENU_NODES_ALL]; /* the row last lit under a root */

static struct {
    char zone[64];
    u8 known, twelve;
} jot_clock;

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int jot_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

/* One character of UTF-8, and past it. Broken bytes count one each. */
static u32 jot_utf8(const char **text) {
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

/* The menu's words are capitals; here they are written as a title is, or as a
 * sentence for a note or a hint. */
static const char *jot_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (jot_coded(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        if (marked && look_accented(c, first, out + length)) {
            length += 2U;
            first = 0;
            continue;
        }
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = !sentence && (c == ' ' || c == '&' || c == '/');
        out[length++] = c;
    }
    out[length] = 0;
    for (u32 i = 0U; i < sizeof(kept) / sizeof(kept[0]); i++)
        for (u32 at = 0U; at < length; at++) {
            u32 n = 0U;
            while (kept[i][0][n] && out[at + n] == kept[i][0][n]) n++;
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') ||
                (out[at + n] && out[at + n] != ' '))
                continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

static const char *jot_title(const char *label, char *out, u32 size) {
    return jot_case(label, out, size, 0);
}

static const char *jot_note(const char *label, char *out, u32 size) {
    return jot_case(label, out, size, 1);
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *jot_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (jot_coded(name)) return name;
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
        if (!roman)
            for (u32 i = word + 1U; i < end; i++)
                if (out[i] >= 'A' && out[i] <= 'Z' && out[i - 1U] != '-' && out[i - 1U] != '(')
                    out[i] = (char)(out[i] + 32);
        word = end + 1U;
    }
    return out;
}

/* "GAME BOY" is words and "SNES" is not. */
static const char *jot_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') return jot_name(name, out, size);
    return name;
}

struct jot_date { u32 year, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct jot_date jot_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct jot_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long jot_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long jot_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = jot_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? jot_days((long)year + 1, 1, 1) : jot_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long jot_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end, local;
    u32 year;
    for (const char *at = jot_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    local = utc + rule->std * 60L;
    year = jot_date_of(local).year;
    start = jot_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = jot_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void jot_read_clock(void) {
    char text[1024];
    long count;
    if (jot_clock.known || !look_may_animate()) return;
    jot_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(jot_clock.zone) && line[5 + n] > ' ') {
                jot_clock.zone[n] = line[5 + n];
                n++;
            }
            jot_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) jot_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static struct jot_date jot_now(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return jot_date_of((long)now.sec + jot_offset((long)now.sec));
}

/* The categories: Home's rows, in the order the person set. */
static u32 jot_categories(u8 *row, u32 *muted) {
    return menu_page_rows(MENU_NODE_HOME, row, muted);
}

/* Where the screen is: the category, and how many folders down. */
static void jot_where(u32 *root, u32 *level) {
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    u32 depth = 0U, at = node;
    if (view == VIEW_MENU && !menu_page) {
        *root = menu_row_count ? menu_row[selection < menu_row_count ? selection : 0U] : 0U;
        *level = 0U;
        return;
    }
    while (at && menu_parent(at)) at = menu_parent(at), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    *root = at;
    *level = depth;
}

/* A category is always open: Home only stands for one that has nothing. */
static __attribute__((noinline, minsize)) void open_place(u32 item);

static void jot_settle(void) {
    u32 root;
    const struct menu_node *node;
    if (view != VIEW_MENU || menu_page || selection >= menu_row_count ||
        (menu_row_muted >> selection & 1U))
        return;
    root = menu_row[selection];
    node = &menu_node[root];
    if (node->kind == MENU_KIND_PAGE) {
        if (menu_node_leads_somewhere(root))
            (void)go_to_menu_page(root, 0U);
    } else if (node->kind == MENU_KIND_LIST &&
               (!list_known(node->target) || list_count(node->target))) {
        open_place(ITEM_NODE | root);
    }
    if (view != VIEW_MENU || menu_page)
        selection = jot_memory[root] < current_count() ? jot_memory[root] : 0U;
}

/* Left and right at the top: the next category that has something. */
static void jot_category(int direction) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, root, level, at = 0U, keep;
    jot_where(&root, &level);
    count = jot_categories(row, &muted);
    while (at < count && row[at] != root) at++;
    if (direction < 0 ? !at : at + 1U >= count) return;
    at += (u32)direction;
    keep = view == VIEW_MENU && !menu_page ? 0U : selection;
    jot_memory[root] = (u16)keep;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, row[at]);
    chime('1'); /* the look's sideways sound */
}

/* Left, right and B where the launcher's own list would do something else.
 * 1: done here, 2: go back a folder. */
static int look_press(u32 code, int *redraw) {
    u32 root, level;
    int top;
    *redraw = 0;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD || code_state) return 0;
    jot_where(&root, &level);
    top = !level;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        if (view == VIEW_MENU && menu_page && selected_kind() == MENU_KIND_SETTING) return 0;
        if (top) {
            jot_category(code == BTN_DPAD_LEFT ? -1 : 1);
            *redraw = 1;
            return 1;
        }
        return code == BTN_DPAD_LEFT ? 2 : 1;
    }
    /* B at the top has nowhere to go, unless the Menu button brought us. */
    if (code == BTN_SOUTH && top && pending_replacement != PENDING_REPLACEMENT_CONFIRM &&
        !(view == VIEW_RECENT && (recent_origin.view != VIEW_MENU || recent_origin.page)))
        return 1;
    return 0;
}

static const char *jot_row_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *label, *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return 0;
    label = node->label;
    text += string_length(label) < string_length(text) ? string_length(label) : 0U;
    while (*text == ' ') text++;
    *name = label;
    return text;
}
