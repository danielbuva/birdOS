/* The program guide (XMLTV). SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "tv.h"

#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define BEHIND (3 * 3600)
#define AHEAD (30 * 3600)
#define ENTRIES_MAX 100000
#define TITLE 90

struct tv_ids { char **slot; uint32_t mask; };

static uint32_t hash(const char *s, size_t n)
{
    uint32_t h = 2166136261u;
    while (n--)
        h = (h ^ (unsigned char)*s++) * 16777619u;
    return h;
}

static char **seek(const struct tv_ids *ids, const char *id, size_t n)
{
    uint32_t i = hash(id, n) & ids->mask;
    while (ids->slot[i] && (strlen(ids->slot[i]) != n || memcmp(ids->slot[i], id, n)))
        i = (i + 1) & ids->mask;
    return &ids->slot[i];
}

struct tv_ids *tv_ids(const struct tv_list *l)
{
    struct tv_ids *ids = calloc(1, sizeof(*ids));
    uint32_t size = 1024;
    while (size < 2u * (uint32_t)l->channels && size < 1u << 20)
        size <<= 1;
    if (!ids || !(ids->slot = calloc(size, sizeof(*ids->slot)))) {
        free(ids);
        return NULL;
    }
    ids->mask = size - 1;
    uint32_t used = 0;
    for (int i = 0; i < l->channels && used < size / 2; i++) {
        struct tv_text t = l->channel[i].id;
        if (!t.n || t.n > 120)
            continue;
        char **at = seek(ids, l->text + t.at, t.n);
        if (!*at && (*at = strndup(l->text + t.at, t.n)))
            used++;
    }
    return ids;
}

void tv_ids_free(struct tv_ids *ids)
{
    if (!ids)
        return;
    for (uint32_t i = 0; i <= ids->mask; i++)
        free(ids->slot[i]);
    free(ids->slot);
    free(ids);
}

/* name="value" inside a tag. The value is not terminated. */
static const char *attribute(const char *tag, const char *end, const char *name, size_t *n)
{
    size_t k = strlen(name);
    for (const char *p = tag; (p = memmem(p, (size_t)(end - p), name, k)); p += k) {
        if (p[-1] != ' ' || p + k + 1 >= end || p[k] != '=' || (p[k + 1] != '"' && p[k + 1] != '\''))
            continue;
        const char *from = p + k + 2, *to = memchr(from, p[k + 1], (size_t)(end - from));
        if (!to)
            return NULL;
        *n = (size_t)(to - from);
        return from;
    }
    return NULL;
}

/* 20261225190000 +0100 */
static time_t when(const char *s, size_t n)
{
    struct tm t = { 0 };
    int d[14];
    if (n < 12)
        return 0;
    for (size_t i = 0; i < 14; i++) {
        d[i] = i < n && s[i] >= '0' && s[i] <= '9' ? s[i] - '0' : i >= 12 ? 0 : -100000;
        if (d[i] < 0)
            return 0;
    }
    t.tm_year = d[0] * 1000 + d[1] * 100 + d[2] * 10 + d[3] - 1900;
    t.tm_mon = d[4] * 10 + d[5] - 1;
    t.tm_mday = d[6] * 10 + d[7];
    t.tm_hour = d[8] * 10 + d[9];
    t.tm_min = d[10] * 10 + d[11];
    t.tm_sec = d[12] * 10 + d[13];
    time_t at = timegm(&t);
    const char *z = memchr(s, ' ', n);
    if (z && s + n - z >= 6 && (z[1] == '+' || z[1] == '-')) {
        long off = ((z[2] - '0') * 10 + (z[3] - '0')) * 3600 + ((z[4] - '0') * 10 + (z[5] - '0')) * 60;
        at -= z[1] == '+' ? off : -off;
    }
    return at;
}

static void title_copy(const char *s, const char *end, char *out)
{
    static const struct { const char *name; char c; } entity[] = {
        { "&amp;", '&' }, { "&lt;", '<' }, { "&gt;", '>' }, { "&quot;", '"' }, { "&apos;", '\'' }, { "&#39;", '\'' },
    };
    size_t n = 0;
    if (end - s > 9 && !memcmp(s, "<![CDATA[", 9)) {
        s += 9;
        const char *close = memmem(s, (size_t)(end - s), "]]>", 3);
        if (close)
            end = close;
    }
    while (s < end && n < TITLE) {
        unsigned char c = (unsigned char)*s;
        if (c == '&') {
            size_t i = 0;
            for (; i < sizeof(entity) / sizeof(*entity); i++) {
                size_t k = strlen(entity[i].name);
                if ((size_t)(end - s) >= k && !memcmp(s, entity[i].name, k)) {
                    c = (unsigned char)entity[i].c;
                    s += k - 1;
                    break;
                }
            }
        }
        out[n++] = c < 0x20 ? ' ' : (char)c;
        s++;
    }
    while (n && ((unsigned char)out[n - 1] & 0xc0) == 0x80 && n == TITLE)
        n--;
    out[n] = 0;
}

