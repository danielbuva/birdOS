/* Radio Browser requests, its CSV answers, station files and downloads.
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "radio.h"
#include "../kit/bird-read.h"

#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define AGENT "birdOS-radio/1"
#define LIST_LIMIT "200"

static bool encode(const char *in, char *out, size_t size)
{
    static const char hex[] = "0123456789ABCDEF";
    size_t n = 0;
    for (; *in; in++) {
        unsigned char c = (unsigned char)*in;
        if (isalnum(c) || c == '-' || c == '_' || c == '.' || c == '~') {
            if (n + 1 >= size)
                return false;
            out[n++] = (char)c;
        } else {
            if (n + 3 >= size)
                return false;
            out[n++] = '%';
            out[n++] = hex[c >> 4];
            out[n++] = hex[c & 15];
        }
    }
    out[n] = 0;
    return true;
}

bool radio_query_path(enum radio_query q, const char *arg, char *out, size_t size)
{
    char a[256] = "";
    if (arg && !encode(arg, a, sizeof(a)))
        return false;
    const char *tail = "hidebroken=true&order=clickcount&reverse=true&limit=" LIST_LIMIT;
    int n;
    switch (q) {
    case RADIO_COUNTRIES:
        n = snprintf(out, size, "/csv/countries?order=stationcount&reverse=true&hidebroken=true");
        break;
    case RADIO_STYLES:
        n = snprintf(out, size, "/csv/tags?order=stationcount&reverse=true&hidebroken=true&limit=60");
        break;
    case RADIO_BY_COUNTRY:
        n = snprintf(out, size, "/csv/stations/search?countrycode=%s&%s", a, tail);
        break;
    case RADIO_BY_STYLE:
        n = snprintf(out, size, "/csv/stations/search?tag=%s&tagExact=true&%s", a, tail);
        break;
    case RADIO_BY_NAME:
        n = snprintf(out, size, "/csv/stations/search?name=%s&%s", a, tail);
        break;
    default:
        return false;
    }
    return n > 0 && (size_t)n < size && (q < RADIO_BY_COUNTRY || *a);
}

/* One CSV field into out, cut to fit. Returns false at the end of input.
 * *end is set when the field was the last of its row. */
static bool field(const char **p, const char *stop, char *out, size_t size, bool *end)
{
    const char *s = *p;
    size_t n = 0;
    bool quoted = false;
    if (s >= stop)
        return false;
    if (*s == '"') {
        quoted = true;
        s++;
    }
    for (; s < stop; s++) {
        if (quoted && *s == '"') {
            if (s + 1 < stop && s[1] == '"')
                s++;
            else {
                quoted = false;
                continue;
            }
        } else if (!quoted && (*s == ',' || *s == '\n'))
            break;
        /* Names are untrusted: no control characters reach a screen or file. */
        if (n + 1 < size && (unsigned char)*s >= 0x20 && *s != 0x7f)
            out[n++] = *s;
        else if (n + 1 >= size) {
            /* Do not keep half a UTF-8 character. */
            if (((unsigned char)*s & 0xc0) == 0x80) {
                while (n && ((unsigned char)out[n - 1] & 0xc0) == 0x80)
                    n--;
                if (n && ((unsigned char)out[n - 1] & 0xc0) == 0xc0)
                    n--;
            }
            size = n + 1;
        }
    }
    out[n] = 0;
    *end = s >= stop || *s == '\n';
    *p = s < stop ? s + 1 : s;
    return true;
}

#define COLUMNS 64

/* Maps the header row's names to the wanted ones. */
static int header(const char **p, const char *stop, const char *const want[], int wanted, int map[COLUMNS])
{
    char name[32];
    bool end = false;
    int cols = 0;
    while (!end && field(p, stop, name, sizeof(name), &end)) {
        if (cols < COLUMNS) {
            map[cols] = -1;
            for (int i = 0; i < wanted; i++)
                if (!strcmp(name, want[i]))
                    map[cols] = i;
            cols++;
        }
    }
    return cols;
}

/* Reads one row into the wanted buffers. */
static bool row(const char **p, const char *stop, int cols, const int map[COLUMNS],
                char *const buf[], const size_t size[], int wanted)
{
    char skip[2];
    bool end = false;
    for (int i = 0; i < wanted; i++)
        buf[i][0] = 0;
    if (*p >= stop)
        return false;
    for (int c = 0; !end; c++) {
        int w = c < cols ? map[c] : -1;
        if (!field(p, stop, w < 0 ? skip : buf[w], w < 0 ? sizeof(skip) : size[w], &end))
            break;
    }
    return true;
}

static bool web_url(const char *u)
{
    if (strncmp(u, "http://", 7) && strncmp(u, "https://", 8))
        return false;
    for (; *u; u++)
        if ((unsigned char)*u <= 0x20)
            return false;
    return true;
}

