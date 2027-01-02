/* Channel lists (M3U), favorites and stream variants.
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "tv.h"
#include "radio.h"
#include "../kit/bird-read.h"

#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef MADV_POPULATE_READ
#define MADV_POPULATE_READ 22
#endif
#define LIST_MAX (200u << 20)
#define CHANNELS_MAX 400000
#define GROUPS_MAX 4000

bool tv_web(const char *url)
{
    return !strncasecmp(url, "http://", 7) || !strncasecmp(url, "https://", 8);
}

const char *tv_copy(const struct tv_list *l, struct tv_text t, char *out, size_t size)
{
    size_t n = t.n < size ? t.n : size - 1;
    /* Not through half a letter. */
    if (n < t.n)
        while (n && ((unsigned char)l->text[t.at + n] & 0xc0) == 0x80)
            n--;
    memcpy(out, l->text + t.at, n);
    out[n] = 0;
    for (char *c = out; *c; c++)
        if ((unsigned char)*c < 0x20)
            *c = ' ';
    return out;
}

static struct tv_text piece(const struct tv_list *l, const char *from, const char *to)
{
    while (from < to && (*from == ' ' || *from == '\t'))
        from++;
    while (to > from && (to[-1] == ' ' || to[-1] == '\t' || to[-1] == '\r'))
        to--;
    size_t n = (size_t)(to - from);
    return (struct tv_text){ (uint32_t)(from - l->text), (uint16_t)(n > 0xffff ? 0xffff : n) };
}

static bool begins(const char *p, const char *end, const char *what)
{
    size_t n = strlen(what);
    return (size_t)(end - p) >= n && !strncasecmp(p, what, n);
}

/* The attributes of an #EXTINF or #EXTM3U line. Returns the comma before the name. */
static const char *attributes(const struct tv_list *l, const char *p, const char *end,
                              void (*each)(struct tv_list *, const char *, size_t, struct tv_text, void *),
                              struct tv_list *into, void *data)
{
    while (p < end) {
        if (*p == ',')
            return p;
        if (*p == ' ' || *p == '\t') {
            p++;
            continue;
        }
        const char *key = p;
        while (p < end && *p != '=' && *p != ' ' && *p != ',')
            p++;
        if (p >= end || *p != '=')
            continue;
        size_t n = (size_t)(p - key);
        const char *from = ++p, *to;
        if (p < end && *p == '"') {
            from = ++p;
            to = memchr(p, '"', (size_t)(end - p));
            if (!to)
                return NULL;
            p = to + 1;
        } else {
            while (p < end && *p != ' ' && *p != ',')
                p++;
            to = p;
        }
        each(into, key, n, piece(l, from, to), data);
    }
    return NULL;
}

static bool is(const char *key, size_t n, const char *name)
{
    return n == strlen(name) && !strncasecmp(key, name, n);
}

struct pending { struct tv_channel c; struct tv_text group, tvg_name; bool named; };

static void channel_attribute(struct tv_list *l, const char *key, size_t n, struct tv_text v, void *data)
{
    struct pending *p = data;
    (void)l;
    if (is(key, n, "tvg-id"))
        p->c.id = v;
    else if (is(key, n, "group-title"))
        p->group = v;
    else if (is(key, n, "tvg-name"))
        p->tvg_name = v;
    else if (is(key, n, "http-user-agent") || is(key, n, "user-agent"))
        p->c.agent = v;
    else if (is(key, n, "http-referrer"))
        p->c.referrer = v;
}

static void head_attribute(struct tv_list *l, const char *key, size_t n, struct tv_text v, void *data)
{
    (void)data;
    if (!*l->guide && (is(key, n, "url-tvg") || is(key, n, "x-tvg-url"))) {
        char url[TV_URL];
        tv_copy(l, v, url, sizeof(url));
        url[strcspn(url, ", ")] = 0; /* some name several: the first */
        if (tv_web(url))
            strcpy(l->guide, url);
    }
}

