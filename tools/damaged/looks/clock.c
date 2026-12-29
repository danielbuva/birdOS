/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Every theme's own copy of the reader of the Clock app's file, on damaged
 * files. clock.py takes the copies out of launcher/ into copies.h, with a table
 * of them. All must find the zone that `expected` does. */
#include "../apps/card.h"

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
struct timespec64 { long sec, nsec; };
#define LIVE_STORAGE_ROOT ""
static const uint8_t *file;     /* NULL: it can't be read */
static size_t file_size;
static int storage_ready = 1, tn_apps = 1;
static char written[64];        /* what a copy leaves in memory for the next menu */

static long read_small_file(const char *path, char *text, u64 size)
{
    text[0] = 0;
    if (!strstr(path, "clock.tsv") || !file)
        return -5;
    size_t n = file_size < size - 1 ? file_size : size - 1;
    memcpy(text, file, n);
    text[n] = 0;
    return (long)n;
}
static int string_starts_with(const char *text, const char *start)
{
    while (*start)
        if (*text++ != *start++)
            return 0;
    return 1;
}
static int look_may_animate(void) { return 1; }
static long fixed_open(const char *path, int flags) { return strstr(path, "ready") ? 5 : -1; }
static long fixed_create(const char *path, int flags, int mode) { return 6; }
static long sys_close(int fd) { return 0; }
static long sys_write(int fd, const void *from, u64 n)
{
    if (n >= sizeof(written))
        abort();
    memcpy(written, from, n);
    return (long)n;
}
static long syscall6(long n, long a, long b, long c, long d, long e, long f) { return -1; }
static void read_lines(const char *path, void (*each)(const char *, u32)) { }

#include "copies.h"

/* The last line "zone<tab>NAME" of the first 1023 bytes, as far as it has no blank. */
static void expected(char zone[64])
{
    size_t n = file && file_size < 1023 ? file_size : file ? 1023 : 0;
    memset(zone, 0, 64);
    for (size_t at = 0; at < n; at++) {
        if (n - at > 4 && !memcmp(file + at, "zone\t", 5)) {
            size_t length = 0;
            while (length < 63 && at + 5 + length < n && file[at + 5 + length] > ' ')
                length++;
            memset(zone, 0, 64);
            memcpy(zone, file + at + 5, length);
        }
        while (at < n && file[at] != '\n')
            at++;
    }
}

static void one_case(void)
{
    static const char text[] = "bird-clock 1\nzone\tEurope/Madrid\nhours\t12\nalarm\t07:30\t1\nzone\tAmerica/Argentina/Buenos_Aires\n";
    enum damage how = chance(DAMAGES);
    uint8_t *bytes = damaged(text, sizeof(text) - 1, how, &file_size);
    char zone[64];
    file = chance(20) ? bytes : NULL;
    doing("%s", file ? damage_names[how] : "not read");
    expected(zone);
    for (size_t i = 0; i < sizeof(copies) / sizeof(*copies); i++) {
        memset(copies[i].state, 0, copies[i].size);
        copies[i].read();
        if (strcmp(copies[i].zone, zone))
            bad("%s: zone \"%s\", not \"%s\"", copies[i].name, copies[i].zone, zone);
    }
    free(bytes);
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