static void trim(char *s)
{
    size_t n = strlen(s), a = 0;
    while (n && s[n - 1] == ' ')
        s[--n] = 0;
    while (s[a] == ' ')
        a++;
    memmove(s, s + a, n - a + 1);
}

int radio_parse_stations(const char *csv, size_t len, struct station *out, int max)
{
    static const char *const want[] = { "stationuuid", "name", "url_resolved", "url",
                                        "countrycode", "tags", "codec", "bitrate" };
    const char *p = csv, *stop = csv + len;
    int map[COLUMNS], cols = header(&p, stop, want, 8, map), count = 0;
    while (count < max) {
        struct station *s = &out[count];
        char url[sizeof(s->url)], resolved[sizeof(s->url)], rate[16];
        char *const buf[] = { s->uuid, s->name, resolved, url, s->country, s->tags, s->codec, rate };
        const size_t size[] = { sizeof(s->uuid), sizeof(s->name), sizeof(resolved), sizeof(url),
                                sizeof(s->country), sizeof(s->tags), sizeof(s->codec), sizeof(rate) };
        if (!row(&p, stop, cols, map, buf, size, 8))
            break;
        trim(s->name);
        const char *use = web_url(resolved) ? resolved : url;
        /* A cut address would play something else or nothing. */
        if (!*s->name || !web_url(use) || strlen(use) >= sizeof(s->url) - 1)
            continue;
        strcpy(s->url, use);
        s->bitrate = atoi(rate);
        count++;
    }
    return count;
}

int radio_parse_choices(enum radio_query q, const char *csv, size_t len, struct choice *out, int max)
{
    static const char *const want[] = { "name", "iso_3166_1", "stationcount" };
    const char *p = csv, *stop = csv + len;
    int map[COLUMNS], cols = header(&p, stop, want, 3, map), count = 0;
    while (count < max) {
        struct choice *c = &out[count];
        char code[8], stations[16];
        char *const buf[] = { c->name, code, stations };
        const size_t size[] = { sizeof(c->name), sizeof(code), sizeof(stations) };
        if (!row(&p, stop, cols, map, buf, size, 3))
            break;
        trim(c->name);
        c->stations = atoi(stations);
        const char *key = q == RADIO_COUNTRIES ? code : c->name;
        if (!*c->name || !*key || c->stations <= 0)
            continue;
        snprintf(c->key, sizeof(c->key), "%s", key);
        count++;
    }
    return count;
}

bool radio_file_name(const char *station, char *out, size_t size)
{
    size_t n = 0, limit = size < 72 ? size : 72;
    for (; *station && n + 5 < limit; station++) {
        unsigned char c = (unsigned char)*station;
        /* Characters exFAT refuses, and control characters. */
        out[n++] = c < 0x20 || strchr("\"*/:<>?\\|\x7f", c) ? '-' : (char)c;
    }
    if (((unsigned char)*station & 0xc0) == 0x80) {
        while (n && ((unsigned char)out[n - 1] & 0xc0) == 0x80)
            n--;
        if (n)
            n--;
    }
    while (n && (out[n - 1] == ' ' || out[n - 1] == '.'))
        n--;
    if (!n || out[0] == '.')
        return false;
    memcpy(out + n, ".m3u", 5);
    return true;
}

bool radio_station_write(const char *path, const struct station *s)
{
    char tmp[1024], dir[1024];
    if (!web_url(s->url) ||
        (size_t)snprintf(tmp, sizeof(tmp), "%s.new", path) >= sizeof(tmp))
        return false;
    FILE *f = fopen(tmp, "we");
    if (!f)
        return false;
    bool ok = fprintf(f, "#EXTM3U\n#BIRDRADIO:%s\n#EXTINF:-1,%s\n%s\n", s->uuid, s->name, s->url) > 0;
    ok = !fflush(f) && !fsync(fileno(f)) && ok;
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

bool radio_station_read(const char *path, struct station *s)
{
    char line[1024];
    FILE *f = bird_read(path);
    if (!f)
        return false;
    memset(s, 0, sizeof(*s));
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!strncmp(line, "#BIRDRADIO:", 11))
            snprintf(s->uuid, sizeof(s->uuid), "%.39s", line + 11);
        else if (!strncmp(line, "#EXTINF:", 8)) {
            char *comma = strchr(line, ',');
            if (comma)
                snprintf(s->name, sizeof(s->name), "%.95s", comma + 1);
        } else if (web_url(line) && strlen(line) < sizeof(s->url)) {
            strcpy(s->url, line);
            break;
        }
    }
    fclose(f);
    if (*s->url && !*s->name) {
        /* A playlist someone made by hand: name it after its file. */
        const char *base = strrchr(path, '/');
        snprintf(s->name, sizeof(s->name), "%.95s", base ? base + 1 : path);
        char *dot = strrchr(s->name, '.');
        if (dot)
            *dot = 0;
    }
    return *s->url;
}

