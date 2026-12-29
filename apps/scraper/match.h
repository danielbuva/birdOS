/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Which picture belongs to a game file. docs/SCRAPER.md#matching.
 *
 * Everything is decided on the handheld from picture-index.bin, which
 * picture-index.py makes ahead of time. No service is asked and no name leaves
 * the card. The index builder runs this same code, so a key can't differ
 * between the two. */
#ifndef BIRD_MATCH_H
#define BIRD_MATCH_H
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define MATCH_MAGIC "BIRDPIX2"
#define MATCH_TOKENS 24
#define MATCH_KEY 160

/* ---- names ---- */

struct words {
    int count;
    char text[MATCH_TOKENS][24];
};

enum { R_USA = 1, R_EUROPE = 2, R_JAPAN = 4, R_WORLD = 8, R_OTHER = 16 };
enum { T_EARLY = 1, T_UNOFFICIAL = 2 };

struct tags {
    unsigned region, flags;
    int disc, revision, others;
};

/* Accented Latin letters as plain ones, by the second UTF-8 byte. */
static inline int match_fold(const unsigned char *s, int *used)
{
    static const char c3[] = "aaaaaaaceeeeiiiidnooooo ouuuuyps"
                             "aaaaaaaceeeeiiiidnooooo ouuuuypy";
    static const char c4[] = "aaaaaaccccccccddddeeeeeeeeeegggggggghhhhiiiiiiiiiiiijjkkkllllllll";
    static const char c5[] = "lllnnnnnnnnnoooooooorrrrrrssssssssttttttuuuuuuuuuuuuwwyyyzzzzzzs";
    unsigned i = s[1] & 0x3f;
    *used = 2;
    if ((s[1] & 0xc0) != 0x80)
        return *used = 1, ' ';
    if (s[0] == 0xc3)
        return c3[i];
    if (s[0] == 0xc4 && i < sizeof(c4) - 1)
        return c4[i];
    if (s[0] == 0xc5 && i < sizeof(c5) - 1)
        return c5[i];
    if (s[0] == 0xcc || (s[0] == 0xcd && i < 0x30))
        return 0;               /* a combining accent, as macOS writes them */
    return -1;                  /* another script: kept as it is */
}

static inline void match_word(struct words *w, char *word, int length, bool first)
{
    static const char *const same[][2] = {
        { "ii", "2" }, { "iii", "3" }, { "iv", "4" }, { "v", "5" }, { "vi", "6" }, { "vii", "7" },
        { "viii", "8" }, { "ix", "9" }, { "xi", "11" }, { "xii", "12" }, { "xiii", "13" },
        { "xiv", "14" }, { "xv", "15" }, { "xvi", "16" }, { "brothers", "bros" }, { "versus", "vs" },
        { "junior", "jr" }, { "volume", "vol" }, { "part", "pt" }, { "doctor", "dr" },
        { "mister", "mr" }, { "&", "" }, { "and", "" }, { "the", "" },
    };
    word[length] = 0;
    /* "007" and "7", but "0" stays */
    while (length > 1 && word[0] == '0' && word[1] >= '0' && word[1] <= '9')
        word++, length--;
    for (unsigned i = 0; i < sizeof(same) / sizeof(*same); i++)
        if ((!first || i > 13) && !strcmp(word, same[i][0]))
            word = (char *)same[i][1];
    if (first && (!strcmp(word, "a") || !strcmp(word, "an")))
        return;
    if (*word && w->count < MATCH_TOKENS)
        strcpy(w->text[w->count++], word);
}

/* The title in words: no tags, accents, punctuation, articles or roman
 * numbers. "Boy and His Blob, A (USA)" and "a_boy_&_his_blob" are the same.
 * `part` picks one side of "Name ~ Other name". */
