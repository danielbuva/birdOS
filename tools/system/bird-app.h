/* Reading an app package and the list of installed ones (docs/APPS.md), for the
 * starter (bird-app-run.h) and the store (bird-store.c). It decides nothing
 * about trust: the store checks signature and hash once, when an app is added. */
#ifndef BIRD_APP_H
#define BIRD_APP_H
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef DATA
#define DATA "/storage/bird-data"
#endif
#ifndef STORAGE
#define STORAGE "/storage"
#endif
#define APP_DIR DATA "/Bird/apps"
#define APP_LIST APP_DIR "/installed.tsv"
#define APP_FILES DATA "/Bird/app-files"
#define APP_HOMES STORAGE "/.config/bird-apps"
#ifndef APP_MOUNTS
#define APP_MOUNTS "/run/bird/apps"
#endif
#define APP_ID 24
#define APP_ADDRESS 40
#define APP_TEXT 16384
#define APP_LIST_TEXT 16384
#define APP_MOST 128 /* apps and themes, and rows: MAX_APPS in generate-launcher-menu.py */
#define APP_FOOTER 32
#define APP_FIELDS 12

struct app_package {
    char text[APP_TEXT + 1];
    unsigned char signature[512];
    uint32_t text_bytes, signature_bytes;
    uint64_t image_bytes, file_bytes;
};

static uint64_t app_little(const unsigned char *p, int n)
{
    uint64_t v = 0;
    while (n--)
        v = v << 8 | p[n];
    return v;
}

/* The text and signature behind the image. The file must have exactly the
 * length its last bytes say. */
static bool app_read(int fd, struct app_package *p)
{
    unsigned char end[APP_FOOTER];
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size < APP_FOOTER ||
        pread(fd, end, sizeof(end), st.st_size - APP_FOOTER) != APP_FOOTER || memcmp(end, "birdapp1", 8))
        return false;
    p->text_bytes = (uint32_t)app_little(end + 8, 4);
    p->signature_bytes = (uint32_t)app_little(end + 12, 4);
    p->image_bytes = app_little(end + 16, 8);
    p->file_bytes = (uint64_t)st.st_size;
    if (app_little(end + 24, 8) || !p->text_bytes || p->text_bytes > APP_TEXT ||
        p->signature_bytes > sizeof(p->signature) || !p->image_bytes || p->image_bytes % 4096 ||
        p->image_bytes >= p->file_bytes ||
        p->file_bytes - p->image_bytes != (uint64_t)p->text_bytes + p->signature_bytes + APP_FOOTER ||
        pread(fd, p->text, p->text_bytes, (off_t)p->image_bytes) != (ssize_t)p->text_bytes ||
        pread(fd, p->signature, p->signature_bytes, (off_t)(p->image_bytes + p->text_bytes)) !=
            (ssize_t)p->signature_bytes || memchr(p->text, 0, p->text_bytes))
        return false;
    p->text[p->text_bytes] = 0;
    return p->text[p->text_bytes - 1] == '\n' && !strncmp(p->text, "birdapp\t1\n", 10);
}

/* The next line at *at that starts with key, cut into fields without changing
 * the text: buffer holds the copy. Returns the number of fields, key included. */
static int app_line(const char **at, const char *key, char *buffer, size_t size, char *field[APP_FIELDS])
{
    while (*at && **at) {
        const char *line = *at;
        size_t n = strcspn(line, "\n");
        *at = line + n + (line[n] == '\n');
        if (n >= size)
            continue;
        memcpy(buffer, line, n);
        buffer[n] = 0;
        char *next = buffer;
        int count = 0;
        for (int i = 0; i < APP_FIELDS; i++)
            field[i] = NULL;
        while (next && count < APP_FIELDS)
            field[count++] = strsep(&next, "\t");
        if (!next && !strcmp(field[0], key))
            return count;
    }
    return 0;
}

/* The one value of a line that stands once. */
static bool app_value(const char *text, const char *key, char *value, size_t size)
{
    char line[600], *field[APP_FIELDS];
    const char *at = text;
    if (app_line(&at, key, line, sizeof(line), field) != 2 || !*field[1] || strlen(field[1]) >= size)
        return false;
    strcpy(value, field[1]);
    return true;
}

static bool app_word(const char *s, size_t n)
{
    if (!n || s[0] == '-' || s[n - 1] == '-')
        return false;
    for (size_t i = 0; i < n; i++)
        if (!((s[i] >= 'a' && s[i] <= 'z') || (s[i] >= '0' && s[i] <= '9') || s[i] == '-'))
            return false;
    return true;
}

static bool app_id_ok(const char *id)
{
    size_t n = strlen(id);
    /* store and languages are the menu's addresses for the store's screens. */
    return n >= 2 && n <= APP_ID && app_word(id, n) && strcmp(id, "store") && strcmp(id, "languages");
}

/* A plain path below some folder. */
static bool app_path_ok(const char *path)
{
    if (!*path || strlen(path) > 200)
        return false;
    for (const char *part = path; ; part += strcspn(part, "/") + 1) {
        size_t n = strcspn(part, "/");
        if (!n || part[0] == '.' || part[n - 1] == '.' || part[n - 1] == ' ')
            return false;
        for (size_t i = 0; i < n; i++)
            if ((unsigned char)part[i] < 32 || part[i] == 127 || strchr("\\\"*:<>?|", part[i]))
                return false;
        if (!part[n])
            return true;
    }
}

static unsigned long app_number(const char *s)
{
    char *end;
    if (*s < '1' || *s > '9' || strlen(s) > 9)
        return 0;
    unsigned long n = strtoul(s, &end, 10);
    return *end ? 0 : n;
}

static ssize_t app_load(const char *path, char *text, size_t size)
{
    size_t used = 0;
    ssize_t n = -1;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return -1;
    while (used < size && (n = read(fd, text + used, size - used)) > 0)
        used += (size_t)n;
    close(fd);
    if (n || used == size || memchr(text, 0, used))
        return -1;
    text[used] = 0;
    return (ssize_t)used;
}

/* A list file is whole when its last line counts the lines between it and the
 * first. A power cut can leave a shorter one. */
static bool app_whole(const char *text, const char *first)
{
    size_t n = strlen(first), lines = 0;
    const char *at = text + n, *line = at;
    char end[32];
    if (strncmp(text, first, n))
        return false;
    for (; *at; at = strchr(at, '\n') + 1) {
        if (!strchr(at, '\n'))
            return false;
        line = at;
        lines++;
    }
    snprintf(end, sizeof(end), "end\t%zu\n", lines ? lines - 1 : 0);
    return lines && !strcmp(line, end);
}

static bool app_list(char text[APP_LIST_TEXT + 1])
{
    return app_load(APP_LIST, text, APP_LIST_TEXT + 1) > 0 && app_whole(text, "bird-apps 1\n");
}

static void app_file(char *path, size_t size, const char *id, unsigned long number)
{
    snprintf(path, size, APP_DIR "/%.*s-%lu.birdapp", APP_ID, id, number);
}

/* An installed app by its id: number and file size as they were checked. */
static bool app_find(const char *list, const char *id, unsigned long *number, uint64_t *bytes)
{
    char line[256], *field[APP_FIELDS];
    const char *at = list;
    while (app_line(&at, "app", line, sizeof(line), field) == 6)
        if (!strcmp(field[1], id))
            return (*number = app_number(field[2])) && (*bytes = strtoull(field[4], NULL, 10));
    return false;
}
#endif