static bool programme(const char *p, const char *end, const struct tv_ids *ids, time_t now, FILE *out)
{
    const char *open = memchr(p, '>', (size_t)(end - p));
    size_t idn = 0, a = 0, b = 0;
    if (!open)
        return false;
    const char *id = attribute(p, open, "channel", &idn), *start = attribute(p, open, "start", &a),
               *stop = attribute(p, open, "stop", &b);
    if (!id || !start || !stop || !idn || idn > 120 || !*seek(ids, id, idn))
        return false;
    time_t from = when(start, a), to = when(stop, b);
    if (!from || to <= now - BEHIND || from >= now + AHEAD)
        return false;
    const char *t = memmem(open, (size_t)(end - open), "<title", 6);
    if (!t || !(t = memchr(t, '>', (size_t)(end - t))))
        return false;
    const char *close = memmem(t, (size_t)(end - t), "</title>", 8);
    if (!close)
        return false;
    char title[TITLE + 1];
    title_copy(t + 1, close, title);
    return fprintf(out, "%.*s\t%lld\t%lld\t%s\n", (int)idn, id, (long long)from, (long long)to, title) > 0;
}

long tv_guide_filter(int in, const struct tv_ids *ids, time_t now, FILE *out)
{
    static char buffer[1 << 17];
    size_t used = 0;
    long kept = 0;
    bool first = true;
    for (;;) {
        ssize_t n = read(in, buffer + used, sizeof(buffer) - used);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            break;
        used += (size_t)n;
        if (first && used >= 2) {
            first = false;
            if ((unsigned char)buffer[0] == 0x1f && (unsigned char)buffer[1] == 0x8b)
                return -1;
        }
        char *p = buffer, *end = buffer + used;
        while (kept < ENTRIES_MAX) {
            char *start = memmem(p, (size_t)(end - p), "<programme", 10);
            if (!start) {
                /* Keep what may be the beginning of the word. */
                if (end - p > 9)
                    p = end - 9;
                break;
            }
            char *stop = memmem(start, (size_t)(end - start), "</programme>", 12);
            if (!stop) {
                p = start;
                break;
            }
            kept += programme(start, stop, ids, now, out);
            p = stop + 12;
        }
        used = (size_t)(end - p);
        memmove(buffer, p, used);
        if (used == sizeof(buffer))
            used = 0; /* one program bigger than the buffer: leave it */
    }
    return kept;
}

struct entry { const char *id, *title; int64_t from, to; };
struct tv_guide { char *text; struct entry *entry; int count; };

static int in_order(const void *a, const void *b)
{
    const struct entry *x = a, *y = b;
    int c = strcmp(x->id, y->id);
    return c ? c : (x->from > y->from) - (x->from < y->from);
}

struct tv_guide *tv_guide_open(const char *path)
{
    struct stat st;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0 || st.st_size > 32 << 20) {
        if (fd >= 0)
            close(fd);
        return NULL;
    }
    struct tv_guide *g = calloc(1, sizeof(*g));
    if (g)
        g->text = malloc((size_t)st.st_size + 1);
    if (!g || !g->text || read(fd, g->text, (size_t)st.st_size) != st.st_size) {
        close(fd);
        tv_guide_close(g);
        return NULL;
    }
    close(fd);
    g->text[st.st_size] = 0;
    /* A block that never reached the card reads as zeros. The lines after it still count. */
    for (char *p = g->text, *end = p + st.st_size; (p = memchr(p, 0, (size_t)(end - p))); )
        *p++ = '\n';
    int lines = 0;
    for (const char *p = g->text; (p = strchr(p, '\n')); p++)
        lines++;
    g->entry = calloc((size_t)lines + 1, sizeof(*g->entry));
    for (char *p = g->text, *end; g->entry && (end = strchr(p, '\n')); p = end + 1) {
        *end = 0;
        char *a = strchr(p, '\t'), *b = a ? strchr(a + 1, '\t') : NULL, *c = b ? strchr(b + 1, '\t') : NULL;
        if (!c)
            continue;
        *a = 0;
        g->entry[g->count++] = (struct entry){ p, c + 1, atoll(a + 1), atoll(b + 1) };
    }
    if (g->entry)
        qsort(g->entry, (size_t)g->count, sizeof(*g->entry), in_order);
    return g;
}

void tv_guide_close(struct tv_guide *g)
{
    if (!g)
        return;
    free(g->entry);
    free(g->text);
    free(g);
}

void tv_guide_at(const struct tv_guide *g, const char *id, time_t now, const char **on, const char **next)
{
    *on = *next = "";
    if (!g || !*id)
        return;
    int low = 0, high = g->count;
    while (low < high) {
        int mid = (low + high) / 2;
        if (strcmp(g->entry[mid].id, id) < 0)
            low = mid + 1;
        else
            high = mid;
    }
    for (int i = low; i < g->count && !strcmp(g->entry[i].id, id); i++) {
        if (g->entry[i].to <= now)
            continue;
        if (g->entry[i].from <= now && !**on)
            *on = g->entry[i].title;
        else if (g->entry[i].from > now) {
            *next = g->entry[i].title;
            break;
        }
    }
}
