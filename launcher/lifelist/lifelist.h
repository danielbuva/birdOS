/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lifelist: the menu as a bird book (apps/lifelist/README.md). Each root is a
 * plate with its bird on the left page and its contents on the right; Left and
 * Right turn the page. In a list, a game is a species to be sighted: a tick
 * once it has been played, and on the left its record.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what left,
 * right and B mean (launcher/bird-look.h). Every frame is composed out of sight
 * and copied. At rest nothing wakes up. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h"
#include "../bird-date.h"

#define LW 720
#define LH 480
#define LL_ROWS 9U              /* the launcher's own page: L1 and R1 agree */
#define LL_ROW_Y 108
#define LL_ROW_STEP 36
#ifndef LL_TURN_MS
#define LL_TURN_MS 200U         /* 0: pages change at once */
#endif
#define LL_FRAME_MS 16U
#define LL_FBIO_WAIT_VSYNC 0x40044620UL
#define LL_APPS_MARKER "/run/bird/application-contract-ready"

#define LL_PAPER 0xf0e8d6U
#define LL_INK 0x2e261eU
#define LL_FADED 0x7a6a56U
#define LL_RUST 0x93401eU
#define LL_LEAF 0x55662fU

static u32 ll_back[LW * LH] __attribute__((aligned(4096)));
static u32 ll_old[LW * LH] __attribute__((aligned(4096)));  /* the page turning away */
static u64 ll_turn_started, ll_next_ms;
static int ll_turning, ll_turn_back, ll_shown;
static u32 ll_shown_root = ITEM_NONE;
static u16 ll_memory[MENU_NODES_ALL];  /* the row last lit under a plate */

/* Further down in the launcher. */
static void move_selection(int direction, u32 steps);
static __attribute__((noinline, minsize)) u32 letter_on_row(u32 row);
static __attribute__((noinline, minsize)) u32 letter_steps(int direction);

/* ---- pixels ---- */

static inline u32 ll_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void ll_fill(int x, int y, int w, int h, u32 tone, u32 share) {
    for (int row = y < 0 ? 0 : y; row < y + h && row < LH; row++)
        for (int column = x < 0 ? 0 : x; column < x + w && column < LW; column++)
            ll_back[row * LW + column] = ll_mix(ll_back[row * LW + column], tone, share);
}

/* A thin line, drawn dot by dot: a caption's pointer. */
static void ll_line(int x0, int y0, int x1, int y1, u32 tone) {
    int dx = x1 - x0, dy = y1 - y0;
    int steps = (dx < 0 ? -dx : dx) > (dy < 0 ? -dy : dy) ? (dx < 0 ? -dx : dx) : (dy < 0 ? -dy : dy);
    for (int i = 0; i <= steps; i++) {
        int x = x0 + (steps ? dx * i / steps : 0), y = y0 + (steps ? dy * i / steps : 0);
        ll_fill(x, y, 1, 1, tone, 210U);
        ll_fill(x + 1, y, 1, 1, LL_PAPER, 110U);
    }
    ll_fill(x1 - 2, y1 - 2, 5, 5, LL_PAPER, 200U);
    ll_fill(x1 - 1, y1 - 1, 3, 3, tone, 256U);
}

/* The open book: two pages, the shadow of the gutter and of the outer edges. */
static void ll_paper(void) {
    u32 line[LW];
    for (int x = 0; x < LW; x++) {
        int gutter = x < 360 ? 359 - x : x - 360;
        u32 shade = gutter < 28 ? (u32)(28 - gutter) * (u32)(28 - gutter) / 12U : 0U;
        int edge = x < 360 ? x : LW - 1 - x;
        if (edge < 8) shade += (u32)(8 - edge) * 5U;
        line[x] = ll_mix(LL_PAPER, 0x5a4a32U, shade > 120U ? 120U : shade);
    }
    for (int y = 0; y < LH; y++)
        for (int x = 0; x < LW; x++) ll_back[y * LW + x] = line[x];
}

/* A plate with its centre at cx and its top at y. div 2: half size. */
static void ll_plate(u32 which, int cx, int y, u32 div) {
    const struct ll_plate *p = &ll_plates[which];
    int w = (int)(p->width / div), h = (int)(p->height / div);
    int left = cx - w / 2;
    for (int row = 0; row < h; row++) {
        const char *from = p->pixels + (u32)row * div * p->width;
        u32 *to;
        if (y + row < 0 || y + row >= LH) continue;
        to = ll_back + (u32)(y + row) * LW;
        for (int column = 0; column < w; column++) {
            u32 tone;
            if (left + column < 0 || left + column >= LW) continue;
            if (div == 1U) {
                tone = p->colours[LL_PIXEL(from[column])];
            } else {
                const char *at = from + (u32)column * 2U;
                u32 a = p->colours[LL_PIXEL(at[0])], b = p->colours[LL_PIXEL(at[1])];
                u32 c = p->colours[LL_PIXEL(at[p->width])], d = p->colours[LL_PIXEL(at[p->width + 1U])];
                tone = ll_mix(ll_mix(a, b, 128U), ll_mix(c, d, 128U), 128U);
            }
            /* The paper of the plate is the page itself, gutter shadow and all. */
            if (tone != LL_PAPER) to[left + column] = tone;
        }
    }
}

/* ---- letters ---- */

struct ll_font {
    const struct ll_glyph *glyphs;
    const u8 *bits;
    int middle, old_scale;
};

