/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Check the short list of likely titles against trying every title. */
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include "match.h"

enum { TITLES = 2048, SLOT = 180 };
static struct fixture {
    struct match_header header;
    struct match_set set;
    struct match_title titles[TITLES];
    char text[TITLES][SLOT];
} data;

static int by_hash(const void *a, const void *b)
{
    uint32_t x = ((const struct match_title *)a)->hash, y = ((const struct match_title *)b)->hash;
    return (x > y) - (x < y);
}

static void add(const char *name)
{
    int n = (int)data.set.titles++;
    assert(n < TITLES);
    struct words w;
    char key[MATCH_KEY];
    assert(match_words(&w, name, (int)strlen(name), 0));
    int length = match_key(key, &w);
    assert(snprintf(data.text[n], SLOT, "B%s", name) < SLOT);
    data.titles[n] = (struct match_title){match_hash(key, length), (uint32_t)n * SLOT};
}

static unsigned seed = 912;
static unsigned pick(unsigned limit)
{
    seed = seed * 1664525u + 1013904223u;
    return (seed >> 8) % limit;
}

static struct match_index scan, fast;
static unsigned matched, missed;

static bool compare(const char *query)
{
    struct tags tags = match_tags(query, (int)strlen(query));
    struct words w;
    assert(match_words(&w, query, (int)strlen(query), 0));
    uint32_t a = 0, b = 0;
    bool yes = match_by_likeness(&scan, 0, &w, &tags, query, &a);
    assert(match_by_likeness(&fast, 0, &w, &tags, query, &b) == yes);
    assert(!yes || a == b);
    if (yes)
        matched++;
    else
        missed++;
    return yes;
}

/* Frozen cover IDs and explicit declines, independent of the shortlist score. */
static void truth_labels(void)
{
    memset(&data, 0, sizeof(data));
    memcpy(data.header.magic, MATCH_MAGIC, 8);
    data.header.size = sizeof(data);
    data.header.sets = 1;
    data.header.set_at = offsetof(struct fixture, set);
    data.header.text_at = offsetof(struct fixture, text);
    data.set.title_at = offsetof(struct fixture, titles);
    strcpy(data.set.name, "Synthetic");
    static const char *const covers[] = {
        "Blue Lantern (USA)", "Blue Lantern (Europe)",
        "Fable Nest 2 (USA)", "Fable Nest 3 (USA)",
        "Wisp Marsh Spring (USA)", "Wisp Marsh Autumn (USA)",
        "Café Heron (France)", "林 하늘 طير 🐦 (Japan)",
        "Outer Wind (USA)", "Outer Wind (USA) (Rev A)", "Outer Wind (USA) (Rev B)",
        "Flight Atlas (USA)", "Flight Atlas (USA) (Disc A)", "Flight Atlas (USA) (Disc B)",
    };
    for (unsigned i = 0; i < sizeof(covers) / sizeof(*covers); i++) add(covers[i]);
    qsort(data.titles, data.set.titles, sizeof(*data.titles), by_hash);
    struct match_index x;
    assert(match_open(&x, &data, sizeof(data)));
    const struct match_system system = { "SYN", { "Synthetic" }, false };
    static const struct { const char *query; int cover; } cases[] = {
        { "0143 - Blue Lantern (E)", 1 }, { "blue_lantern (u)", 0 },
        { "Fable Nest II", 2 }, { "Fable Nest 3", 3 }, { "Fable Nest 4", -1 },
        { "Wisp Marsh", -1 }, { "Cafe\xcc\x81 Heron (F)", 6 },
        { "林 하늘 طير 🐦 (J)", 7 },
        { "Outer Wind (U)", 8 }, { "Outer Wind (U) (Rev A)", 9 },
        { "Outer Wind (U) (Rev B)", 10 }, { "outer wind (u) (rev b)", 10 },
        { "Flight Atlas (U)", 11 }, { "Flight Atlas (U) (Disc A)", 12 },
        { "Flight Atlas (U) (Disc B)", 13 }, { "flight atlas (u) (disc b)", 13 },
    };
    unsigned correct = 0, wrong = 0, missed = 0;
    for (unsigned i = 0; i < sizeof(cases)/sizeof(*cases); i++) {
        struct match_answer a = match_game(&x, &system, cases[i].query, NULL, NULL);
        int want = cases[i].cover;
        if (!a.how) {
            if (want < 0) correct++; else missed++;
        } else if (want >= 0 && !strcmp(match_name(&x, a.picture), covers[want])) correct++;
        else wrong++;
    }
    match_close(&x);
    printf("truth labels: %u correct, %u wrong, %u missed\n", correct, wrong, missed);
    fflush(stdout);
    assert(correct == sizeof(cases)/sizeof(*cases) && !wrong && !missed);
}