/* The file a station is, or would be, kept in. Two stations may share a
 * name, so a taken name gets a number. */
static bool favorite_path(const char *dir, const struct station *s, char *out, size_t size, bool *exists)
{
    char name[80];
    if (!radio_file_name(s->name, name, sizeof(name)))
        return false;
    name[strlen(name) - 4] = 0;
    for (int i = 1; i < 10; i++) {
        struct station old;
        int n = i == 1 ? snprintf(out, size, "%s/%s.m3u", dir, name)
                       : snprintf(out, size, "%s/%s (%d).m3u", dir, name, i);
        if (n < 0 || (size_t)n >= size)
            return false;
        if (access(out, F_OK)) {
            *exists = false;
            return errno == ENOENT;
        }
        if (radio_station_read(out, &old) && !strcmp(old.url, s->url)) {
            *exists = true;
            return true;
        }
    }
    return false;
}

bool radio_is_favorite(const char *dir, const struct station *s)
{
    char path[1024];
    bool exists;
    return favorite_path(dir, s, path, sizeof(path), &exists) && exists;
}

bool radio_favorite(const char *dir, const struct station *s, bool keep)
{
    char path[1024];
    bool exists;
    if (keep && mkdir(dir, 0755) && errno != EEXIST) {
        /* MEDIA/LISTEN may not be there yet either. */
        char parent[1024];
        snprintf(parent, sizeof(parent), "%s", dir);
        char *slash = strrchr(parent, '/');
        if (errno != ENOENT || !slash)
            return false;
        *slash = 0;
        if ((mkdir(parent, 0755) && errno != EEXIST) || (mkdir(dir, 0755) && errno != EEXIST))
            return false;
    }
    if (!favorite_path(dir, s, path, sizeof(path), &exists) || exists == keep)
        return false;
    return keep ? radio_station_write(path, s) : !unlink(path);
}

pid_t radio_fetch_start(const char *curl, const char *url, const char *path)
{
    char tmp[1024];
    if ((size_t)snprintf(tmp, sizeof(tmp), "%s.new", path) >= sizeof(tmp))
        return -1;
    pid_t pid = fork();
    if (pid)
        return pid;
    execl(curl, curl, "--silent", "--fail", "--location", "--compressed",
          "--proto", "=https", "--connect-timeout", "4", "--max-time", "20",
          "--max-filesize", "4000000", "--user-agent", AGENT,
          "--output", tmp, url, (char *)NULL);
    _exit(127);
}

bool radio_fetch_done(pid_t pid, const char *path, bool block, bool *finished)
{
    char tmp[1024];
    int status;
    pid_t got;
    do
        got = waitpid(pid, &status, block ? 0 : WNOHANG);
    while (got < 0 && errno == EINTR);
    *finished = got != 0;
    if (got != pid)
        return false;
    snprintf(tmp, sizeof(tmp), "%s.new", path);
    /* A cache: a torn copy after a power cut is fetched again, so no sync. */
    if (WIFEXITED(status) && !WEXITSTATUS(status) && !rename(tmp, path))
        return true;
    unlink(tmp);
    return false;
}

int radio_servers(char out[][64], int max)
{
    struct addrinfo hint = { .ai_socktype = SOCK_STREAM }, *list = NULL, *a;
    int count = 0;
    if (!getaddrinfo("all.api.radio-browser.info", "443", &hint, &list)) {
        for (a = list; a && count < max; a = a->ai_next) {
            if (getnameinfo(a->ai_addr, a->ai_addrlen, out[count], 64, NULL, 0, NI_NAMEREQD))
                continue;
            size_t len = strlen(out[count]);
            if (len < 24 || strcmp(out[count] + len - 23, ".api.radio-browser.info"))
                continue;
            int i = 0;
            while (i < count && strcmp(out[i], out[count]))
                i++;
            if (i == count)
                count++;
        }
        freeaddrinfo(list);
    }
    if (count > 1) {
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC, &ts);
        unsigned turn = (unsigned)(ts.tv_nsec / 1000) % (unsigned)count;
        for (; turn; turn--) {
            char first[64];
            memcpy(first, out[0], 64);
            memmove(out[0], out[1], 64u * (size_t)(count - 1));
            memcpy(out[count - 1], first, 64);
        }
    }
    static const char *const fixed[] = { "de1.api.radio-browser.info", "fi1.api.radio-browser.info" };
    for (int f = 0; f < 2 && count < max; f++) {
        int i = 0;
        while (i < count && strcmp(out[i], fixed[f]))
            i++;
        if (i == count)
            snprintf(out[count++], 64, "%s", fixed[f]);
    }
    return count;
}