static const struct ll_font ll_head = {ll_head_glyphs, ll_head_bits, 13, 3};
static const struct ll_font ll_title = {ll_title_glyphs, ll_title_bits, 8, 2};
static const struct ll_font ll_body = {ll_body_glyphs, ll_body_bits, 7, 2};
static const struct ll_font ll_note = {ll_note_glyphs, ll_note_bits, 6, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int ll_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static u32 ll_utf8(const char **text) {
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

static const struct ll_glyph *ll_next(const struct ll_font *font, const char **text) {
    u32 code = ll_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int ll_width(const struct ll_font *font, const char *text) {
    int width = 0;
    if (ll_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += ll_next(font, &text)->advance;
    return width;
}

/* Ink from x, the middle of the small letters at y. Cuts with three dots what
 * would pass limit. Returns where it ended. */
static int ll_text(const struct ll_font *font, int x, int y, const char *text,
                   u32 tone, int limit) {
    int base = y + font->middle - 1, pen = x, end = x + limit, cut;
    if (ll_coded(text)) {
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale, tone,
                          (u32)(limit / (6 * font->old_scale)));
        return x + ll_width(font, text);
    }
    text = look_said(text);
    cut = ll_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct ll_glyph *g = ll_next(font, &text);
        const u8 *bits = font->bits + g->at;
        if (pen + g->advance > end) break;
        int left = pen + g->left, top = base + g->top;
        int from = left < 0 ? -left : 0;
        int to = left + g->width > LW ? LW - left : g->width;
        int first = top < 0 ? -top : 0;
        int last = top + g->height > LH ? LH - top : g->height;
        for (int row = first; row < last; row++) {
            u32 *out = ll_back + (top + row) * LW;
            const u8 *in = bits + row * g->width;
            for (int column = from; column < to; column++) {
                u32 a = in[column];
                if (a) out[left + column] = ll_mix(out[left + column], tone, a + (a >> 7));
            }
        }
        pen += g->advance;
    }
    if (cut) pen = ll_text(font, pen, y, "...", tone, end + 40 - pen);
    return pen;
}

static void ll_centre(const struct ll_font *font, int cx, int y, const char *text,
                      u32 tone, int limit) {
    int width = ll_width(font, text);
    if (width > limit) width = limit;
    (void)ll_text(font, cx - width / 2, y, text, tone, limit);
}

/* The menu's words are capitals; a book writes them as titles or sentences. */
static const char *ll_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (ll_coded(label)) return label;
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

/* The selected note has room for 18 cells. Keep the final three for
 * dots, and never cut between the two bytes of an encoded wide letter.
 * Wide-language help starts higher than Latin help: leave one more glyph
 * and a cell of space clear of that help, without moving fitting notes. */
static __attribute__((noinline)) const char *ll_note_case(const char *under, char *note, u32 size) {
    enum { CELLS = 220 / (6 * 2) };
    const char *text = ll_case(under, note, size, 1);
    if (text == under && string_length(text) > CELLS) {
        u32 count = CELLS - 3U - (menu_wide_glyphs ? 3U : 0U);
        u8 last = (u8)text[count - 1U];
        if (last > menu_glyphs[0] && last < 0x20U) count--;
        for (u32 i = 0U; i < count; i++) note[i] = text[i];
        note[count++] = '.';
        note[count++] = '.';
        note[count++] = '.';
        note[count] = 0;
        return note;
    }
    return text;
}

/* Game and song names are kept in capitals. */
static const char *ll_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (ll_coded(name)) return name;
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

static const char *ll_system(const char *name, char *out, u32 size) {
    return look_system_name(name, out, size);
}

static const char *ll_item_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return ll_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return ll_system(name, out, size);
    return ll_name(name, out, size);
}

/* ---- dates ---- */

struct ll_date { u32 year, month, day; };

static char ll_zone[64];

static struct ll_date ll_date_of(long seconds) {
    long days = seconds / 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct ll_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    return date;
}

static long ll_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

static long ll_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = ll_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? ll_days((long)year + 1, 1, 1) : ll_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

/* The Clock app's time zone, as xmbird reads it. */
static long ll_local(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    int summer;
    for (const char *at = ll_zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return utc;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return utc + rule->std * 60L;
    year = ll_date_of(utc + rule->std * 60L).year;
    start = ll_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = ll_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return utc + (summer ? rule->dst : rule->std) * 60L;
}

static long ll_now(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return ll_local((long)now.sec);
}

static const struct bird_date_locale *ll_date_text(long local, char *out, int with_year) {
    static const char months[12][4] = {"Jan", "Feb", "Mar", "Apr", "May", "Jun",
                                       "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
    struct ll_date date = ll_date_of(local);
    const struct bird_date_locale *locale = bird_date_selected();
    u32 n = 0U;
    if (locale && bird_date_local(locale, out, date.year, date.month, date.day, 0U,
                                  with_year ? BIRD_DATE_YEAR : 0U)) {
        /* The date above the index has only 90 pixels. Keep the whole day
         * and month, using the locale's numeric form when words won't fit. */
        if (!locale->glyphs && ll_width(with_year ? &ll_body : &ll_note, out) >
                               (with_year ? 196 : 90))
            (void)bird_date_local(locale, out, date.year, date.month, date.day, 0U,
                                  BIRD_DATE_NUMERIC | (with_year ? BIRD_DATE_YEAR : 0U));
        return locale;
    }
    for (const char *m = months[(date.month - 1U) % 12U]; *m;) out[n++] = *m++;
    out[n++] = ' ';
    n = append_number(out, n, date.day);
    if (with_year) {
        out[n++] = ',';
        out[n++] = ' ';
        n = append_number(out, n, date.year);
    }
    out[n] = 0;
    return 0;
}

/* A date has its own glyph context, never the surrounding field's. Its
 * full value must fit; wide letters use the existing compact menu scale. */
static __attribute__((noinline)) void ll_date_draw(const struct bird_date_locale *locale,
    const struct ll_font *font, int x, int y, const char *text, u32 tone, int limit, int right) {
    struct bird_date_glyph_context saved = bird_date_enter(locale);
    if (locale->glyphs) {
        u32 cells = (u32)string_length(text);
        int scale = !locale->wide && cells * 12U <= (u32)limit ? 2 : 1;
        int width = (int)(cells * 6U) * scale;
        draw_text(right ? x - width : x, y - 7 * scale / 2, text, scale, tone);
    } else {
        (void)ll_text(font, right ? x - ll_width(font, text) : x, y, text, tone, limit);
    }
    bird_date_leave(saved);
}

/* ---- sightings ---- */

/* From the Playtime app's totals and journal (docs/PLAYTIME.md), read once,
 * after applications are ready. Without the app there are no dates, and only
 * the recent list says what has been seen. */
#define LL_SEEN 4096U
static struct ll_seen { u32 name, first, last, visits, seconds; } ll_seen[LL_SEEN];
static u32 ll_seen_count;
static char ll_folded[64][8];  /* boots the totals hold already */
static u32 ll_folded_count;
static int ll_loaded;
static u32 ll_count_system = ITEM_NONE, ll_count_seen;

static u32 ll_hash(const char *text, u32 length) {
    u32 hash = 2166136261U;
    for (u32 i = 0U; i < length; i++) hash = (hash ^ (u8)text[i]) * 16777619U;
    return hash ? hash : 1U;
}

static struct ll_seen *ll_find(u32 name, int add) {
    for (u32 i = name % LL_SEEN, n = 0U; n < LL_SEEN; n++, i = (i + 1U) % LL_SEEN) {
        if (ll_seen[i].name == name) return &ll_seen[i];
        if (!ll_seen[i].name) {
            if (!add || ll_seen_count >= LL_SEEN * 3U / 4U) return 0;
            ll_seen[i].name = name;
            ll_seen_count++;
            return &ll_seen[i];
        }
    }
    return 0;
}

static u64 ll_number(const char **at) {
    u64 value = 0U;
    while (**at == ' ') (*at)++;
    while (**at >= '0' && **at <= '9') value = value * 10U + (u64)(*(*at)++ - '0');
    while (**at == ' ') (*at)++;
    return value;
}

static void ll_total_line(const char *line, u32 length) {
    const char *at = line + 2;
    struct ll_seen *seen;
    if (length > 10U && line[0] == 'b' && line[1] == ' ') {
        if (ll_folded_count < 64U) {
            for (u32 i = 0U; i < 8U; i++) ll_folded[ll_folded_count][i] = line[2 + i];
            ll_folded_count++;
        }
    } else if (length > 4U && line[0] == 't' && line[1] == ' ') {
        u64 seconds = ll_number(&at), visits = ll_number(&at), last = ll_number(&at);
        u32 rest = length - (u32)(at - line);
        if (rest && (seen = ll_find(ll_hash(at, rest), 1))) {
            seen->seconds = (u32)seconds, seen->visits = (u32)visits, seen->last = (u32)last;
        }
    } else if (length > 4U && line[0] == 'f' && line[1] == ' ') {
        u64 first = ll_number(&at);
        u32 rest = length - (u32)(at - line);
        if (rest && (seen = ll_find(ll_hash(at, rest), 1))) seen->first = (u32)first;
    }
}

/* "g BOOT UPTIME CLOCK PATH": a start the totals don't hold yet. */
static void ll_log_line(const char *line, u32 length) {
    const char *at = line + 11;
    struct ll_seen *seen;
    u64 clock;
    u32 rest;
    if (length < 16U || line[0] != 'g' || line[1] != ' ') return;
    for (u32 i = 0U; i < ll_folded_count; i++) {
        u32 n = 0U;
        while (n < 8U && line[2 + n] == ll_folded[i][n]) n++;
        if (n == 8U) return;
    }
    (void)ll_number(&at);
    clock = ll_number(&at);
    rest = length - (u32)(at - line);
    if (!rest || *at != '/' || !(seen = ll_find(ll_hash(at, rest), 1))) return;
    seen->visits++;
    if (clock > 1600000000U) {
        if (!seen->first || clock < seen->first) seen->first = (u32)clock;
        if (clock > seen->last) seen->last = (u32)clock;
    }
}

/* At most 4 MB, ten times what five years of play make: a damaged length would
 * hold the menu up. A pipe in the file's place is not waited for. */
static void ll_read_lines(const char *path, void (*each)(const char *, u32)) {
    static char buffer[8192];
    u32 have = 0U, passing = 0U; /* passing: over the rest of a line too long */
    long fd = fixed_open(path, O_RDONLY | O_NONBLOCK), got;
    if (fd < 0) return;
    for (u32 reads = 0U; reads < 512U && (got = sys_read((int)fd, buffer + have, sizeof(buffer) - 1U - have)) > 0; reads++) {
        u32 start = 0U;
        have += (u32)got;
        for (u32 i = 0U; i < have; i++) {
            if (buffer[i] != '\n') continue;
            buffer[i] = 0;
            if (i > start && !passing) each(buffer + start, i - start);
            passing = 0U;
            start = i + 1U;
        }
        if (!start && have >= sizeof(buffer) - 1U) start = have, passing = 1U; /* a line too long */
        for (u32 i = start; i < have; i++) buffer[i - start] = buffer[i];
        have -= start;
    }
    sys_close((int)fd);
}

static int ll_apps_ready(void) {
    long fd;
    if (!storage_ready) return 0;
    fd = fixed_open(LL_APPS_MARKER, O_RDONLY);
    if (fd >= 0) sys_close((int)fd);
    return fd >= 0;
}

static void ll_load(void) {
    char text[1024];
    long count;
    ll_loaded = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(ll_zone) && line[5 + n] > ' ') ll_zone[n] = line[5 + n], n++;
            ll_zone[n] = 0;
        }
        while (at < count && text[at] != '\n') at++;
        at++;
    }
    ll_read_lines(LIVE_STORAGE_ROOT "/.config/bird-apps/playtime/playtime-totals", ll_total_line);
    ll_read_lines(LIVE_STORAGE_ROOT "/bird-data/Bird/state/play-log", ll_log_line);
    ll_count_system = ITEM_NONE;
}