static inline bool match_words(struct words *w, const char *name, int length, int part)
{
    char word[24];
    int n = 0, at = 0;
    const unsigned char *s = (const unsigned char *)name, *end = s + length;

    w->count = 0;
    for (; part; part--) {
        while (s + 2 < end && memcmp(s, " ~ ", 3))
            s++;
        if (s + 2 >= end)
            return false;
        s += 3;
    }
    while (s < end) {
        int c = *s, used = 1;
        if ((c == '(' || c == '[') && at)
            break;
        if (c == ' ' && s + 2 < end && s[1] == '~' && s[2] == ' ')
            break;
        if (c >= 0x80) {
            c = s + 1 < end ? match_fold(s, &used) : ' ';
            if (!c) {
                s += used;
                continue;
            }
            if (c < 0) {
                used = 1;
                c = *s;
            }
        } else if (c >= 'A' && c <= 'Z')
            c += 32;
        if (c == '\'' || c == '`') {
            s += used;
            continue;
        }
        at++;
        /* ", A" and ", An" at the end of a title are its article */
        if (c == ',' && s + 2 < end && s[1] == ' ' && (s[2] | 32) == 'a') {
            int skip = s + 3 < end && (s[3] | 32) == 'n' ? 4 : 3;
            if (s + skip >= end || (s[skip] == ' ' && s + skip + 1 < end &&
                                    (s[skip + 1] == '(' || s[skip + 1] == '-' || s[skip + 1] == '['))) {
                used = skip;
                c = ' ';
            }
        }
        if (c == '&')
            c = ' ';
        if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c >= 0x80) {
            if (n < (int)sizeof(word) - 1)
                word[n++] = (char)c;
        } else if (n) {
            match_word(w, word, n, !w->count);
            n = 0;
        }
        s += used;
    }
    if (n)
        match_word(w, word, n, !w->count);
    return w->count > 0;
}

/* The words without spaces, so "Pac-Man" is "PacMan". */
static inline int match_key(char *key, const struct words *w)
{
    int n = 0;
    for (int i = 0; i < w->count; i++)
        for (const char *s = w->text[i]; *s && n < MATCH_KEY - 1; s++)
            key[n++] = *s;
    key[n] = 0;
    return n;
}

static inline uint32_t match_hash(const char *s, int length)
{
    uint32_t h = 2166136261u;
    while (length--)
        h = (h ^ (unsigned char)*s++) * 16777619u;
    return h;
}

static inline void match_tag(struct tags *t, const char *s, int n)
{
    static const struct { const char *text; unsigned char region, flags; } known[] = {
        { "usa", R_USA, 0 }, { "us", R_USA, 0 }, { "u", R_USA, 0 }, { "ue", R_USA | R_EUROPE, 0 },
        { "ju", R_USA | R_JAPAN, 0 }, { "jue", R_WORLD, 0 }, { "w", R_WORLD, 0 }, { "world", R_WORLD, 0 },
        { "eu", R_EUROPE, 0 }, { "e", R_EUROPE, 0 }, { "europe", R_EUROPE, 0 }, { "uk", R_EUROPE, 0 },
        { "france", R_EUROPE, 0 }, { "germany", R_EUROPE, 0 }, { "spain", R_EUROPE, 0 },
        { "italy", R_EUROPE, 0 }, { "netherlands", R_EUROPE, 0 }, { "sweden", R_EUROPE, 0 },
        { "australia", R_EUROPE, 0 }, { "scandinavia", R_EUROPE, 0 }, { "f", R_EUROPE, 0 },
        { "g", R_EUROPE, 0 }, { "j", R_JAPAN, 0 }, { "jp", R_JAPAN, 0 }, { "japan", R_JAPAN, 0 },
        { "asia", R_OTHER, 0 }, { "korea", R_OTHER, 0 }, { "china", R_OTHER, 0 }, { "taiwan", R_OTHER, 0 },
        { "brazil", R_OTHER, 0 }, { "canada", R_USA, 0 },
        { "beta", 0, T_EARLY }, { "proto", 0, T_EARLY }, { "demo", 0, T_EARLY }, { "sample", 0, T_EARLY },
        { "prototype", 0, T_EARLY }, { "alpha", 0, T_EARLY }, { "kiosk", 0, T_EARLY },
        { "hack", 0, T_UNOFFICIAL }, { "pirate", 0, T_UNOFFICIAL }, { "unl", 0, T_UNOFFICIAL },
        { "aftermarket", 0, T_UNOFFICIAL }, { "bootleg", 0, T_UNOFFICIAL },
    };
    char word[16];
    int k = 0, digits = 0, value = 0;
    while (n && *s == ' ')
        s++, n--;
    while (k < n && k < 15 && s[k] != ' ') {
        word[k] = s[k] >= 'A' && s[k] <= 'Z' ? s[k] + 32 : s[k];
        k++;
    }
    word[k] = 0;
    for (int i = k; i < n && digits < 4; i++)
        if (s[i] >= '0' && s[i] <= '9')
            value = value * 10 + s[i] - '0', digits++;
        else if ((s[i] | 32) >= 'a' && (s[i] | 32) <= 'h' && i == n - 1 && !digits)
            value = (s[i] | 32) - 'a' + 1;
        else if (digits || s[i] != ' ')
            break;
    if (!strcmp(word, "disc") || !strcmp(word, "disk") || !strcmp(word, "cd")) {
        t->disc = value;
        return;
    }
    if (!strcmp(word, "rev")) {
        t->revision = value;
        return;
    }
    for (unsigned i = 0; i < sizeof(known) / sizeof(*known); i++)
        if (!strcmp(word, known[i].text) && (k == n || known[i].flags)) {
            t->region |= known[i].region;
            t->flags |= known[i].flags;
            return;
        }
    t->others++;
}

