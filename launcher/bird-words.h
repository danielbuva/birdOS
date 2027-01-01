/* The words of the screens outside the menu, in the person's language
 * (docs/LANGUAGES.md). Code is written in English. A catalogue has one line for
 * a text, the English, a tab, the translation, and a text it does not have stays
 * English. Freestanding C: the caller reads the files. Comes after
 * bird-label.h, whose letters it draws with. */
#ifndef BIRD_WORDS_H
#define BIRD_WORDS_H

static const char *words_text;  /* English, tab, translation, 0, ... */
static const char *words_end;
static const char *words_glyphs; /* glyph rows as in glyphs.txt, 0 ended, or 0 */
static const char *words_glyphs_end; /* its closing 0 */

/* The text rows in a language file are in English byte order. Older
 * files have the same rows in any order. Keep those readable too. */
static int words_sorted;

/* The caller keeps the buffer and allows one extra byte for the last 0. */
static void words_use(char *file, long size) {
    char *out = file, *previous = 0;
    words_sorted = 1;
#ifdef BIRD_WORDS_MEMCHR
    /* Only a damaged catalogue needs a separate check for a zero on each row. */
    int zeros = size > 0 && memchr(file, 0, (size_t)size) != 0;
#endif
    for (char *line = file, *limit = file + size; line < limit;) {
        char *end = line, *tab = 0;
#ifdef BIRD_WORDS_MEMCHR
        end = memchr(line, '\n', (size_t)(limit - line));
        if (!end) end = limit;
        if (!zeros || !memchr(line, 0, (size_t)(end - line)))
            tab = memchr(line, '\t', (size_t)(end - line));
#else
        while (end < limit && *end && *end != '\n') {
            if (*end == '\t' && !tab) tab = end;
            end++;
        }
#endif
        if (!tab || tab == line || tab + 1 == end || *line == '#' ||
            (end < limit && !*end)) {
            while (end < limit && *end != '\n') end++;
        } else {
            if (words_sorted && previous) {
                const char *a = previous, *b = line;
                while (*a != '\t' && *a == *b) a++, b++;
                if ((u8)*a >= (u8)*b) words_sorted = 0;
            }
            previous = out;
            /* The usual file has no comments or broken lines to skip.
             * Leave its rows in place, ending each translation with 0. */
            if (out == line) out = end;
            else while (line < end) *out++ = *line++;
            *out++ = 0;
        }
        if (end == limit) break;
        line = end + 1;
    }
    words_text = file;
    words_end = out;
}

/* The 20-byte header covers the menu, screen text and glyphs. Validate
 * against the whole file before using its lengths as offsets or sizes. */
static inline int words_header(const char *file, long size, u32 part[3]) {
    if (size < 20) return 0;
    for (int i = 0; i < 8; i++)
        if (file[i] != "BIRDLANG"[i]) return 0;
    long rest = size - 20;
    for (int i = 0; i < 3; i++) {
        part[i] = 0;
        for (int b = 3; b >= 0; b--) part[i] = part[i] << 8 | (u8)file[8 + 4 * i + b];
        if (part[i] > (u32)rest) return 0;
        rest -= (long)part[i];
    }
    return part[1] && part[2];
}

/* Keep both sections in their caller's buffer. A damaged file changes nothing. */
static inline int words_sections(char *words, const u32 part[3]) {
    char *rows = words + part[1];
    if (words[part[1] - 1U] || rows[part[2] - 1U]) return 0;
    words_use(words, (long)part[1] - 1);
    words_glyphs = rows;
    words_glyphs_end = rows + part[2] - 1U;
    return 1;
}

static inline int words_file(char *file, long size) {
    u32 part[3];
    return words_header(file, size, part) && words_sections(file + 20 + part[0], part);
}