static const struct ll_seen *ll_sighting(u32 item) {
    const char *path;
    if (item >= ITEM_MEDIA || item >= catalog.entry_count) return 0;
    path = catalog_entry_path(item);
    return ll_find(ll_hash(path, (u32)string_length(path)), 0);
}

static int ll_is_seen(u32 item) {
    if (item >= ITEM_MEDIA) return 0;
    if (ll_sighting(item)) return 1;
    for (u32 i = 0U; i < recent_count; i++)
        if (recent_items[i] == item) return 1;
    return 0;
}

/* ---- the plates: which bird stands for which root ---- */

struct ll_label { const char *text; short x, y, to_x, to_y; };
struct ll_bird {
    const char *key, *number, *common, *latin, *note;
    u8 plate;
    struct ll_label label[2];
};

/* Labels are placed on the left page; to_x and to_y are on the plate itself. */
static const struct ll_bird ll_birds[] = {
    {"menu-play", "I", "European Goldfinch", "Carduelis carduelis", "A flock of them is called a charm.", 0,
     {{"gold wing bar", 244, 66, 152, 95}, {"red face", 16, 190, 79, 189}}},
    {"menu-listen", "II", "Common Nightingale", "Luscinia megarhynchos", "Sings through the night.", 1,
     {{"rufous tail", 14, 118, 52, 154}, {"nest in the leaves", 210, 52, 160, 134}}},
    {"menu-read", "III", "Barn Owl", "Tyto alba", "Finds its food by ear.", 2,
     {{"facial disc", 14, 52, 118, 47}, {"owlets", 14, 140, 66, 210}}},
    {"menu-watch", "IV", "Common Kingfisher", "Alcedo atthis", "Waits, watches, then dives.", 3,
     {{"dagger bill", 14, 62, 118, 63}, {"copper breast", 214, 300, 100, 205}}},
    {"menu-create", "V", "Long-tailed Tit", "Aegithalos caudatus", "Weaves a domed nest of moss.", 4,
     {{"long tail", 14, 56, 28, 98}, {"domed nest", 232, 296, 190, 230}}},
    {"menu-tools", "VI", "Great Spotted Woodpecker", "Dendrocopos major", "Wedges cones to open them.", 5,
     {{"chisel bill", 224, 84, 156, 140}, {"stiff tail", 14, 290, 82, 262}}},
    {"menu-recent", "VII", "Barn Swallow", "Hirundo rustica", "Comes back to the same nest.", 6,
     {{"tail streamers", 236, 316, 232, 204}, {"red throat", 14, 70, 108, 108}}},
    {"menu-manage", "VIII", "Eurasian Jay", "Garrulus glandarius", "Stores acorns and finds them again.", 7,
     {{"streaked crown", 14, 44, 82, 58}, {"blue wing patch", 14, 292, 80, 170}}},
    {"menu-quit", "IX", "European Nightjar", "Caprimulgus europaeus", "Sleeps by day without a stir.", 8,
     {{"mottled like bark", 24, 112, 82, 116}, {"chicks", 262, 330, 232, 122}}},
    {"menu-favorites", "X", "Atlantic Puffin", "Fratercula arctica", "Usually keeps the same partner.", 9,
     {{"a billful of fish", 24, 84, 108, 74}, {"orange feet", 236, 350, 192, 184}}},
    {"", "XI", "Mute Swan", "Cygnus olor", "Carries its young on its back.", 10,
     {{"black knob", 24, 96, 138, 58}, {"cygnets", 24, 340, 90, 104}}},
};