static inline struct tags match_tags(const char *name, int length)
{
    struct tags t = { 0 };
    for (int i = 0; i < length; i++)
        if (name[i] == '(') {
            int start = ++i;
            for (; i < length && name[i] != ')'; i++)
                if (name[i] == ',') {
                    match_tag(&t, name + start, i - start);
                    start = i + 1;
                }
            match_tag(&t, name + start, i - start);
        }
    return t;
}

/* ---- the index ---- */

struct match_header {           /* little endian, like everything we run on */
    char magic[8];
    uint32_t size, sets, set_at, text_at;
    uint32_t reserved[2];
};
struct match_set {
    char name[56];              /* the picture collection's name in its address */
    char commit[40];            /* its version the names were read from, not NUL terminated */
    uint32_t title_at, titles;  /* struct match_title, by hash */
    uint32_t crc_at, crcs;      /* struct match_ref, by CRC-32 of the game */
    uint32_t file_at, files;    /* struct match_ref, by match_hash of an arcade file name */
    uint32_t fact_at, facts;    /* struct match_fact, by title or arcade file name */
};
/* What is known about a title. The texts are offsets like a picture's, without
 * a kind letter. 0: not known. */
struct match_fact {
    uint32_t hash;
    uint16_t year;
    uint8_t players, reserved;
    uint32_t genre, developer, publisher;
};
struct match_title { uint32_t hash, picture; };
struct match_ref { uint32_t value, picture; };
/* A picture is its offset in the text: a kind letter (B box, S game, T title
 * screen), then its name, NUL terminated. */

struct match_loose {
    uint32_t (*word)[MATCH_TOKENS]; /* hashes of the words of each title */
    unsigned char *count;
    uint32_t *seen;                 /* word counts, then the end of each list in rows */
    uint32_t *rows;                 /* title numbers in order, grouped by word */
    unsigned searches;
    int state;
};
#define SEEN 65536u

struct match_index {
    const unsigned char *data;
    const struct match_header *head;
    const struct match_set *sets;
    const char *text;
    struct match_loose *loose;  /* one for each set, made when first needed */
};

struct match_answer {
    int set;
    uint32_t picture;
    char how;                   /* n name, c content, f file name, l like it, 0 nothing */
};

static inline bool match_open(struct match_index *x, const void *data, size_t size)
{
    const struct match_header *h = data;
    memset(x, 0, sizeof(*x));
    if (size < sizeof(*h) || memcmp(h->magic, MATCH_MAGIC, 8) || h->size != size || h->sets > 256 ||
        h->set_at > size || h->sets * sizeof(struct match_set) > size - h->set_at ||
        h->text_at >= size || ((const char *)data)[size - 1])
        return false;
    x->data = data;
    x->head = h;
    x->sets = (const void *)(x->data + h->set_at);
    x->text = (const char *)x->data + h->text_at;
    for (unsigned i = 0; i < h->sets; i++) {
        const struct match_set *s = &x->sets[i];
        const uint32_t part[3][2] = { { s->title_at, s->titles }, { s->crc_at, s->crcs }, { s->file_at, s->files } };
        for (int p = 0; p < 3; p++)
            if (part[p][0] > size || part[p][1] > (size - part[p][0]) / 8)
                return false;
        if (s->fact_at > size || s->facts > (size - s->fact_at) / sizeof(struct match_fact))
            return false;
        if (!memchr(s->name, 0, sizeof(s->name)))
            return false;
    }
    x->loose = calloc(h->sets + 1, sizeof(*x->loose));
    return x->loose != NULL;
}

static inline const char *match_name(const struct match_index *x, uint32_t picture)
{
    return picture < x->head->size - x->head->text_at - 1 ? x->text + picture + 1 : "";
}

static inline char match_kind(const struct match_index *x, uint32_t picture)
{
    return picture < x->head->size - x->head->text_at ? x->text[picture] : 0;
}

/* The first entry whose value is not below. */
static inline uint32_t match_find(const void *table, uint32_t count, uint32_t value)
{
    const struct match_ref *r = table;
    uint32_t low = 0;
    while (count) {
        uint32_t half = count / 2;
        if (r[low + half].value < value)
            low += half + 1, count -= half + 1;
        else
            count = half;
    }
    return low;
}

