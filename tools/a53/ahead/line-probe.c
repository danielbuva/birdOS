// SPDX-License-Identifier: GPL-2.0-or-later
/* Lab only. Plays a libretro core without a screen and checks that the rows the
 * core hands over while it draws (the patches in patches/) are the picture it
 * shows at the end. docs/AHEAD_OF_LIGHT.md.
 *
 *   line-probe CORE GAME [--frames N] [--warm N] [--press N] [--hashes FILE]
 *              [--lines FILE] [--options key=value,...] [--strip LINES]
 *              [--no-hook] [--lean]
 *
 * For every frame it leaves marks for line-count.c (the instruction count when
 * the frame starts, when rows are handed over and when the core is done) and
 * compares every handed-over row with the next finished picture. --hashes
 * writes one line a frame with the picture's and the sound's sum, to compare a
 * changed core with the pinned one. --lean only leaves the marks, so that the
 * counts are the core's own. Prints one JSON line; exit 1 when a row was wrong
 * or out of order. */
#define _GNU_SOURCE
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include "ahead-core.h"

#define MARK 1000
enum { M_FRAME = 1, M_LINE, M_SHOWN, M_DONE, M_INPUT, M_VOID };

enum { ROWS = 1024, ROW_BYTES = 4096 };
static uint8_t (*given)[ROW_BYTES];             /* rows handed over while drawing */
static uint16_t given_width[ROWS];
static uint8_t given_count[ROWS];
static bool quiet_marks;
static uint64_t sound_sum, picture_sum;
static uint64_t rows_given, rows_shown, rows_wrong, rows_twice, rows_out_of_order, frames_wrong, frames_dupe;
static uint64_t rows_doubled, frames_void, frames_whole, frames_part, frames_silent;
static bool frame_void, counting, lean;
static unsigned last_row, input_first_line;
static bool input_asked;
static uint64_t host_ns_frame, host_ns_first, host_ns_total, host_ns_first_total;
static FILE *lines_out;

static int64_t now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000ll + t.tv_nsec;
}

static void mark(unsigned tag, unsigned value)
{
    if (!quiet_marks)
        syscall(MARK, (long)tag, (long)value);
}

static uint64_t sum(uint64_t h, const void *data, size_t n)
{
    const uint8_t *p = data;
    for (size_t i = 0; i < n; i++)
        h = (h ^ p[i]) * 0x100000001b3ull;
    return h;
}

static void line(unsigned first, unsigned count, const void *pixels, unsigned width, size_t pitch)
{
    if (!count) {                               /* the core takes back what it handed over */
        mark(M_VOID, core_frame);
        if (lines_out)
            fprintf(lines_out, "%u void\n", core_frame);
        memset(given_count, 0, ROWS);
        frame_void = true;
        last_row = 0;
        return;
    }
    mark(M_LINE, first + count);
    if (lean) {                                 /* marks only: the counts are the core's own */
        rows_given += count;
        return;
    }
    if (!host_ns_first)
        host_ns_first = (uint64_t)now_ns() - host_ns_frame;
    if (lines_out)
        fprintf(lines_out, "%u %u %u %lld\n", core_frame, first, count, (long long)(now_ns() - (int64_t)host_ns_frame));
    for (unsigned i = 0; i < count; i++) {
        unsigned row = first + i;
        if (row >= ROWS || width * core_pixel_bytes() > ROW_BYTES)
            continue;
        if (given_count[row])
            rows_twice++;
        if (row < last_row)
            rows_out_of_order++;
        last_row = row;
        given_count[row]++;
        given_width[row] = (uint16_t)width;
        memcpy(given[row], (const uint8_t *)pixels + i * pitch, width * core_pixel_bytes());
        rows_given++;
    }
}

static bool doubled(const uint8_t *half, const uint8_t *full, unsigned width)
{
    unsigned n = core_pixel_bytes();
    for (unsigned x = 0; x < width; x++)
        if (memcmp(half + x * n, full + 2 * x * n, n) || memcmp(half + x * n, full + (2 * x + 1) * n, n))
            return false;
    return true;
}

static void video(const void *data, unsigned width, unsigned height, size_t pitch)
{
    mark(M_SHOWN, core_frame);
    if (lean)
        return;
    if (lines_out)
        fprintf(lines_out, "%u shown %u %u %s\n", core_frame, width, height, data ? "" : "again");
    if (!data) {
        frames_dupe += counting;
        return;
    }
    bool wrong = false;
    unsigned had = 0;
    for (unsigned row = 0; row < height && row < ROWS; row++) {
        const uint8_t *shown = (const uint8_t *)data + row * pitch;
        picture_sum = sum(picture_sum, shown, width * core_pixel_bytes());
        rows_shown += counting;
        if (!given_count[row])
            continue;
        had++;
        if (given_width[row] == width && !memcmp(given[row], shown, width * core_pixel_bytes()))
            continue;
        /* A row handed over at half the width that the picture shows with every pixel twice */
        if (given_width[row] * 2 == width && doubled(given[row], shown, given_width[row])) {
            rows_doubled++;
            continue;
        }
        rows_wrong++;
        wrong = true;
    }
    for (unsigned row = height; row < ROWS; row++)
        if (given_count[row]) {                 /* a row the picture doesn't have */
            rows_wrong++;
            wrong = true;
        }
    frames_wrong += wrong;
    if (counting) {
        if (frame_void)
            frames_void++;
        else if (had == height)
            frames_whole++;
        else if (had)
            frames_part++;
        else
            frames_silent++;
    }
    /* Rows that come after this belong to the next picture, also inside the same run */
    memset(given_count, 0, ROWS);
    frame_void = false;
    last_row = 0;
}