static const struct ll_bird *ll_bird_of(u32 node) {
    const char *key = node < MENU_NODE_COUNT ? menu_node[node].key : 0;
    u32 i = 0U;
    for (; i + 1U < sizeof(ll_birds) / sizeof(ll_birds[0]); i++)
        if (key && string_starts_with(key, ll_birds[i].key)) break;
    return &ll_birds[i];
}

/* ---- where the book is open ---- */

/* The plate (a root), and how many folders down. */
static void ll_where(u32 *root, u32 *level) {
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

static __attribute__((noinline, minsize)) void open_place(u32 item);

/* A plate lies open: Home only stands for a root that has nothing to list. */
static void ll_settle(void) {
    u32 root;
    const struct menu_node *node;
    if (view != VIEW_MENU || menu_page || selection >= menu_row_count ||
        (menu_row_muted >> selection & 1U))
        return;
    root = menu_row[selection];
    node = &menu_node[root];
    if (node->kind == MENU_KIND_PAGE) {
        if (menu_node_leads_somewhere(root)) (void)go_to_menu_page(root, 0U);
    } else if (node->kind == MENU_KIND_LIST &&
               (!list_known(node->target) || list_count(node->target))) {
        open_place(ITEM_NODE | root);
    }
    if (view != VIEW_MENU || menu_page)
        selection = ll_memory[root] < current_count() ? ll_memory[root] : 0U;
}

static void ll_turn_to(int direction) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, root, level, at = 0U;
    ll_where(&root, &level);
    count = menu_page_rows(MENU_NODE_HOME, row, &muted);
    while (at < count && row[at] != root) at++;
    if (direction < 0 ? !at : at + 1U >= count) return;
    at += (u32)direction;
    ll_memory[root] = (u16)(view == VIEW_MENU && !menu_page ? 0U : selection);
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, row[at]);
    chime('1'); /* the look's sideways sound */
}

/* A list by name, where Left and Right go from letter to letter. */
static int ll_lettered(void) {
    return view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES;
}

/* ---- the buttons ---- */

static int look_press(u32 code, int *redraw) {
    u32 root, level;
    *redraw = 0;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD || code_state) return 0;
    ll_where(&root, &level);
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        int direction = code == BTN_DPAD_LEFT ? -1 : 1;
        if (view == VIEW_MENU && menu_page && selected_kind() == MENU_KIND_SETTING) return 0;
        if (!level) {
            ll_turn_to(direction);
            *redraw = 1;
        } else if (ll_lettered()) {
            u32 steps = letter_steps(direction);
            if (steps) move_selection(direction, steps);
        } else if (direction < 0) {
            return 2;
        }
        return 1;
    }
    if (code == BTN_SOUTH && !level && pending_replacement != PENDING_REPLACEMENT_CONFIRM &&
        !(view == VIEW_RECENT && (recent_origin.view != VIEW_MENU || recent_origin.page)))
        return 1;
    return 0;
}

/* ---- the left page ---- */

static void ll_plate_page(const struct ll_bird *bird) {
    const struct ll_plate *p = &ll_plates[bird->plate];
    char head[16] = "Plate ";
    u32 n = 6U;
    int top = 36 + (370 - (int)p->height) / 2;
    int left = 180 - (int)p->width / 2;
    for (const char *at = bird->number; *at;) head[n++] = *at++;
    head[n] = 0;
    ll_centre(&ll_note, 180, 20, head, LL_FADED, 320);
    ll_plate(bird->plate, 180, top, 1U);
    for (u32 i = 0U; i < 2U; i++) {
        const struct ll_label *label = &bird->label[i];
        int width = ll_width(&ll_note, label->text);
        int x = label->x, y = label->y;
        int tx = left + label->to_x, ty = top + label->to_y;
        int from_x = tx < x ? x - 3 : tx > x + width ? x + width + 3 : x + width / 2;
        int from_y = tx < x || tx > x + width ? y : ty < y ? y - 11 : y + 11;
        ll_line(from_x, from_y, tx, ty, LL_INK);
        ll_fill(x - 3, y - 11, width + 6, 22, LL_PAPER, 190U);
        (void)ll_text(&ll_note, x, y, label->text, LL_INK, width + 4);
    }
    ll_centre(&ll_title, 180, 422, bird->common, LL_INK, 330);
    ll_centre(&ll_note, 180, 444, bird->latin, LL_FADED, 330);
    ll_centre(&ll_note, 180, 465, bird->note, LL_LEAF, 340);
}