/* Groups are few and repeat in runs, so the last one is tried first. */
static int group_of(struct tv_list *l, struct tv_text name, int last)
{
    if (!name.n)
        return 0;
    for (int i = 0; i <= l->groups; i++) {
        int g = i ? i : last;
        if (g && l->group[g].name.n == name.n && !memcmp(l->text + l->group[g].name.at, l->text + name.at, name.n))
            return g;
    }
    if (l->groups + 1 >= GROUPS_MAX)
        return 0;
    if (l->groups + 2 > l->group_room) {
        int room = l->group_room ? l->group_room * 2 : 32;
        struct tv_group *more = realloc(l->group, (size_t)room * sizeof(*more));
        if (!more)
            return 0;
        if (!l->group_room)
            memset(more, 0, sizeof(*more));
        l->group = more;
        l->group_room = room;
    }
    l->group[++l->groups] = (struct tv_group){ name, 0 };
    return l->groups;
}

static bool add(struct tv_list *l, const struct tv_channel *c)
{
    if (l->channels >= CHANNELS_MAX)
        return false;
    if (l->channels == l->room) {
        /* A saved favorite or last channel rarely needs a whole page of
         * slots. Even the shortest address occupies seven bytes. */
        int first = l->size < 256 * 7 ? (int)(l->size / 7) + 1 : 256;
        int room = l->room ? l->room * 2 : first;
        struct tv_channel *more = realloc(l->channel, (size_t)room * sizeof(*more));
        if (!more)
            return false;
        l->channel = more;
        l->room = room;
    }
    l->channel[l->channels++] = *c;
    return true;
}

bool tv_list_parse(struct tv_list *l, const char *text, size_t size)
{
    memset(l, 0, sizeof(*l));
    l->text = text;
    l->size = size;
    const char *p = text, *stop = text + size;
    if (size >= 3 && !memcmp(p, "\xef\xbb\xbf", 3))
        p += 3;
    struct pending next = { 0 };
    int last = 0;
    while (p < stop) {
        const char *end = memchr(p, '\n', (size_t)(stop - p));
        if (!end)
            end = stop;
        const char *line = p;
        p = end + 1;
        while (line < end && (*line == ' ' || *line == '\t'))
            line++;
        while (end > line && (end[-1] == '\r' || end[-1] == ' '))
            end--;
        if (line == end)
            continue;
        if (*line == '#') {
            if (begins(line, end, "#EXTINF:")) {
                memset(&next, 0, sizeof(next));
                const char *a = line + 8;
                while (a < end && *a != ' ' && *a != ',')
                    a++;
                const char *comma = attributes(l, a, end, channel_attribute, l, &next);
                if (comma)
                    next.c.name = piece(l, comma + 1, end);
                next.named = true;
            } else if (begins(line, end, "#EXTGRP:")) {
                next.group = piece(l, line + 8, end);
            } else if (begins(line, end, "#EXTVLCOPT:http-user-agent=")) {
                next.c.agent = piece(l, line + 27, end);
            } else if (begins(line, end, "#EXTVLCOPT:http-referrer=")) {
                next.c.referrer = piece(l, line + 25, end);
            } else if (begins(line, end, "#EXTM3U")) {
                attributes(l, line + 7, end, head_attribute, l, NULL);
            } else if (begins(line, end, "#EXT-X-")) {
                l->stream = true;
                l->channels = 0;
                return true;
            }
            continue;
        }
        if (!begins(line, end, "http://") && !begins(line, end, "https://")) {
            memset(&next, 0, sizeof(next));
            continue; /* never a file of the handheld, or a protocol we don't know */
        }
        /* Kodi's way: address|User-Agent=...&Referer=... */
        const char *bar = memchr(line, '|', (size_t)(end - line)), *to = bar ? bar : end;
        for (const char *o = bar ? bar + 1 : end; o < end;) {
            const char *amp = memchr(o, '&', (size_t)(end - o));
            if (!amp)
                amp = end;
            if (begins(o, amp, "User-Agent="))
                next.c.agent = piece(l, o + 11, amp);
            else if (begins(o, amp, "Referer="))
                next.c.referrer = piece(l, o + 8, amp);
            o = amp + 1;
        }
        if (to - line < TV_URL) {
            next.c.url = piece(l, line, to);
            if (!next.c.name.n)
                next.c.name = next.tvg_name;
            if (!next.c.name.n) {
                const char *slash = to;
                while (slash > line && slash[-1] != '/')
                    slash--;
                const char *query = memchr(slash, '?', (size_t)(to - slash));
                next.c.name = piece(l, slash, query ? query : to);
            }
            int g = group_of(l, next.group, last);
            next.c.group = (uint16_t)g;
            if (!add(l, &next.c))
                break;
            if (g) {
                l->group[g].channels++;
                last = g;
            }
        }
        memset(&next, 0, sizeof(next));
    }
    return l->channels > 0;
}