/* The release to prefer for a file that names none. The app's settings. */
static unsigned match_home = R_USA | R_WORLD;

/* How well one release's picture stands in for another release. */
static inline int match_score(const struct match_index *x, const struct tags *want, uint32_t picture)
{
    const char *name = match_name(x, picture);
    struct tags t = match_tags(name, (int)strlen(name));
    unsigned region = want->region ? want->region : match_home;
    int score = match_kind(x, picture) == 'B' ? 60 : match_kind(x, picture) == 'S' ? 20 : 0;
    score += t.region & region ? 20 : (t.region | region) & R_WORLD ? 14
           : t.region & R_USA ? 10 : t.region & R_EUROPE ? 9 : t.region & R_JAPAN ? 5 : 3;
    score -= (t.flags ^ want->flags) & T_EARLY ? 15 : 0;
    score -= (t.flags ^ want->flags) & T_UNOFFICIAL ? 8 : 0;
    score += t.disc == want->disc ? 3 : t.disc > 1 ? -2 : 0;
    score += t.revision == want->revision ? 1 : 0;
    return score - (t.others > 6 ? 6 : t.others);
}

static inline bool match_title_is(const struct match_index *x, uint32_t picture, const char *key)
{
    const char *name = match_name(x, picture);
    struct words w;
    char other[MATCH_KEY];
    for (int part = 0; match_words(&w, name, (int)strlen(name), part); part++) {
        match_key(other, &w);
        if (!strcmp(key, other))
            return true;
    }
    return false;
}

/* The very same release. Collections write "_" for what a file name can't hold. */
static inline bool match_same(const char *stem, const char *name)
{
    while (*stem && (*stem == *name || (*name == '_' && strchr("&*/:`<>?\\|\"", *stem))))
        stem++, name++;
    return !*stem && !*name;
}

static inline bool match_by_title(const struct match_index *x, int set, const struct words *w,
                                  const struct tags *want, const char *stem, uint32_t *picture)
{
    const struct match_set *s = &x->sets[set];
    const struct match_title *t = (const void *)(x->data + s->title_at);
    char key[MATCH_KEY];
    int best = -1000, length = match_key(key, w);
    uint32_t hash = match_hash(key, length);
    for (uint32_t i = match_find(t, s->titles, hash); length && i < s->titles && t[i].hash == hash; i++) {
        int score = match_score(x, want, t[i].picture) + (match_same(stem, match_name(x, t[i].picture)) ? 30 : 0);
        if (score > best && match_title_is(x, t[i].picture, key)) {
            best = score;
            *picture = t[i].picture;
        }
    }
    return best > -1000;
}

static inline bool match_by_ref(const struct match_index *x, uint32_t at, uint32_t count,
                                uint32_t value, uint32_t *picture)
{
    const struct match_ref *r = (const void *)(x->data + at);
    uint32_t i = match_find(r, count, value);
    if (i == count || r[i].value != value)
        return false;
    *picture = r[i].picture;
    return true;
}

/* ---- a name that is only like one we know ---- */

static inline bool match_number(const char *s)
{
    for (; *s; s++)
        if (*s < '0' || *s > '9')
            return false;
    return true;
}

/* Numbers keep the top bit, so "2" is never taken for "3". */
static inline uint32_t match_word_hash(const char *s)
{
    uint32_t h = match_hash(s, (int)strlen(s));
    return match_number(s) ? h | 0x80000000u : h & 0x7fffffffu;
}

static inline struct match_loose *match_loosen(struct match_index *x, int set)
{
    struct match_loose *l = &x->loose[set];
    const struct match_set *s = &x->sets[set];
    const struct match_title *t = (const void *)(x->data + s->title_at);
    if (l->state)
        return l->state > 0 ? l : NULL;
    l->word = calloc(s->titles + 1, sizeof(*l->word));
    l->count = calloc(s->titles + 1, 1);
    l->seen = calloc(SEEN, sizeof(*l->seen));
    if (!l->word || !l->count || !l->seen) {
        free(l->word), free(l->count), free(l->seen);
        l->state = -1;
        return NULL;
    }
    for (uint32_t i = 0; i < s->titles; i++) {
        const char *name = match_name(x, t[i].picture);
        struct words w;
        char key[MATCH_KEY];
        for (int part = 0; match_words(&w, name, (int)strlen(name), part); part++) {
            int length = match_key(key, &w);
            if (match_hash(key, length) != t[i].hash)
                continue;
            l->count[i] = (unsigned char)w.count;
            for (int k = 0; k < w.count; k++)
                l->word[i][k] = match_word_hash(w.text[k]);
            break;
        }
        /* releases of one title count once */
        if (!i || t[i].hash != t[i - 1].hash)
            for (int k = 0; k < l->count[i]; k++)
                l->seen[l->word[i][k] % SEEN]++;
    }
    l->state = 1;
    return l;
}