/* A name over at most two lines, centred. Returns the next line's place. */
static int ll_two_lines(int cx, int y, const char *name, int limit) {
    char first[96];
    u32 length = 0U, split = 0U;
    if (ll_width(&ll_title, name) <= limit) {
        ll_centre(&ll_title, cx, y, name, LL_INK, limit);
        return y + 30;
    }
    for (; name[length] && length + 1U < sizeof(first); length++) {
        first[length] = name[length];
        first[length + 1U] = 0;
        if (name[length] == ' ' && ll_width(&ll_title, first) <= limit) split = length;
    }
    if (!split) {
        ll_centre(&ll_title, cx, y, name, LL_INK, limit);
        return y + 30;
    }
    first[split] = 0;
    ll_centre(&ll_title, cx, y, first, LL_INK, limit);
    ll_centre(&ll_title, cx, y + 26, name + split + 1, LL_INK, limit);
    return y + 56;
}

static int ll_field(int y, const char *what, const char *value, const struct bird_date_locale *date) {
    (void)ll_text(&ll_note, 44, y, what, LL_FADED, 100);
    if (date) ll_date_draw(date, &ll_body, 148, y, value, LL_INK, 196, 0);
    else (void)ll_text(&ll_body, 148, y, value, LL_INK, 196);
    for (int x = 44; x < 318; x += 4) ll_fill(x, y + 13, 2, 1, LL_FADED, 120U);
    return y + 30;
}

static const struct bird_date_locale *ll_when(long clock, char *out) {
    long local = ll_local(clock), today = ll_now() / 86400, day = local / 86400;
    const char *word = day == today ? "today" : day == today - 1 ? "yesterday" : 0;
    if (word) {
        u32 n = 0U;
        while (word[n]) out[n] = word[n], n++;
        out[n] = 0;
        return 0;
    }
    return ll_date_text(local, out, 1);
}

/* The life list of one system: how many of its games have been played.
 * Counted when the system changes, not on every row. */
static u32 ll_habitat_seen(u32 system) {
    if (system != ll_count_system) {
        ll_count_system = system;
        ll_count_seen = 0U;
        for (u32 i = 0U; i < catalog.entry_count; i++)
            if (catalog_entry_system(i) == system) ll_count_seen += (u32)ll_is_seen(i);
    }
    return ll_count_seen;
}

/* A game's page in the notebook: its picture, habitat and sightings. */
static void ll_record(const struct ll_bird *bird, u32 item) {
    char title[96], text[64], habitat[48];
    const struct ll_seen *seen = ll_sighting(item);
    int y, picture = picture_width && picture_item == item && view_takes_pictures() &&
                     item < ITEM_MEDIA;
    ll_centre(&ll_note, 180, 20, "Field record", LL_FADED, 320);
    if (picture) {
        int w = (int)picture_width, h = (int)picture_height;
        int x = 180 - w / 2, top = h < 210 ? 42 + (210 - h) / 2 : 36;
        if (h > 250) h = 250;
        ll_fill(x - 4, top - 2, w + 14, h + 14, 0x5a4a32U, 60U);
        ll_fill(x - 8, top - 8, w + 16, h + 16, 0xfaf6eaU, 256U);
        art_draw(ll_back + (u32)top * LW + (u32)x, LW, picture_blocks, picture_width, (u32)h);
        y = top + h + 30;
    } else {
        ll_plate(bird->plate, 180, 44, 2U);
        y = 44 + (int)ll_plates[bird->plate].height / 2 + 28;
    }
    if (y < 262) y = 262;
    if (y > 298) y = 298;
    y = ll_two_lines(180, y, ll_item_title(item, title, sizeof(title)), 320);
    if (item >= ITEM_MEDIA) return;
    if (view == VIEW_GAMES) {
        u32 n = append_number(text, 0U, ll_habitat_seen(active_system));
        for (const char *at = " of "; *at;) text[n++] = *at++;
        n = append_number(text, n, catalog_system_entry_count(active_system));
        for (const char *at = " species sighted here"; *at;) text[n++] = *at++;
        text[n] = 0;
        ll_centre(&ll_note, 180, 462, text, LL_LEAF, 320);
    }
    struct look_lines told;
    int known = look_lines(&told, in_small);
    y += 4;
    if (known) {
        ll_centre(&ll_note, 180, y + 2, told.who, LL_INK, 300);
        ll_centre(&ll_note, 180, y + 24, told.what, LL_FADED, 300);
        y += told.what[0] ? 52 : 30;
    }
    /* In one system's list the page's head already says which. */
    if (!known || view != VIEW_GAMES)
        y = ll_field(y, "Habitat",
                     ll_system(catalog_system_name(catalog_entry_system(item)), habitat,
                               sizeof(habitat)), 0);
    if (seen && seen->first) {
        const struct bird_date_locale *date = ll_when((long)seen->first, text);
        y = ll_field(y, "First seen", text, date);
    }
    if (seen && seen->last) {
        const struct bird_date_locale *date = ll_when((long)seen->last, text);
        y = ll_field(y, "Last seen", text, date);
    }
    if (seen && seen->visits) {
        u32 n = append_number(text, 0U, seen->visits);
        u32 minutes = seen->seconds / 60U;
        const char *word = seen->visits == 1U ? " time" : " times";
        while (*word) text[n++] = *word++;
        if (minutes) {
            text[n++] = ',', text[n++] = ' ';
            if (minutes >= 60U) {
                n = append_number(text, n, minutes / 60U);
                text[n++] = ' ', text[n++] = 'h', text[n++] = ' ';
            }
            n = append_number(text, n, minutes % 60U);
            for (word = " min"; *word;) text[n++] = *word++;
        }
        text[n] = 0;
        (void)ll_field(y, "Seen", text, 0);
    } else if (ll_is_seen(item)) {
        (void)ll_field(y, "Seen", "lately", 0);
    } else {
        ll_centre(&ll_title, 180, y + 8, "Not yet sighted", LL_RUST, 300);
    }
}

/* ---- the right page ---- */