/* The text in the person's language, or itself. */
static const char *words_of(const char *english) {
    const char *low = words_text, *high = words_end;
    while (low != high) {
        const char *line = low;
        if (words_sorted) {
            line += (high - low) / 2;
            while (line > low && line[-1]) line--;
        }
        const char *a = line, *b = english;
        while (*a != '\t' && *a == *b) a++, b++;
        if (*a == '\t' && !*b) return a + 1;
        if (words_sorted && *a != '\t' && (u8)*a > (u8)*b)
            high = line;
        else {
            while (*a) a++;
            low = a + 1;
        }
    }
    return english;
}

/* One character of UTF-8, and past it. Broken bytes count one each. */
static u32 words_decode(const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 c = more ? (u32)s[0] & (0x3fU >> more) : s[0] < 0x80 ? s[0] : 0xfffdU;
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80) {
            *text += 1;
            return 0xfffdU;
        }
        c = c << 6 | (s[i] & 0x3fU);
    }
    *text += 1 + more;
    return c;
}

/* The rows of a character in glyphs.txt: count of them, 0 when it has none.
 * The lines are in rising order of their codes, so halving finds one: a screen
 * of Chinese looks up every character it draws among a thousand. */
static int words_rows(u32 c, u32 rows[12]) {
    const char *low = words_glyphs, *high = words_glyphs_end;
    if (!low || c > 0xffffU) return 0;
    while (low < high) {
        const char *line = low + (high - low) / 2;
        while (line > low && line[-1] != '\n') line--;
        const char *at = line;
        u32 code = 0U;
        if (high - at < 2 || at[0] != 'U' || at[1] != '+') return 0;
        for (at += 2; *at && *at != ' '; at++)
            code = code * 16U + (u32)(*at <= '9' ? *at - '0' : *at - 'A' + 10);
        if (code == c) {
            int n = 0;
            while (*at == ' ' && n < 12) {
                u32 row = 0U;
                for (at++; *at && *at != ' ' && *at != '\n'; at++)
                    row = row * 16U + (u32)(*at <= '9' ? *at - '0' : *at - 'a' + 10);
                rows[n++] = row;
            }
            return n;
        }
        if (code > c) {
            high = line;
        } else {
            while (*at && *at++ != '\n') {}
            low = at;
        }
    }
    return 0;
}

/* Latin letters with a mark, U+00C0 to U+00FF: the letter, and which mark. */
enum { WORDS_PLAIN, WORDS_GRAVE, WORDS_ACUTE, WORDS_HAT, WORDS_TILDE, WORDS_DOTS, WORDS_RING,
       WORDS_HOOK };
static const char words_base[65] = "AAAAAAACEEEEIIIIDNOOOOOxOUUUUYPsaaaaaaaceeeeiiiidnooooo/ouuuuypy";
static const char words_mark[65] = "1234567712351235042345000123520012345677123512350423450001235205";

/* Letter cells a character takes: a wide one two, a combining accent none. */
static int words_columns(u32 c) {
    if ((c >= 0x300U && c < 0x370U) || c == 0xfe0fU || c == 0x200dU || c == 0xadU) return 0;
    return c >= 0x3000U && c != 0xfffdU && c < 0xfb00U ? 2 : c >= 0xff01U && c <= 0xff5eU ? 2 : 1;
}

/* What the plain font shows for a character it has no glyph for. */
static u8 words_plain(u32 c) {
    if (c >= 0x20U && c < 0x7fU) return (u8)c;
    if (c >= 0x100U && c < 0x180U)
        return (u8)("AaAaAaCcCcCcCcDdDdEeEeEeEeEeGgGgGgGgHhHhIiIiIiIiIiIiJjKkkLlLlLlLlLlNnNnNnnNn"
                    "OoOoOoOoRrRrRrSsSsSsSsTtTtTtUuUuUuUuUuUuWwYyYZzZzZzs")[c - 0x100U];
    switch (c) {
    case 0xa0: case 0x2009: case 0x202f: case '\n': case '\t': return ' ';
    case 0x2010: case 0x2011: case 0x2012: case 0x2013: case 0x2014: case 0x2212: return '-';
    case 0x2018: case 0x2019: case 0x2032: return '\'';
    case 0x201c: case 0x201d: case 0x201e: return '"';
    case 0xab: return '<';
    case 0xbb: return '>';
    case 0xb7: case 0x2022: case 0x2026: return '.';
    }
    return '?';
}