static inline void match_close(struct match_index *x)
{
    for (unsigned i = 0; x->loose && i < x->head->sets; i++) {
        struct match_loose *l = &x->loose[i];
        if (l->state > 0)
            free(l->word), free(l->count), free(l->seen), free(l->rows);
    }
    free(x->loose);
    x->loose = NULL;
}

/* On repeated requests, turn the counts we already have into lists of
 * titles. Keep the plain scan for small sets and if memory runs short. */
static inline void match_index_words(struct match_loose *l, const struct match_title *t, uint32_t count)
{
    if (count > UINT32_MAX / MATCH_TOKENS)
        return;
    uint32_t total = 0;
    for (uint32_t i = 0; i < SEEN; i++)
        total += l->seen[i];
    l->rows = malloc(((size_t)total + 1) * sizeof(*l->rows));
    if (!l->rows)
        return;
    total = 0;
    for (uint32_t i = 0; i < SEEN; i++) {
        uint32_t n = l->seen[i];
        l->seen[i] = total;
        total += n;
    }
    for (uint32_t i = 0; i < count; i++)
        if (!i || t[i].hash != t[i - 1].hash)
            for (int k = 0; k < l->count[i]; k++)
                l->rows[l->seen[l->word[i][k] % SEEN]++] = i;
}

static inline uint32_t match_frequency(const struct match_loose *l, uint32_t word)
{
    uint32_t key = word % SEEN;
    return l->seen[key] - (l->rows && key ? l->seen[key - 1] : 0);
}

struct match_range { uint32_t next, end; };

/* Any number in the query has to occur. Otherwise take the rarest
 * words until those left over cannot reach 45% of the weight. Use 44%
 * to stay away from the rounding boundary. A collision can only add
 * candidates. The usual comparison still decides every match. */
static inline int match_ranges(struct match_range *ranges, const struct match_loose *l,
                               const uint32_t *mine, const double *weight, int count, double left)
{
    int number = -1, used = 0;
    for (int k = 0; k < count; k++)
        if ((mine[k] >> 31) && (number < 0 || weight[k] > weight[number]))
            number = k;
    uint32_t taken = 0;
    double stop = left * 0.44;
    do {
        int best = number;
        if (best < 0)
            for (int k = 0; k < count; k++)
                if (!(taken >> k & 1U) && (best < 0 || weight[k] > weight[best]))
                    best = k;
        if (best < 0)
            break;
        uint32_t key = mine[best] % SEEN;
        ranges[used++] = (struct match_range){key ? l->seen[key - 1] : 0, l->seen[key]};
        taken |= 1U << best;
        left -= weight[best];
    } while (number < 0 && left >= stop);
    return used;
}

/* Every word is weighed by how rare it is among the titles, so "Legend" says
 * little and "Awakening" a lot. A wrong picture is worse than none: all
 * numbers must agree, and a second title that is about as near ends it. */