static const char *ll_value(u32 item, const char **name) {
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

static const char *ll_heading(u32 root, u32 level, char *out, u32 size) {
    if (!level) return ll_case(menu_node[root].label, out, size, 0);
    if (view == VIEW_MENU) return ll_case(menu_node_label(menu_page), out, size, 0);
    if (view == VIEW_GAMES) return ll_system(catalog_system_name(active_system), out, size);
    if (view == VIEW_MEDIA_ENTRIES)
        return ll_name(catalog_media_category_name(active_media_category), out, size);
    if (view == VIEW_COLLECTION) return ll_name(open_name, out, size);
    return ll_case(menu_node_label(view_node()), out, size, 0);
}

BAR_PUT(lifelist_mark_put, ll_fill(x, y, 1, 1, colour, share))

static void ll_status(void) {
    char text[64];
    u32 n = 0U;
    int x = 692;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        u32 tone = charging_state == 1 ? LL_LEAF : LL_FADED;
        n = append_number(text, 0U, (u32)battery_percent);
        text[n++] = '%';
        text[n] = 0;
        x -= ll_width(&ll_note, text);
        (void)ll_text(&ll_note, x, 20, text, tone, 60);
        x -= 14;
    }
    x = draw_bar_smooth(lifelist_mark_put, x + 6, 11, LL_FADED, BAR_REGULAR) - 14;
    if (ll_loaded) {
        const struct bird_date_locale *date = ll_date_text(ll_now(), text, 0);
        if (date) ll_date_draw(date, &ll_note, x, 20, text, LL_FADED, 90, 1);
        else {
            x -= ll_width(&ll_note, text);
            (void)ll_text(&ll_note, x, 20, text, LL_FADED, 90);
        }
    }
}

/* A dictionary's thumb tab: the letter the lit row begins with. */
static void ll_tab(void) {
    u32 letter = letter_on_row(selection);
    char text[2] = {(char)(letter ? letter - 32U : '#'), 0};
    int y = 96 + (int)(letter ? letter - 'a' + 1U : 0U) * 12;
    ll_fill(692, y - 18, 28, 36, 0x3a2c1eU, 230U);
    ll_centre(&ll_title, 706, y, text, LL_PAPER, 24);
}

static void ll_rows(void) {
    u32 count = current_count();
    u32 first = selection / LL_ROWS * LL_ROWS;
    if (!count) {
        if (view != VIEW_MENU)
            (void)ll_text(&ll_body, 384, LL_ROW_Y, menu_word[WORD_LOADING], LL_FADED, 300);
        return;
    }
    for (u32 i = first; i < count && i < first + LL_ROWS; i++) {
        char title[96], words[64], system[48];
        const char *name, *value, *under = 0;
        u32 item = item_on_row(i), tone = LL_INK;
        int y = LL_ROW_Y + (int)(i - first) * LL_ROW_STEP;
        int x = 388, limit, end, lit = i == selection, is_name = 0;
        name = item_name(item);
        if (!name) continue;
        value = ll_value(item, &name);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ll_case(name, title, sizeof(title), 0);
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ll_name(name, title, sizeof(title));
        else name = ll_system(name, title, sizeof(title));
        if (view == VIEW_MENU && row_is_muted(i)) tone = ll_mix(LL_PAPER, LL_INK, 90U);
        if (lit) {
            /* The lit row: a wash of ochre and a rust mark in the margin. */
            ll_fill(376, y - 17, 316, 34, 0xb98a3cU, 70U);
            ll_fill(376, y - 17, 4, 34, LL_RUST, 256U);
        }
        if (item < ITEM_MEDIA) {
            /* The checklist: ticked once the game has been played. */
            int by = y - 7;
            ll_fill(388, by, 13, 1, LL_FADED, 200U), ll_fill(388, by + 12, 13, 1, LL_FADED, 200U);
            ll_fill(388, by, 1, 13, LL_FADED, 200U), ll_fill(400, by, 1, 13, LL_FADED, 200U);
            if (ll_is_seen(item)) {
                for (int s = 0; s < 4; s++) ll_fill(390 + s, y - 2 + s, 3, 2, LL_RUST, 256U);
                for (int s = 0; s < 9; s++) ll_fill(394 + s, y + 1 - s, 3, 2, LL_RUST, 256U);
            }
            x = 412;
        }
        limit = (value ? 560 : 686) - x;
        if (lit) {
            under = selected_note();
            if (!under && item < ITEM_MEDIA && view != VIEW_GAMES) {
                under = ll_system(catalog_system_name(catalog_entry_system(item)), system, sizeof(system));
                is_name = 1;
            }
        }
        end = ll_text(lit ? &ll_title : &ll_body, x, y, name, tone, limit);
        if (under && pending_launch.kind == PENDING_LAUNCH_NONE) {
            /* The lit row's note, at the foot of the list. */
            char note[96];
            (void)ll_text(&ll_note, 384, 428, is_name ? under : ll_note_case(under, note, sizeof(note)),
                          LL_LEAF, 220);
        }
        if (value) {
            const char *shown = ll_case(value, words, sizeof(words), 0);
            int width = ll_width(&ll_body, shown);
            int right = 672;
            if (width > 120) width = 120;
            (void)ll_text(&ll_body, right - width, y, shown, LL_RUST, width + 2);
            if (lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) {
                (void)ll_text(&ll_body, right - width - 16, y, "<", LL_INK, 20);
                (void)ll_text(&ll_body, right + 6, y, ">", LL_INK, 20);
            }
        } else if (view != VIEW_FAVORITES && item < ITEM_NODE && is_item_favorite(item)) {
            int sx = end + 6 < 678 ? end + 6 : 678;
            (void)ll_text(&ll_title, sx, y - 2, "*", LL_RUST, 20);
        }
    }
    if (count > LL_ROWS) {
        char text[32];
        u32 n = append_number(text, 0U, selection + 1U);
        for (const char *of = " of "; *of;) text[n++] = *of++;
        n = append_number(text, n, count);
        text[n] = 0;
        (void)ll_text(&ll_note, 686 - ll_width(&ll_note, text), 428, text, LL_FADED, 140);
    }
}

static void ll_dot(int x, int y, int w, int h, u32 tone) { ll_fill(x, y, w, h, tone, 256U); }
static int ll_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = ll_case(word, title, sizeof(title), 1);
    int width = ll_width(&ll_note, name);
    x -= width;
    (void)ll_text(&ll_note, x, 458, name, LL_FADED, width + 4);
    width = ll_width(&ll_body, button);
    x -= width + 5;
    (void)ll_text(&ll_body, x, 458, bird_key_mark(button), LL_RUST, width + 4);
    bird_key_over(button, x + width / 2, 458, 14, LL_RUST, ll_dot);
    return x - 14;
}

