/* TV's parts without a screen, for tests. SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "tv.h"

#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static const char *slurp(const char *path)
{
    static char text[1 << 20];
    FILE *f = fopen(path, "re");
    size_t n = f ? fread(text, 1, sizeof(text) - 1, f) : 0;
    if (f)
        fclose(f);
    text[n] = 0;
    return text;
}

int main(int argc, char **argv)
{
    struct tv_list l;
    char a[TV_URL], b[256], c[300], d[TV_URL], e[96];
    if (argc == 3 && !strcmp(argv[1], "is-list")) {
        printf("%d\n", tv_is_list(argv[2]));
        return 0;
    }
    if (argc > 2 && !strcmp(argv[1], "list")) {
        if (!tv_list_open(&l, argv[2]))
            return 1;
        if (l.stream) {
            puts("stream");
            return 0;
        }
        printf("guide=%s channels=%d groups=%d\n", l.guide, l.channels, l.groups);
        for (int i = 0; i < l.channels && argc == 3; i++) {
            struct tv_channel *ch = &l.channel[i];
            printf("%s|%s|%s|%s|%s|%s\n", tv_copy(&l, ch->name, b, sizeof(b)), tv_url(&l, ch, a, sizeof(a)) ? a : "-",
                   ch->group ? tv_copy(&l, l.group[ch->group].name, e, sizeof(e)) : "", tv_copy(&l, ch->id, c, 100),
                   tv_copy(&l, ch->agent, c + 100, 100), tv_copy(&l, ch->referrer, d, sizeof(d)));
        }
        return 0;
    }
    if (argc > 3 && !strcmp(argv[1], "variant")) { /* master base [best] */
        int r = tv_variant(slurp(argv[2]), argv[3], argc > 4, a, sizeof(a));
        printf("%d %s\n", r, r == 1 ? a : "");
        return 0;
    }
    if (argc == 4 && !strcmp(argv[1], "resolve")) {
        puts(tv_resolve(argv[2], argv[3], a, sizeof(a)) ? a : "-");
        return 0;
    }
    if (argc == 5 && (!strcmp(argv[1], "keep") || !strcmp(argv[1], "drop"))) { /* list dir row */
        if (!tv_list_open(&l, argv[2]))
            return 1;
        struct tv_channel *ch = &l.channel[atoi(argv[4])];
        tv_favorite(argv[3], &l, ch, *argv[1] == 'k');
        printf("%d\n", tv_is_favorite(argv[3], &l, ch));
        return 0;
    }
    if (argc == 5 && !strcmp(argv[1], "guide")) { /* list xml out; the hour is BIRD_NOW */
        if (!tv_list_open(&l, argv[2]))
            return 1;
        struct tv_ids *ids = tv_ids(&l);
        int in = open(argv[3], O_RDONLY);
        FILE *out = fopen(argv[4], "w");
        printf("%ld\n", tv_guide_filter(in, ids, (time_t)atoll(getenv("BIRD_NOW")), out));
        return fclose(out) != 0;
    }
    if (argc == 4 && !strcmp(argv[1], "at")) { /* guide id */
        struct tv_guide *g = tv_guide_open(argv[2]);
        const char *on, *next;
        tv_guide_at(g, argv[3], (time_t)atoll(getenv("BIRD_NOW")), &on, &next);
        printf("%s|%s\n", on, next);
        return 0;
    }
    return 2;
}