static inline bool match_by_likeness(struct match_index *x, int set, const struct words *w,
                                     const struct tags *want, const char *stem, uint32_t *picture)
{
    const struct match_set *s = &x->sets[set];
    const struct match_title *t = (const void *)(x->data + s->title_at);
    struct match_loose *l = match_loosen(x, set);
    uint32_t mine[MATCH_TOKENS];
    double weight[MATCH_TOKENS], all = 0, best = 0, second = 0;
    uint32_t found = 0, start = 0;
    int starts = 0;
    if (!l || !s->titles)
        return false;
    if (s->titles >= 512 && l->searches < 8 && ++l->searches == 8)
        match_index_words(l, t, s->titles);
    for (int k = 0; k < w->count; k++) {
        uint32_t seen;
        mine[k] = match_word_hash(w->text[k]);
        seen = match_frequency(l, mine[k]);
        weight[k] = log((s->titles + 1.0) / (seen + 0.5));
        if (weight[k] < 0.1)
            weight[k] = 0.1;
        all += weight[k];
    }
    struct match_range ranges[MATCH_TOKENS];
    int lists = l->rows ? match_ranges(ranges, l, mine, weight, w->count, all) : 0;
    for (uint32_t i = 0; i < s->titles; i++) {
        if (lists) {
            /* Merge in title order. A title that shares several words
             * must still be scored just once. */
            uint32_t next = s->titles;
            for (int k = 0; k < lists; k++) {
                struct match_range *r = ranges + k;
                while (r->next < r->end && l->rows[r->next] < i)
                    r->next++;
                if (r->next < r->end && l->rows[r->next] < next)
                    next = l->rows[r->next];
            }
            if (next == s->titles)
                break;
            i = next;
        }
        uint32_t used = 0;
        double both = 0, theirs = 0, score;
        bool numbers = true, begins = l->count[i] > 0;
        if (i && t[i].hash == t[i - 1].hash)
            continue;
        for (int k = 0; k < w->count; k++) {
            int j = 0;
            begins = begins && k < l->count[i] && l->word[i][k] == mine[k];
            while (j < l->count[i] && (used >> j & 1 || l->word[i][j] != mine[k]))
                j++;
            if (j < l->count[i])
                used |= 1u << j, both += weight[k];
            else if (mine[k] & 0x80000000u)
                numbers = false;
        }
        if (!numbers || both < all * 0.45)
            continue;
        for (int j = 0; j < l->count[i]; j++) {
            double one = log((s->titles + 1.0) / (match_frequency(l, l->word[i][j]) + 0.5));
            theirs += one < 0.1 ? 0.1 : one;
            if (!(used >> j & 1) && l->word[i][j] & 0x80000000u)
                numbers = false;
        }
        /* one common word says nothing: "Force" isn't "Mercenary Force" */
        if (!numbers || (w->count == 1 && !begins))
            continue;
        if (begins)
            starts++, start = i;
        score = both / (all + theirs - both);
        if (both > all - 0.001)     /* all of my words are in it */
            score += 0.12;
        else if (both < theirs - 0.001) /* each has a word the other lacks: Ruby and Sapphire */
            score -= 0.15;
        if (score > best) {
            second = best;
            best = score;
            found = i;
        } else if (score > second)
            second = score;
    }
    if (best < 0.62 || best - second < 0.08) {
        /* "Brain Age", when only one title goes on from there */
        if (starts != 1 || w->count < 2)
            return false;
        found = start;
    }
    /* the best release of that title */
    char key[MATCH_KEY];
    struct words other;
    const char *name = match_name(x, t[found].picture);
    for (int part = 0; match_words(&other, name, (int)strlen(name), part); part++) {
        int length = match_key(key, &other);
        if (match_hash(key, length) == t[found].hash)
            return match_by_title(x, set, &other, want, stem, picture);
    }
    return false;
}

/* ---- systems ---- */