static void ll_footer(u32 level) {
    const char *action = selected_action();
    int x = 696;
    ll_fill(380, 442, 312, 1, LL_FADED, 140U);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = ll_hint(x, "B", menu_word[WORD_KEEP]);
        (void)ll_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (random_scope() != RANDOM_NONE) x = ll_hint(x, "X", menu_word[WORD_RANDOM]);
        if (selected_can_be_favorite())
            x = ll_hint(x, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
        if (action) x = ll_hint(x, "A", action);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || level)
            (void)ll_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                             selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = ll_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                 ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title), 1);
        int end = ll_text(&ll_note, 380, 428, head, LL_RUST, 90);
        (void)ll_text(&ll_note, end + 8, 428, pending_launch_name(&pending_launch), LL_RUST, 200);
    }
}

static void ll_header(const char *heading, const char *above) {
    (void)ll_text(&ll_note, 384, 20, above, LL_FADED, 180);
    (void)ll_text(&ll_head, 384, 56, heading, LL_INK, 300);
    ll_fill(380, 80, 312, 2, LL_INK, 200U);
    ll_fill(380, 84, 312, 1, LL_INK, 120U);
}

/* "Add to" and a game's emulator and power: a slip laid on the right page. */
static void ll_add(void) {
    u32 count = add_rows(), first = selection > 7U ? selection - 7U : 0U;
    ll_header("Add to", "Field notes");
    for (u32 i = first; i < count && i < first + 8U; i++) {
        char label[96];
        int y = LL_ROW_Y + (int)(i - first) * 40;
        if (i == selection) ll_fill(376, y - 18, 316, 36, 0xb98a3cU, 70U);
        (void)ll_text(i == selection ? &ll_title : &ll_body, 392, y,
                      ll_item_title(item_on_row(i), label, sizeof(label)), LL_INK, 266);
        if (add_row_is_member(i)) (void)ll_text(&ll_title, 668, y, "*", LL_RUST, 20);
    }
}

static void ll_choices(void) {
    ll_header("How it lives", "Field notes");
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = ll_case(row ? choices_power_text() : choices_core_text(), words,
                                    sizeof(words), 0);
        int y = 150 + (int)row * 90;
        int fixed = !row && !choices.emulators;
        (void)ll_text(&ll_note, 392, y - 32,
                      ll_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 1),
                      LL_FADED, 260);
        if (row == selection) ll_fill(376, y - 19, 316, 38, 0xb98a3cU, 70U);
        (void)ll_text(&ll_title, 420, y, value, fixed ? LL_FADED : LL_INK, 236);
        if (!fixed) {
            (void)ll_text(&ll_title, 392, y, "<", LL_RUST, 20);
            (void)ll_text(&ll_title, 668, y, ">", LL_RUST, 20);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        (void)ll_text(&ll_note, 384, 330, ll_case(note, words, sizeof(words), 1), LL_LEAF, 308);
    }
}

/* Search spans the spread: the finds on the left, the letters on the right. */
static void ll_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    ll_header("Search", "Index");
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    (void)ll_text(&ll_note, 28, 30, "Species found", LL_FADED, 200);
    ll_fill(24, 80, 312, 2, LL_INK, 200U);
    if (length) {
        int end = ll_text(&ll_head, 28, 56, text, LL_INK, 290);
        ll_fill(end + 3, 42, 2, 28, LL_RUST, 256U);
    }
    if (length && !search_count) {
        char words[48];
        (void)ll_text(&ll_body, 28, LL_ROW_Y, ll_case(menu_word[WORD_NO_MATCH], words, sizeof(words), 1),
                      LL_FADED, 300);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96], habitat[48];
        int y = 112 + (int)i * 62;
        u32 row = first + i, item = item_on_row(row);
        if (row == selection) ll_fill(20, y - 20, 320, 56, 0xb98a3cU, 70U);
        (void)ll_text(&ll_title, 32, y - 4, ll_item_title(item, title, sizeof(title)), LL_INK, 300);
        if (item < ITEM_MEDIA)
            (void)ll_text(&ll_note, 32, y + 19,
                          ll_system(catalog_system_name(catalog_entry_system(item)), habitat,
                                    sizeof(habitat)), LL_FADED, 300);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 376 + (int)search_key_column(key) * 32;
        int y = 128 + (int)search_key_row(key) * 44;
        int width = wide ? 64 : 32;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : ll_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word), 1);
        if (lit) ll_fill(x + 1, y - 19, width - 2, 38, 0xb98a3cU, 120U);
        ll_centre(wide ? &ll_note : &ll_title, x + width / 2, y, label, LL_INK, width);
    }
}

/* ---- the frame ---- */

/* The whole spread, into ll_back. */
static void ll_compose(void) {
    u32 root, level;
    char heading[96], above[64];
    volatile u8 *display = fb;
    ll_where(&root, &level);
    ll_paper();
    fb = (volatile u8 *)ll_back; /* draw_text_limited, for other languages */
    if (view == VIEW_SEARCH) {
        ll_search();
    } else {
        const struct ll_bird *bird = ll_bird_of(root);
        u32 lit = current_count() && (view != VIEW_MENU || menu_page) ? item_on_row(selection) : ITEM_NONE;
        if (view == VIEW_ADD) lit = add_item;
        if (view == VIEW_CHOICES) lit = choices.item;
        if (lit < ITEM_NODE) ll_record(bird, lit);
        else ll_plate_page(bird);
        if (view == VIEW_ADD) {
            ll_add();
        } else if (view == VIEW_CHOICES) {
            ll_choices();
        } else {
            u32 n = 0U;
            const char *from = level ? menu_node[root].label : "PLATE";
            char words[64];
            from = ll_case(from, words, sizeof(words), 0);
            while (*from && n + 8U < sizeof(above)) above[n++] = *from++;
            if (!level) {
                above[n++] = ' ';
                for (const char *at = bird->number; *at;) above[n++] = *at++;
            }
            above[n] = 0;
            ll_header(ll_heading(root, level, heading, sizeof(heading)), above);
            if (view != VIEW_MENU || menu_page) ll_rows();
            else if (selected_action())
                (void)ll_text(&ll_body, 388, LL_ROW_Y, "Press A to open", LL_FADED, 300);
            if (ll_lettered()) ll_tab();
        }
    }
    ll_status();
    ll_footer(level);
    fb = display;
}