/* Draws one character in the label face. A cell is 6 x 9 dots, two for a wide one. */
static void words_character(int x, int y, u32 c, int scale, u32 color) {
    u32 rows[12];
    int n, wide = words_columns(c) == 2;
    if (c >= 0x20U && c < 0x7fU) {
        if (c != ' ') label_character(x, y, (u8)c, scale, color);
        return;
    }
    if (c >= 0xc0U && c < 0x100U) {
        u8 base = (u8)words_base[c - 0xc0U];
        int mark = words_mark[c - 0xc0U] - '0';
        /* The small i gives up its dot to the mark. */
        int small = base >= 'a' && base <= 'z', bare = base == 'i' && mark;
        static const u8 above[8] = {0, 8, 2, 4, 13, 10, 4, 0};
        if (bare) {
            static const u8 stem[7] = {0, 0, 12, 4, 4, 4, 14};
            for (int row = 2; row < 7; row++)
                for (int column = 0; column < 5; column++)
                    if (stem[row] & (16U >> column))
                        rectangle(x + column * scale, y + row * scale, scale, scale, color);
        } else
            label_character(x, y, base, scale, color);
        int at = mark == WORDS_HOOK ? 7 : small ? 0 : -1;
        u32 bits = mark == WORDS_HOOK ? 4U : above[mark];
        for (int column = 0; column < 5; column++)
            if (bits & (16U >> column))
                rectangle(x + column * scale, y + at * scale, scale, scale, color);
        return;
    }
    if (c == 0xbfU || c == 0xa1U) { /* the Spanish opening marks: ? and ! turned */
        const u8 *glyph = label_font[(c == 0xbfU ? '?' : '!') - 0x20];
        for (int row = 0; row < 7; row++)
            for (int column = 0; column < 5; column++)
                if (glyph[6 - row] & (1U << column))
                    rectangle(x + column * scale, y + row * scale, scale, scale, color);
        return;
    }
    n = words_rows(c, rows);
    if (n) {
        /* 8 rows of 5 are a letter and the mark's row above it, 12 of 12 a wide one. */
        int bits = n == 12 ? 12 : 5, top = n == 12 ? y - scale : y - scale;
        for (int row = 0; row < n; row++)
            for (int column = 0; column < bits; column++)
                if (rows[row] & (1U << (bits - 1 - column)))
                    rectangle(x + column * scale, top + row * scale, scale, scale, color);
        return;
    }
    /* These Russian letters look like Latin ones and are not in the file. */
    static const u16 like[] = {0x410, 0x412, 0x415, 0x41a, 0x41c, 0x41d, 0x41e, 0x420, 0x421,
                               0x422, 0x425};
    for (u32 i = 0U; i < sizeof(like) / sizeof(like[0]); i++)
        if (like[i] == c) {
            label_character(x, y, (u8)"ABEKMHOPCTX"[i], scale, color);
            return;
        }
#ifdef BIRD_WORDS_AUDIT_FALLBACK
    BIRD_WORDS_AUDIT_FALLBACK(c, words_plain(c), wide);
#endif
    if (words_columns(c)) label_character(x, y, words_plain(c), scale, color);
    if (wide) label_character(x + 6 * scale, y, '?', scale, color);
}

/* Letter cells the text takes in the person's language. */
static __attribute__((unused)) int words_length(const char *text) {
    int cells = 0;
    for (text = words_of(text); *text;) cells += words_columns(words_decode(&text));
    return cells;
}

/* The text in the person's language, in the label face. */
static __attribute__((unused)) void label_text(int x, int y, const char *text, int scale, u32 color) {
    for (text = words_of(text); *text;) {
        u32 c = words_decode(&text);
        words_character(x, y, c, scale, color);
        x += words_columns(c) * 6 * scale;
    }
}

#endif