int main(void)
{
    memcpy(data.header.magic, MATCH_MAGIC, 8);
    data.header.size = sizeof(data);
    data.header.sets = 1;
    data.header.set_at = offsetof(struct fixture, set);
    data.header.text_at = offsetof(struct fixture, text);
    data.set.title_at = offsetof(struct fixture, titles);

    /* Two words that share a list and still mean different things. */
    static int seen[SEEN];
    char name[SLOT], other[SLOT];
    for (int n = 1;; n++) {
        snprintf(name, SLOT, "reed%d", n);
        unsigned key = match_word_hash(name) % SEEN;
        if (seen[key]) {
            snprintf(other, SLOT, "reed%d", seen[key]);
            assert(match_word_hash(name) != match_word_hash(other));
            add(name);
            add(other);
            break;
        }
        seen[key] = n;
    }
    const char *many = "ba be bi bo bu ca ce ci co cu da de di do du fa fe fi fo fu ga ge gi go";
    add(many);
    add("林 하늘 طير 🐦");
    add("wisp marsh spring");
    add("wisp marsh autumn");
    add("wisp nest nest vale");
    add("wisp nest 5");
    for (int n = 0; data.set.titles < TITLES; n++) {
        char title[SLOT];
        snprintf(title, SLOT, "wing%u drift wing%u %s %d", pick(70), pick(70), pick(2) ? "dawn" : "dusk", n);
        add(title);
        if (!(n % 8) && data.set.titles < TITLES) {
            strcat(title, " (Japan)");
            add(title);
        }
    }
    qsort(data.titles, data.set.titles, sizeof(*data.titles), by_hash);
    assert(match_open(&scan, &data, sizeof(data)) && match_open(&fast, &data, sizeof(data)));
    scan.loose[0].searches = 8;  /* same fallback as after a failed allocation */
    for (int i = 0; i < 8; i++)
        assert(!compare("no such bird 91234"));
    assert(fast.loose[0].rows && !scan.loose[0].rows);
    for (int i = 0; i < (int)SEEN; i++)
        assert(match_frequency(fast.loose, i) == scan.loose->seen[i]);
    assert(compare(name) && compare(other) && compare(many) && compare("林 하늘 طير 🐦"));
    assert(compare("wisp nest nest") && !compare("wisp marsh") && !compare("wisp nest 6"));
    for (int i = 0; i < 4000; i++) {
        const char *s = data.text[pick(TITLES)] + 1;
        char query[SLOT + 32];
        switch (pick(6)) {
        case 0: snprintf(query, sizeof(query), "%s debris", s); break;
        case 1: snprintf(query, sizeof(query), "dusk %s", s); break;
        case 2: snprintf(query, sizeof(query), "wing%u drift %u", pick(70), pick(TITLES)); break;
        case 3: snprintf(query, sizeof(query), "%s 9", s); break;
        case 4: snprintf(query, sizeof(query), "wing%u drift wing%u", pick(70), pick(70)); break;
        default: snprintf(query, sizeof(query), "%s", s); break;
        }
        compare(query);
    }
    assert(matched > 500 && missed > 500);
    match_close(&fast);
    match_close(&scan);
    printf("ok - Compared %u likeness matches and %u misses with a full scan\n", matched, missed);
    truth_labels();
    return 0;
}