/* The collections that hold a system's pictures, best first. */
struct match_system {
    const char *directory;
    const char *sets[3];
    bool arcade;                /* the file name is a short name, not a title */
};
static const struct match_system match_systems[] = {
    { "32X", { "Sega - 32X" }, 0 },
    { "A2600", { "Atari - 2600" }, 0 },
    { "A5200", { "Atari - 5200" }, 0 },
    { "A7800", { "Atari - 7800" }, 0 },
    { "AMIGA", { "Commodore - Amiga" }, 0 },
    { "ARDUBOY", { "Arduboy Inc - Arduboy" }, 0 },
    { "ATARI800", { "Atari - 8-bit Family" }, 0 },
    { "ATARIST", { "Atari - ST" }, 0 },
    { "ATOMISWAVE", { "Atomiswave", "MAME" }, 1 },
    { "C64", { "Commodore - 64" }, 0 },
    { "CAVESTORY", { "Cave Story" }, 0 },
    { "SCUMMVM", { "ScummVM" }, 0 },
    { "CHANNELF", { "Fairchild - Channel F" }, 0 },
    { "PC88", { "NEC - PC-8001 - PC-8801" }, 0 },
    { "PC98", { "NEC - PC-98" }, 0 },
    { "X1", { "Sharp - X1" }, 0 },
    { "VIC20", { "Commodore - VIC-20" }, 0 },
    { "PLUS4", { "Commodore - Plus-4" }, 0 },
    { "C128", { "Commodore - 128" }, 0 },
    { "PET", { "Commodore - PET" }, 0 },
    { "3DO", { "The 3DO Company - 3DO" }, 0 },
    { "J2ME", { "Mobile - J2ME" }, 0 },
    { "CHIP8", { "CHIP-8" }, 0 },
    { "COLECO", { "Coleco - ColecoVision" }, 0 },
    { "CPC", { "Amstrad - CPC" }, 0 },
    { "CPS1", { "FBNeo - Arcade Games", "MAME" }, 1 },
    { "CPS2", { "FBNeo - Arcade Games", "MAME" }, 1 },
    { "CPS3", { "FBNeo - Arcade Games", "MAME" }, 1 },
    { "DOOM", { "DOOM" }, 0 },
    { "DOS", { "DOS" }, 0 },
    { "DREAMCAST", { "Sega - Dreamcast" }, 0 },
    { "FBNEO", { "FBNeo - Arcade Games", "MAME" }, 1 },
    { "FC", { "Nintendo - Nintendo Entertainment System", "Nintendo - Family Computer Disk System" }, 0 },
    { "GB", { "Nintendo - Game Boy", "Nintendo - Game Boy Color" }, 0 },
    { "GBA", { "Nintendo - Game Boy Advance" }, 0 },
    { "GBC", { "Nintendo - Game Boy Color", "Nintendo - Game Boy" }, 0 },
    { "GG", { "Sega - Game Gear", "Sega - Master System - Mark III" }, 0 },
    { "GW", { "Handheld Electronic Game" }, 0 },
    { "HBMAME", { "MAME", "FBNeo - Arcade Games" }, 1 },
    { "INTV", { "Mattel - Intellivision" }, 0 },
    { "LYNX", { "Atari - Lynx" }, 0 },
    { "MAME", { "MAME", "FBNeo - Arcade Games" }, 1 },
    { "MD", { "Sega - Mega Drive - Genesis" }, 0 },
    { "MEGADUCK", { "Welback - Mega Duck" }, 0 },
    { "MS", { "Sega - Master System - Mark III" }, 0 },
    { "MSX", { "Microsoft - MSX", "Microsoft - MSX2" }, 0 },
    { "N64", { "Nintendo - Nintendo 64" }, 0 },
    { "NAOMI", { "Sega - Naomi", "MAME" }, 1 },
    { "NDS", { "Nintendo - Nintendo DS" }, 0 },
    { "NEOCD", { "SNK - Neo Geo CD" }, 0 },
    { "NEOGEO", { "FBNeo - Arcade Games", "MAME" }, 1 },
    { "NGP", { "SNK - Neo Geo Pocket Color", "SNK - Neo Geo Pocket" }, 0 },
    { "ODYSSEY2", { "Magnavox - Odyssey2" }, 0 },
    { "PCE", { "NEC - PC Engine - TurboGrafx 16" }, 0 },
    { "PCECD", { "NEC - PC Engine CD - TurboGrafx-CD" }, 0 },
    { "POKEMINI", { "Nintendo - Pokemon Mini" }, 0 },
    { "PS", { "Sony - PlayStation" }, 0 },
    { "PSP", { "Sony - PlayStation Portable" }, 0 },
    { "QUAKE", { "Quake" }, 0 },
    { "SATURN", { "Sega - Saturn" }, 0 },
    { "SEGACD", { "Sega - Mega-CD - Sega CD" }, 0 },
    { "SEGAPICO", { "Sega - PICO" }, 0 },
    { "SG1000", { "Sega - SG-1000" }, 0 },
    { "SGB", { "Nintendo - Game Boy", "Nintendo - Game Boy Color" }, 0 },
    { "SNES", { "Nintendo - Super Nintendo Entertainment System" }, 0 },
    { "SUPERGRAFX", { "NEC - PC Engine SuperGrafx" }, 0 },
    { "SUPERVISION", { "Watara - Supervision" }, 0 },
    { "TIC80", { "TIC-80" }, 0 },
    { "UZEBOX", { "Uzebox" }, 0 },
    { "VB", { "Nintendo - Virtual Boy" }, 0 },
    { "VECTREX", { "GCE - Vectrex" }, 0 },
    { "VIRCON32", { "Vircon32" }, 0 },
    { "WASM4", { "WASM-4" }, 0 },
    { "WS", { "Bandai - WonderSwan Color", "Bandai - WonderSwan" }, 0 },
    { "X68000", { "Sharp - X68000" }, 0 },
    { "ZX81", { "Sinclair - ZX 81" }, 0 },
    { "ZXS", { "Sinclair - ZX Spectrum" }, 0 },

};

static inline const struct match_system *match_system(const char *directory)
{
    for (unsigned i = 0; i < sizeof(match_systems) / sizeof(*match_systems); i++)
        if (!strcmp(match_systems[i].directory, directory))
            return &match_systems[i];
    return NULL;
}