static bool read_list(struct tv_list *l, const char *path, bool probe)
{
    struct stat st;
    memset(l, 0, sizeof(*l));
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0 ||
        (!probe && st.st_size > LIST_MAX)) {
        if (fd >= 0)
            close(fd);
        return false;
    }
    /* The old 64 KiB probe treated a full buffer as a list. The size alone
     * gives the same answer, even for a file too big to open. */
    if (probe && st.st_size >= 65536) {
        close(fd);
        return true;
    }
    /* A copy would cost the list's size again. Updates replace the file by name,
     * so what is mapped never changes under us. */
    void *map = mmap(NULL, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (map == MAP_FAILED)
        return false;
    /* All of it now, in one call: it is about to be read to the end anyway. A part that the
     * card can't read is an error here and would be a signal later. */
    if (madvise(map, (size_t)st.st_size, MADV_POPULATE_READ) && errno != EINVAL) {
        munmap(map, (size_t)st.st_size);
        return false;
    }
    bool ok = tv_list_parse(l, map, (size_t)st.st_size);
    l->mapped = true;
    if (probe) {
        bool many = ok && l->channels > 1;
        tv_list_close(l);
        return many;
    }
    if (!ok && !l->stream)
        tv_list_close(l);
    return ok || l->stream;
}

bool tv_list_open(struct tv_list *l, const char *path)
{
    return read_list(l, path, false);
}

void tv_list_close(struct tv_list *l)
{
    if (l->mapped)
        munmap((void *)l->text, l->size);
    else if (l->owned)
        free((void *)l->text);
    free(l->channel);
    free(l->group);
    memset(l, 0, sizeof(*l));
}

bool tv_url(const struct tv_list *l, const struct tv_channel *c, char *out, size_t size)
{
    size_t n = 0;
    for (int i = 0; i < c->url.n; i++) {
        unsigned char b = (unsigned char)l->text[c->url.at + i];
        if (n + 4 >= size)
            return false;
        if (b == ' ')
            n += (size_t)snprintf(out + n, 4, "%%20");
        else if (b < 0x20)
            return false;
        else
            out[n++] = (char)b;
    }
    out[n] = 0;
    return tv_web(out);
}

bool tv_match(const struct tv_list *l, const struct tv_channel *c, const char *word)
{
    size_t w = strlen(word);
    const char *name = l->text + c->name.at;
    for (size_t i = 0; w && i + w <= c->name.n; i++)
        if (!strncasecmp(name + i, word, w))
            return true;
    return false;
}