/* ll_back to the screen; with a turn, mixed with the page turning away. */
static void ll_show(u32 eased) {
    u32 muted = 0U;
    (void)sys_ioctl(fb_fd, LL_FBIO_WAIT_VSYNC, &muted);
    BIRD_PROFILE_RECTANGLE(0, 0, LW, LH);
    if (eased >= 256U) {
        for (u32 y = 0U; y < LH; y++) {
            const u64 *from = (const u64 *)(ll_back + y * LW);
            volatile u64 *to = (volatile u64 *)(fb + (u64)y * RG34XX_FB_STRIDE);
            for (u32 x = 0U; x < LW / 2U; x++) to[x] = from[x];
        }
    } else {
        /* The leaf's edge sweeps across: the new spread behind it, a curl of
         * paper on it and its shadow ahead of it. */
        int travel = (int)((LW + 72U) * eased / 256U);
        int edge = ll_turn_back ? travel - 72 : LW - travel;
        u32 line[LW];
        for (u32 y = 0U; y < LH; y++) {
            const u32 *a = ll_old + y * LW, *b = ll_back + y * LW;
            volatile u32 *to = (volatile u32 *)(fb + (u64)y * RG34XX_FB_STRIDE);
            for (int x = 0; x < LW; x++) {
                int ahead = ll_turn_back ? x - (edge + 72) : edge - 1 - x;
                int in = ll_turn_back ? x - edge : edge + 71 - x;
                if (ahead >= 0)
                    line[x] = ahead < 32 ? ll_mix(a[x], 0x2a2016U, (u32)(32 - ahead) * 3U) : a[x];
                else if (in >= 0 && in < 72)
                    line[x] = ll_mix(LL_PAPER, 0x8a7656U, (u32)(in < 36 ? 36 - in : in - 36) * 2U);
                else
                    line[x] = b[x];
            }
            for (u32 x = 0U; x < LW; x++) to[x] = line[x];
        }
    }
    framebuffer_barrier();
}

static u32 ll_eased(u64 now) {
    u32 t = (u32)(now - ll_turn_started), left;
    if (!LL_TURN_MS || t >= LL_TURN_MS) return 256U;
    left = 256U - t * 256U / (LL_TURN_MS ? LL_TURN_MS : 1U);
    return 256U - (left * left >> 8);
}

static int look_frame(void) {
    u32 root, level;
    u64 now;
    if (!look_screen()) return 0;
    ll_settle();
    ll_where(&root, &level);
    now = boot_ms();
    ll_turning = 0;
    if (LL_TURN_MS && ll_shown && root != ll_shown_root && view != VIEW_SEARCH && look_may_animate()) {
        u8 row[MENU_ROWS_MAX];
        u32 muted, count = menu_page_rows(MENU_NODE_HOME, row, &muted), from = 0U, to = 0U;
        for (u32 i = 0U; i < count; i++) {
            if (row[i] == ll_shown_root) from = i;
            if (row[i] == root) to = i;
        }
        ll_turn_back = to < from;
        for (u32 i = 0U; i < LW * LH; i++) ll_old[i] = ll_back[i];
        ll_turning = 1;
        /* One frame's worth already, so the first picture answers the press. */
        ll_turn_started = now - LL_FRAME_MS;
    }
    ll_shown_root = root;
    ll_compose();
    ll_show(ll_turning ? ll_eased(now) : 256U);
    ll_shown = 1;
    ll_next_ms = now + LL_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the open book, still blank. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ll_paper();
    ll_show(256U);
    pending_render_invalid = 0U;
    return 1;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    if (ll_turning) {
        wait = ll_next_ms > now ? ll_next_ms - now : 0U;
        return wait < timeout_ms ? wait : timeout_ms;
    }
    return look_hold_timeout(now, timeout_ms);
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now);
    if (ll_turning && now >= ll_next_ms) {
        u32 eased = ll_eased(now);
        if (menu_dim_level || saver) eased = 256U;
        ll_show(eased);
        ll_turning = eased < 256U;
        ll_next_ms = now + LL_FRAME_MS;
    } else if (!ll_turning && ll_shown && !ll_loaded && !saver && ll_apps_ready()) {
        ll_load();
        (void)look_frame();
    }
}

static __attribute__((unused)) void ll_film_cost(int turn) {
    if (turn) ll_show(128U);
    else ll_compose(), ll_show(256U);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void ll_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) ll_back[row * 720 + column] = tone;
}

static void ll_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        ll_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* A page of the bird book: a red margin, ruled lines, the chosen one washed in green. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 8;

    ll_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x6a4a30U);
    ll_slab(x0, top, x1, bottom, r, LL_PAPER);
    ll_qfill(x0 + 30, top + 6, 2, h - 12, 0xc8645aU);
    for (int y = top + 59; y < bottom - 40; y += 46) ll_qfill(x0 + 10, y, x1 - x0 - 20, 1, 0xd3c6a8U);
    (void)ll_text(&ll_title, x0 + 26, top + 30, v->title, LL_INK, 220);
    if (v->battery[0])
        (void)ll_text(&ll_note, x1 - 26 - ll_width(&ll_note, v->battery), top + 30, v->battery, 0x7a6c5aU, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? LL_INK : LL_INK;
        if (lit) ll_slab(x0 + 18, mid - 21, x1 - 18, mid + 21, 6, 0xc9d7a8U);
        if (row == v->light) {
            (void)ll_text(&ll_body, end - 10, mid, ">", tone, 20), end -= 22;
            end -= ll_width(&ll_body, v->value);
            (void)ll_text(&ll_body, end, mid, v->value, tone, 90);
            (void)ll_text(&ll_body, end - 20, mid, "<", tone, 20), end -= 34;
        }
        (void)ll_text(&ll_body, x0 + 44, mid, v->label[row], tone, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = ll_text(&ll_note, x, y, "A ", 0xa8443aU, 40) + 8;
    x = ll_text(&ll_note, x, y, v->open, 0x7a6c5aU, 130) + 24;
    x = ll_text(&ll_note, x, y, "B ", 0xa8443aU, 40) + 8;
    (void)ll_text(&ll_note, x, y, v->back, 0x7a6c5aU, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(ll_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(ll_back);
    ll_centre(&ll_title, 360, 240, goodbye_title(), LL_INK, 600);
    goodbye_give(ll_back);
}
#endif