static void sound_one(int16_t left, int16_t right)
{
    int16_t pair[2] = { left, right };
    if (lean)
        return;
    sound_sum = sum(sound_sum, pair, sizeof(pair));
}

static size_t sound_batch(const int16_t *data, size_t frames)
{
    if (lean)
        return frames;
    sound_sum = sum(sound_sum, data, frames * 4);
    return frames;
}

static void pad_asked(void)
{
    if (input_asked)
        return;
    input_asked = true;
    input_first_line = last_row;
    mark(M_INPUT, core_frame);
}

int main(int argc, char **argv)
{
    unsigned frames = 600, warm = 120, strip = 0;
    const char *hashes = NULL, *lines_path = NULL;
    bool no_hook = false;
    if (argc < 3) {
        fprintf(stderr, "usage: line-probe CORE GAME [--frames N] [--warm N] [--press N] [--hashes FILE] "
                        "[--lines FILE] [--options key=value,...] [--strip LINES] [--no-hook] [--lean]\n");
        return 2;
    }
    for (int i = 3; i < argc; i++) {
        if (!strcmp(argv[i], "--no-hook")) { no_hook = true; continue; }
        if (!strcmp(argv[i], "--lean")) { lean = true; continue; }
        const char *value = i + 1 < argc ? argv[i + 1] : "";
        if (!strcmp(argv[i], "--frames")) frames = (unsigned)atoi(value);
        else if (!strcmp(argv[i], "--warm")) warm = (unsigned)atoi(value);
        else if (!strcmp(argv[i], "--press")) core_press_every = (unsigned)atoi(value);
        else if (!strcmp(argv[i], "--hashes")) hashes = value;
        else if (!strcmp(argv[i], "--lines")) lines_path = value;
        else if (!strcmp(argv[i], "--options")) core_options = value;
        else if (!strcmp(argv[i], "--strip")) strip = (unsigned)atoi(value);
        else { fprintf(stderr, "line-probe: unknown option %s\n", argv[i]); return 2; }
        i++;
    }
    given = calloc(ROWS, ROW_BYTES);
    core_pad_asked = pad_asked;
    quiet_marks = true;
    const char *wrong = core_load(argv[1], argv[2], strip, video, sound_one, sound_batch);
    if (wrong || !given) {
        fprintf(stderr, "line-probe: %s\n", wrong ? wrong : "no memory");
        return 2;
    }

    FILE *hash_out = hashes ? fopen(hashes, "w") : NULL;
    lines_out = lines_path ? fopen(lines_path, "w") : NULL;
    for (core_frame = 0; core_frame < warm + frames; core_frame++) {
        bool counted = core_frame >= warm;
        quiet_marks = !counted;
        counting = counted;
        if (core.set_line)
            core.set_line(counted && !no_hook ? line : NULL);
        input_asked = false;
        picture_sum = sound_sum = 0xcbf29ce484222325ull;
        host_ns_first = 0;
        host_ns_frame = (uint64_t)now_ns();
        mark(M_FRAME, core_frame);
        core.run();
        mark(M_DONE, core_frame);
        if (counted) {
            host_ns_total += (uint64_t)now_ns() - host_ns_frame;
            host_ns_first_total += host_ns_first;
        }
        if (hash_out)
            fprintf(hash_out, "%u %016llx %016llx\n", core_frame, (unsigned long long)picture_sum,
                    (unsigned long long)sound_sum);
    }
    if (hash_out)
        fclose(hash_out);
    if (lines_out)
        fclose(lines_out);
    core_result();
    printf("{\"core\":\"%s\",\"hook\":%s,\"frames\":%u,\"width\":%u,\"height\":%u,\"fps\":%.6f,\"format\":%d,"
           "\"rows_shown\":%llu,\"rows_given\":%llu,\"rows_wrong\":%llu,\"rows_twice\":%llu,\"rows_out_of_order\":%llu,"
           "\"rows_doubled\":%llu,\"frames_whole\":%llu,\"frames_part\":%llu,\"frames_silent\":%llu,\"frames_void\":%llu,"
           "\"frames_wrong\":%llu,\"frames_dupe\":%llu,\"pressed\":%u,\"input_after_row\":%u,"
           "\"host_ms_a_frame\":%.4f,\"host_ms_to_first_line\":%.4f}\n",
           core.info.library_name ? core.info.library_name : "?",
           core.set_line ? (no_hook ? "\"off\"" : "true") : "false", frames,
           core.av.geometry.base_width, core.av.geometry.base_height, core.av.timing.fps, (int)core.format,
           (unsigned long long)rows_shown, (unsigned long long)rows_given, (unsigned long long)rows_wrong,
           (unsigned long long)rows_twice, (unsigned long long)rows_out_of_order,
           (unsigned long long)rows_doubled, (unsigned long long)frames_whole, (unsigned long long)frames_part,
           (unsigned long long)frames_silent, (unsigned long long)frames_void, (unsigned long long)frames_wrong,
           (unsigned long long)frames_dupe, core_pressed, input_first_line,
           frames ? (double)host_ns_total / 1e6 / frames : 0, frames ? (double)host_ns_first_total / 1e6 / frames : 0);
    core.unload_game();
    core.deinit();
    return rows_wrong || rows_out_of_order ? 1 : 0;
}