bool tv_is_file(const char *url)
{
    static const char *const ends[] = { ".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".mp3" };
    size_t n = strcspn(url, "?#");
    for (size_t i = 0; i < sizeof(ends) / sizeof(*ends); i++) {
        size_t e = strlen(ends[i]);
        if (n > e && !strncasecmp(url + n - e, ends[i], e))
            return true;
    }
    return false;
}

bool tv_link_read(const char *path, char *out, size_t size)
{
    char line[TV_URL];
    FILE *f = bird_read(path);
    bool found = false;
    for (int i = 0; f && !found && i < 20 && fgets(line, sizeof(line), f); i++) {
        char *s = line;
        if (!strncmp(s, "\xef\xbb\xbf", 3))
            s += 3;
        if (!strncasecmp(s, "URL=", 4)) /* a Windows shortcut */
            s += 4;
        s[strcspn(s, "\r\n \t")] = 0;
        if (tv_web(s) && strlen(s) < size) {
            strcpy(out, s);
            found = true;
        }
    }
    if (f)
        fclose(f);
    return found;
}

bool tv_is_list(const char *path)
{
    struct tv_list l;
    return read_list(&l, path, true);
}

/* One value of a line: quotes and control characters would end it early. */
static void put(FILE *f, const struct tv_list *l, struct tv_text t)
{
    for (int i = 0; i < t.n; i++) {
        unsigned char b = (unsigned char)l->text[t.at + i];
        fputc(b < 0x20 || b == '"' ? ' ' : b, f);
    }
}

bool tv_channel_write(const char *path, const struct tv_list *l, const struct tv_channel *c)
{
    char url[TV_URL], tmp[1100], dir[1100];
    if (!tv_url(l, c, url, sizeof(url)) || (size_t)snprintf(tmp, sizeof(tmp), "%s.new", path) >= sizeof(tmp))
        return false;
    FILE *f = fopen(tmp, "we");
    if (!f)
        return false;
    fputs("#EXTM3U\n#EXTINF:-1", f);
    if (c->id.n) {
        fputs(" tvg-id=\"", f);
        put(f, l, c->id);
        fputc('"', f);
    }
    fputc(',', f);
    put(f, l, c->name);
    fputc('\n', f);
    if (c->agent.n) {
        fputs("#EXTVLCOPT:http-user-agent=", f);
        put(f, l, c->agent);
        fputc('\n', f);
    }
    if (c->referrer.n) {
        fputs("#EXTVLCOPT:http-referrer=", f);
        put(f, l, c->referrer);
        fputc('\n', f);
    }
    fprintf(f, "%s\n", url);
    bool ok = !fflush(f) && !ferror(f) && !fsync(fileno(f));
    ok = !fclose(f) && ok;
    if (ok)
        ok = !rename(tmp, path);
    if (!ok) {
        unlink(tmp);
        return false;
    }
    snprintf(dir, sizeof(dir), "%s", path);
    char *slash = strrchr(dir, '/');
    if (slash) {
        *slash = 0;
        int fd = open(dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        if (fd >= 0) {
            (void)!fsync(fd);
            close(fd);
        }
    }
    return true;
}

/* The file a channel is, or would be, kept in. A taken name gets a number. */
static bool favorite_path(const char *dir, const struct tv_list *l, const struct tv_channel *c,
                          char *out, size_t size, bool *exists)
{
    char title[256], name[80], url[TV_URL], other[TV_URL];
    tv_copy(l, c->name, title, sizeof(title));
    if (!radio_file_name(title, name, sizeof(name)) || !tv_url(l, c, url, sizeof(url)))
        return false;
    name[strlen(name) - 4] = 0;
    for (int i = 1; i < 10; i++) {
        int n = i == 1 ? snprintf(out, size, "%s/%s.m3u", dir, name)
                       : snprintf(out, size, "%s/%s (%d).m3u", dir, name, i);
        if (n < 0 || (size_t)n >= size)
            return false;
        if (access(out, F_OK)) {
            *exists = false;
            return errno == ENOENT;
        }
        struct tv_list old;
        if (!tv_is_list(out) && tv_list_open(&old, out)) {
            bool same = old.channels == 1 && tv_url(&old, &old.channel[0], other, sizeof(other)) && !strcmp(other, url);
            tv_list_close(&old);
            if (same) {
                *exists = true;
                return true;
            }
        }
    }
    return false;
}

bool tv_is_favorite(const char *dir, const struct tv_list *l, const struct tv_channel *c)
{
    char path[1024];
    bool exists;
    return favorite_path(dir, l, c, path, sizeof(path), &exists) && exists;
}

bool tv_favorite(const char *dir, const struct tv_list *l, const struct tv_channel *c, bool keep)
{
    char path[1024];
    bool exists;
    if (keep && mkdir(dir, 0755) && errno != EEXIST)
        return false;
    if (!favorite_path(dir, l, c, path, sizeof(path), &exists) || exists == keep)
        return false;
    return keep ? tv_channel_write(path, l, c) : !unlink(path);
}

bool tv_resolve(const char *base, const char *rel, char *out, size_t size)
{
    int n;
    const char *host = strstr(base, "://");
    if (!host)
        return false;
    host += 3;
    if (tv_web(rel))
        n = snprintf(out, size, "%s", rel);
    else if (strstr(rel, "://"))
        return false;
    else if (rel[0] == '/' && rel[1] == '/')
        n = snprintf(out, size, "%.*s%s", (int)(host - base - 2), base, rel);
    else {
        size_t path = strcspn(base, "?#");
        const char *root = memchr(host, '/', path - (size_t)(host - base));
        size_t keep;
        if (rel[0] == '/')
            keep = root ? (size_t)(root - base) : path;
        else {
            keep = path;
            while (keep > (size_t)(host - base) && base[keep - 1] != '/')
                keep--;
            if (!root)
                keep = path;
        }
        n = snprintf(out, size, "%.*s%s%s", (int)keep, base, rel[0] != '/' && !root ? "/" : "", rel);
    }
    return n > 0 && (size_t)n < size;
}

/* The picture is 720 x 405 on this panel: a variant at least that wide fills it,
 * and anything bigger only costs time, decoding and battery. Above 4 Mbit/s the
 * processor, which decodes, would drop pictures. */
int tv_variant(const char *master, const char *base, bool best, char *out, size_t size)
{
    if (!strstr(master, "#EXT-X-STREAM-INF:"))
        return 0;
    /* Sound in its own playlist would be lost with the variant alone. */
    for (const char *m = master; (m = strstr(m, "#EXT-X-MEDIA:")); m += 13) {
        const char *end = strchr(m, '\n');
        size_t n = end ? (size_t)(end - m) : strlen(m);
        if (memmem(m, n, "TYPE=AUDIO", 10) && memmem(m, n, "URI=", 4))
            return -1;
    }
    char chosen[TV_URL] = "";
    long chosen_score = -1;
    for (const char *s = master; (s = strstr(s, "#EXT-X-STREAM-INF:")); s += 18) {
        const char *end = strchr(s, '\n');
        if (!end)
            break;
        long bandwidth = 0, width = 0;
        bool hevc = false;
        for (const char *a = s + 18; a < end;) {
            if (!strncmp(a, "BANDWIDTH=", 10))
                bandwidth = atol(a + 10);
            else if (!strncmp(a, "RESOLUTION=", 11))
                width = atol(a + 11);
            else if (!strncmp(a, "CODECS=", 7)) {
                const char *q = memchr(a + 8, '"', (size_t)(end - a - 8 > 0 ? end - a - 8 : 0));
                if (q)
                    hevc = memmem(a, (size_t)(q - a), "hvc1", 4) || memmem(a, (size_t)(q - a), "hev1", 4);
            }
            /* The next attribute: a comma outside quotes. */
            bool quoted = false;
            while (a < end && (quoted || *a != ','))
                quoted ^= *a++ == '"';
            a++;
        }
        const char *line = end + 1;
        while (*line == '#' && (end = strchr(line, '\n')))
            line = end + 1;
        size_t n = strcspn(line, "\r\n");
        char rel[TV_URL];
        if (!n || n >= sizeof(rel) || *line == '#')
            continue;
        memcpy(rel, line, n);
        rel[n] = 0;
        /* Higher is better. A picture beats none, H.264 beats HEVC, what the
         * processor keeps up with beats what it doesn't. */
        long kind = (width ? 8 : 0) + (!hevc ? 4 : 0) + (best || bandwidth <= 4000000 ? 2 : 0);
        long within;
        if (best)
            within = bandwidth / 1000;
        else if (width >= 720)
            within = 2000000 - width * 100 - (bandwidth <= 4000000 ? -bandwidth / 100000 : 50);
        else
            within = width * 100 + bandwidth / 100000;
        long score = kind * 10000000 + within;
        char full[TV_URL];
        if (score > chosen_score && tv_resolve(base, rel, full, sizeof(full)) && tv_web(full)) {
            chosen_score = score;
            strcpy(chosen, full);
        }
    }
    if (chosen_score < 0 || strlen(chosen) >= size)
        return -1;
    strcpy(out, chosen);
    return 1;
}