static inline int match_set(const struct match_index *x, const char *name)
{
    for (unsigned i = 0; name && i < x->head->sets; i++)
        if (!strcmp(x->sets[i].name, name))
            return (int)i;
    return -1;
}

/* "0123 - Name" and "12. Name", as release lists number them. */
static inline int match_prefix(const char *name, int length)
{
    int n = 0;
    while (n < length && name[n] >= '0' && name[n] <= '9')
        n++;
    if (n < 2 || n > 4 || n + 2 >= length)
        return 0;
    if (!memcmp(name + n, " - ", 3))
        return n + 3;
    if (!memcmp(name + n, ". ", 2))
        return n + 2;
    return 0;                   /* "2020 Super Baseball" keeps its number */
}

/* `crc` is asked for only when the name didn't answer, since it may mean
 * reading the whole game. It returns false when there is none. */
static inline struct match_answer match_game(struct match_index *x, const struct match_system *system,
                                             const char *stem, bool (*crc)(void *, uint32_t *), void *context)
{
    struct match_answer a = { -1, 0, 0 };
    int length = (int)strlen(stem), skip = match_prefix(stem, length);
    struct tags tags = match_tags(stem, length);
    struct words w;
    uint32_t value;
    char lower[64];
    int sets[3];
    for (int i = 0; i < 3; i++)
        sets[i] = match_set(x, system->sets[i]);
#define TRY(way, call) \
    for (int i = 0; i < 3; i++) \
        if (sets[i] >= 0 && (call)) { \
            a.set = sets[i]; \
            a.how = way; \
            return a; \
        }
    if (system->arcade && length < (int)sizeof(lower)) {
        for (int i = 0; i <= length; i++)
            lower[i] = stem[i] >= 'A' && stem[i] <= 'Z' ? stem[i] + 32 : stem[i];
        value = match_hash(lower, length);
        TRY('f', match_by_ref(x, x->sets[sets[i]].file_at, x->sets[sets[i]].files, value, &a.picture))
    }
    if (match_words(&w, stem, length, 0))
        TRY('n', match_by_title(x, sets[i], &w, &tags, stem, &a.picture))
    if (skip && match_words(&w, stem + skip, length - skip, 0))
        TRY('n', match_by_title(x, sets[i], &w, &tags, stem, &a.picture))
    if (crc && !system->arcade && crc(context, &value))
        TRY('c', match_by_ref(x, x->sets[sets[i]].crc_at, x->sets[sets[i]].crcs, value, &a.picture))
    if (match_words(&w, stem + skip, length - skip, 0))
        TRY('l', match_by_likeness(x, sets[i], &w, &tags, stem, &a.picture))
#undef TRY
    return a;
}

/* ---- what is known about a game ---- */

static inline const char *match_fact_text(const struct match_index *x, uint32_t at)
{
    return at < x->head->size - x->head->text_at ? x->text + at : "";
}

static inline const struct match_fact *match_fact(const struct match_index *x, const struct match_system *system,
                                                  uint32_t hash)
{
    for (int i = 0; i < 3; i++) {
        int set = match_set(x, system->sets[i]);
        const unsigned char *facts = set < 0 ? NULL : x->data + x->sets[set].fact_at;
        uint32_t low = 0, count = set < 0 ? 0 : x->sets[set].facts;
        while (count) {
            uint32_t half = count / 2;
            const struct match_fact *f = (const struct match_fact *)(const void *)facts + low + half;
            if (f->hash == hash)
                return f;
            if (f->hash < hash)
                low += half + 1, count -= half + 1;
            else
                count = half;
        }
    }
    return NULL;
}

/* By the file's own name, or else by the name of the picture it got. */
static inline const struct match_fact *match_facts(const struct match_index *x, const struct match_system *system,
                                                   const char *stem, const struct match_answer *a)
{
    const struct match_fact *f = NULL;
    int length = (int)strlen(stem), skip = match_prefix(stem, length);
    const char *names[3] = { stem, skip ? stem + skip : NULL, a->how ? match_name(x, a->picture) : NULL };
    struct words w;
    char key[MATCH_KEY];
    if (system->arcade && length < MATCH_KEY) {
        for (int i = 0; i < length; i++)
            key[i] = stem[i] >= 'A' && stem[i] <= 'Z' ? stem[i] + 32 : stem[i];
        f = match_fact(x, system, match_hash(key, length));
    }
    for (int i = 0; i < 3 && !f; i++)
        if (names[i] && match_words(&w, names[i], (int)strlen(names[i]), 0))
            f = match_fact(x, system, match_hash(key, match_key(key, &w)));
    return f;
}
#endif
