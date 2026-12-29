/* SPDX-License-Identifier: GPL-2.0-or-later
 * Runs a look, with the real menu, on a computer: a pretend handheld with a folder for
 * its card, a pad that presses a script of buttons and a clock that only moves
 * while the menu waits. Writes each 1/30 s of the screen to stdout (bgr0,
 * 720x480). Order, looks and behaviour are the menu's own; times say nothing
 * about a handheld.
 *
 * FILM_FRAMES=FILE writes a line for every frame, a sum of its colours: two films
 * that show the same have the same file, and one pixel that differs changes a line.
 * FILM_MARKED=1 then sends only the frames of the "p NAME" lines to stdout, in order.
 *
 * usage: film ROOT SCRIPT | ffmpeg -f rawvideo -pix_fmt bgr0 -s 720x480 -r 30 -i - OUT.mp4
 * ROOT holds storage/, sys/ and so on. SCRIPT has lines "WAIT_MS BUTTON": u d l r
 * a b x y m (Menu) s (Start) t (Select) L R, Z C (L2 R2), D holds Down until ^, "." only waits, "p NAME" waits and notes the frame,
 * G: the game that was left has closed (bird-closing.h), "N notice 3000 box-art-finished": another
 * program has something to say (bird-notice.h), W: the lid opens after a sleep (bird-standby),
 * "V 40" and "S 40" are the volume and brightness keys' word to the menu,
 * "P FILE": the program behind the open page wrote ROOT/pages/FILE (bird-page.h).
 *
 * With -DBIRD_KIT it is a handheld's timing kit instead (kit.sh): built for
 * the handheld, it draws on the real screen, keeps real time, presses the same
 * script by itself and prints what each piece of work took. Its card is still
 * the made-up folder, and nothing outside it is written. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#ifdef __APPLE__
#include <dirent.h>
#else
#include <sys/syscall.h>
#endif
#include <unistd.h>
#ifdef BIRD_KIT
#include <sys/ioctl.h>
#include <time.h>
#endif

/* The menu below defines the handheld's openat arguments. Keep the host's. */
enum {
    FILM_CWD = AT_FDCWD, FILM_WRONLY = O_WRONLY, FILM_RDWR = O_RDWR, FILM_CREAT = O_CREAT,
    FILM_TRUNC = O_TRUNC, FILM_APPEND = O_APPEND, FILM_NONBLOCK = O_NONBLOCK,
};

#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#if !defined(BIRD_LOOK) && !defined(FILM_PLAIN) /* cc -DBIRD_LOOK='"NAME/look.h"', or -DFILM_PLAIN for ours */
#define BIRD_LOOK "xmbird/look.h"
#endif
#define BIRD_NO_HOME_NOTE 1
#include "../../launcher/bird-launcher.c"
/* A test whose card fails has its own (tools/damaged/looks/look.c). */
#ifndef FILM_FSYNC
#define FILM_FSYNC(fd) 0
#define FILM_MADVISE(at, length, how) 0
#endif

#ifndef FILM_FPS /* cc -DFILM_FPS=60 for a smoother film */
#define FILM_FPS 30
#endif
#define PAD_FD 900
#define FB_FD 901
#define LEVEL_FD 902
static char film_level[32];
static _Alignas(4096) u8 film_screen[RG34XX_FB_BYTES];
static const char *film_root;
static FILE *film_script;
static u64 film_ms = 1000, film_frames, film_frame_count;
static struct input_event film_pad[4];
static u32 film_pad_count, film_pad_at;
static u64 film_due;
static char film_button;
static FILE *film_video;
static char film_note[64];
static FILE *film_list; /* FILM_FRAMES */
static FILE *film_marked; /* FILM_MARKED: stdout, when the frames themselves go nowhere */
static _Alignas(4096) u32 film_shown[RG34XX_FB_BYTES / 4]; /* the last frame, when there is a list */

/* Eight sums side by side, each over every eighth pixel. A step is reversible,
 * so a single other pixel always ends in another sum. */
static void film_sum(u32 *sums) {
    const u32 *pixels = (const u32 *)(const void *)film_screen;
    for (u32 n = 0; n < 8; n++) sums[n] = 0x811c9dc5U + n;
    for (size_t i = 0; i < RG34XX_FB_BYTES / 4; i += 8)
        for (u32 n = 0; n < 8; n++) {
            u32 mixed = (sums[n] ^ (pixels[i + n] & 0xffffffU)) * 0x9e3779b1U;
            sums[n] = mixed << 13 | mixed >> 19;
        }
}

static void film_note_frame(void) {
    static char line[72];
    u32 sums[8];
    if (!film_list) return;
    if (!film_frames || memcmp(film_shown, film_screen, sizeof(film_screen))) {
        film_sum(sums);
        for (u32 n = 0; n < 8; n++) snprintf(line + n * 8, 10, "%08x\n", sums[n]);
        memcpy(film_shown, film_screen, sizeof(film_screen));
    }
    if (fputs(line, film_list) < 0) exit(1);
}

static void film_end(void) {
    if (fflush(film_video) || (film_marked && fflush(film_marked)) || (film_list && fclose(film_list))) exit(1);
}

#ifdef BIRD_KIT
/* Real time in microseconds; <time.h>'s timespec is renamed with the menu's. */
static u64 kit_us(void) {
    struct bird_timespec t;
    clock_gettime(CLOCK_MONOTONIC, (void *)&t);
    return (u64)t.sec * 1000000ULL + (u64)t.nsec / 1000ULL;
}
#define KIT_MOST 4096
static u32 kit_took[KIT_MOST], kit_count, kit_first;
static u64 kit_start, kit_woke;
/* The first frame after each Select, which changes a layout's view. */
static u32 kit_views[64], kit_view_count;
static int kit_view_due;
static void *kit_screen; /* /dev/fb0 mapped, or memory */

static int kit_order(const void *a, const void *b) {
    u32 x = *(const u32 *)a, y = *(const u32 *)b;
    return x < y ? -1 : x > y;
}

static void kit_report(void) {
    static int said;
    u64 sum = 0;
    u32 over16 = 0, over33 = 0;
    char line[128];
    FILE *status;
    if (said++) return;
    status = fopen("/proc/self/status", "r");
    for (u32 i = 0; i < kit_count; i++)
        sum += kit_took[i], over16 += kit_took[i] > 16700, over33 += kit_took[i] > 33300;
    qsort(kit_took, kit_count, sizeof(*kit_took), kit_order);
    printf("first picture %.1f ms\n", kit_first / 1000.0);
    if (kit_count)
        printf("work after a press or in a movement: %u times, mean %.2f ms, half %.2f, 99th %.2f, longest %.2f, "
               "over 16.7 ms: %u, over 33.3 ms: %u\n",
               kit_count, sum / 1000.0 / kit_count, kit_took[kit_count / 2] / 1000.0,
               kit_took[kit_count * 99 / 100] / 1000.0, kit_took[kit_count - 1] / 1000.0, over16, over33);
    if (kit_view_count) {
        u64 all = 0;
        for (u32 i = 0; i < kit_view_count; i++) all += kit_views[i];
        qsort(kit_views, kit_view_count, sizeof(*kit_views), kit_order);
        printf("first frame after Select: %u times, mean %.2f ms, longest %.2f\n", kit_view_count,
               all / 1000.0 / kit_view_count, kit_views[kit_view_count - 1] / 1000.0);
    }
    while (status && fgets(line, sizeof(line), status))
        if (!strncmp(line, "VmHWM:", 6)) printf("most memory held %s", line + 6);
    if (status) fclose(status);
    fflush(stdout);
}
#endif

static const char *film_path(const char *path, char *out, size_t size) {
    if (path[0] != '/' || !strncmp(path, film_root, strlen(film_root))) return path;
    snprintf(out, size, "%s%s", film_root, path);
    return out;
}

static void film_advance(u64 to) {
#ifdef BIRD_KIT /* real time passes by itself: sleep until then */
    u64 now = kit_us() / 1000;
    if (to > now) usleep((useconds_t)((to - now) * 1000));
    film_ms = to;
    return;
#endif
    while (film_frames * 1000 / FILM_FPS + 1000 <= to) {
        if (film_frames * 1000 / FILM_FPS + 1000 >= film_ms) film_ms = film_frames * 1000 / FILM_FPS + 1000;
        film_note_frame();
        if (fwrite(film_screen, 1, sizeof(film_screen), film_video) != sizeof(film_screen)) exit(1);
        film_frames++;
    }
    film_ms = to;
}

static void film_read_script(void) {
    char line[128], button[16], name[64];
    unsigned long wait;
    while (fgets(line, sizeof(line), film_script)) {
        name[0] = 0;
        if (sscanf(line, "%lu %15s %63[^\n]", &wait, button, name) < 2) continue;
        if (button[0] != 'N') name[strcspn(name, " \t")] = 0;
        film_due += wait;
        snprintf(film_note, sizeof(film_note), "%s", button[0] == 'p' || button[0] == 'j' || button[0] == 'V' || button[0] == 'S' || button[0] == 'N' || button[0] == 'P' ? name : "");
        film_button = button[0];
        return;
    }
    film_button = 'q';
    film_due += 400;
}

static int film_held; /* Down is held */
static void film_press(void) {
    static const struct { char name; u16 code; } codes[] = {
        {'u', BTN_DPAD_UP}, {'d', BTN_DPAD_DOWN}, {'l', BTN_DPAD_LEFT}, {'r', BTN_DPAD_RIGHT},
        {'a', BTN_EAST}, {'b', BTN_SOUTH}, {'x', BTN_WEST}, {'y', BTN_NORTH}, {'m', BTN_MODE},
        {'s', BTN_START}, {'t', BTN_SELECT}, {'T', BTN_THUMBR}, {'L', H700_BTN_TL}, {'R', H700_BTN_TR}, {'Z', H700_BTN_TL2}, {'C', H700_BTN_TR2},
    };
    if (film_button == 'D' || film_button == '^') {
        film_held = film_button == 'D';
        memset(film_pad, 0, sizeof(film_pad));
        film_pad[0].type = EV_KEY, film_pad[0].code = BTN_DPAD_DOWN, film_pad[0].value = film_held;
        film_pad_count = 1, film_pad_at = 0;
        return;
    }
    if (film_button == 'V' || film_button == 'S') { /* bird-level.h's datagram */
        snprintf(film_level, sizeof(film_level), "%s %d\n", film_button == 'V' ? "Volume" : "Brightness",
                 atoi(film_note));
        film_pad_count = film_pad_at = 0;
        return;
    }
    if (film_button == 'H') { /* the card is read: build with a signal path */
        receive_storage_handoff_signal();
        film_pad_count = film_pad_at = 0;
        return;
    }
    if (film_button == 'G') {
        char gone[512];
        (void)unlink(film_path(CLOSING_GAME, gone, sizeof(gone)));
        film_pad_count = film_pad_at = 0;
        return;
    }
    if (film_button == 'W') {
        char state[512];
        (void)unlink(film_path(TOAST_ASLEEP, state, sizeof(state)));
        snprintf(film_level, sizeof(film_level), "Notice");
        film_pad_count = film_pad_at = 0;
        return;
    }
    if (film_button == 'P') {
        char from[512], to[512], text[PAGE_BYTES];
        size_t size;
        FILE *file;
        snprintf(from, sizeof(from), "%s/pages/%s", film_root, film_note);
        file = fopen(from, "r");
        size = file ? fread(text, 1, sizeof(text), file) : 0;
        if (!size || fclose(file) || !(file = fopen(film_path(PAGE_FILE, to, sizeof(to)), "w")) ||
            fwrite(text, 1, size, file) != size || fclose(file)) {
            fprintf(stderr, "no page %s\n", film_note);
            exit(1);
        }
        snprintf(film_level, sizeof(film_level), "Page");
        film_pad_count = film_pad_at = 0;
        return;
    }
    if (film_button == 'N') { /* bird-notice.h: its file, and its word on the bar's socket */
        char path[512];
        FILE *file = fopen(film_path(TOAST_FILE, path, sizeof(path)), "w");
        if (!file || fprintf(file, "%s\n", film_note) < 0 || fclose(file)) exit(1);
        snprintf(film_level, sizeof(film_level), "Notice");
        film_pad_count = film_pad_at = 0;
        return;
    }
    if (film_button == 'j') { /* "j X,Y": the left stick is there, -1800 to 1800 */
        int x = 0, y = 0;
        sscanf(film_note, "%d,%d", &x, &y);
        memset(film_pad, 0, sizeof(film_pad));
        film_pad[0].type = 3, film_pad[0].code = 0, film_pad[0].value = x;
        film_pad[1].type = 3, film_pad[1].code = 1, film_pad[1].value = y;
        film_pad_count = 3, film_pad_at = 0; /* the third is the report's end */
        return;
    }
    for (size_t i = 0; i < sizeof(codes) / sizeof(*codes); i++) {
        if (codes[i].name != film_button) continue;
        memset(film_pad, 0, sizeof(film_pad));
        film_pad[0].type = EV_KEY, film_pad[0].code = codes[i].code, film_pad[0].value = 1;
        film_pad[1].type = EV_KEY, film_pad[1].code = codes[i].code, film_pad[1].value = 0;
        film_pad_count = 2, film_pad_at = 0;
    }
}

static long film_wait(struct pollfd *polls, u64 count, const struct timespec *timeout) {
    u64 end = timeout ? film_ms + (u64)timeout->sec * 1000 + (u64)timeout->nsec / 1000000 : ~0ULL;
    if (!film_script) return 0; /* tools/plumage/reader.c: no buttons, nothing is ever waiting */
#ifdef BIRD_KIT
    {   /* What the menu did since it last woke, up to asking to wait again. */
        u64 us = kit_us();
        if (!kit_first)
            kit_first = (u32)(us - kit_start);
        else if (us - kit_woke > 200 && kit_count < KIT_MOST) {
            kit_took[kit_count++] = (u32)(us - kit_woke);
            if (kit_view_due && kit_view_count < 64)
                kit_views[kit_view_count++] = (u32)(us - kit_woke), kit_view_due = 0;
        }
        film_ms = us / 1000;
        end = timeout ? film_ms + (u64)timeout->sec * 1000 + (u64)timeout->nsec / 1000000 : ~0ULL;
    }
#endif
    if (film_pad_at >= film_pad_count) {
        if (!film_button) film_read_script();
        if (film_due > end) {
            film_advance(end);
#ifdef BIRD_KIT
            kit_woke = kit_us();
#endif
            return 0;
        }
        film_advance(film_due > film_ms ? film_due : film_ms);
#ifdef BIRD_KIT
        kit_woke = kit_us();
        if (film_button == 'q') {
            kit_report();
            exit(0);
        }
#endif
        if (film_button == 'q') {
            /* FILM_COST=full|wave: compose once more, so that two runs' counted
             * instructions differ by one frame (README). */
            const char *cost = getenv("FILM_COST");
#ifdef LOOK_FILM_COST
            if (cost && !strcmp(cost, "full")) LOOK_FILM_COST(0);
            if (cost && !strcmp(cost, "wave")) LOOK_FILM_COST(1);
#else
            (void)cost;
#endif
            film_end();
            fprintf(stderr, "filmed %llu frames\n", (unsigned long long)film_frames);
            exit(0);
        }
        if (film_button == 'p' && film_marked &&
            fwrite(film_shown, 1, sizeof(film_shown), film_marked) != sizeof(film_shown)) exit(1);
        if (film_button == 'p')
            fprintf(stderr, "frame %llu %s\n", (unsigned long long)(film_frames - 1), film_note);
#ifdef BIRD_KIT
        if (film_button == 't') kit_view_due = 1;
#endif
        film_press();
        film_button = 0;
        if (film_level[0])
            for (u64 i = 0; i < count; i++)
                if (polls[i].fd == LEVEL_FD) {
                    polls[i].revents = POLLIN;
                    return 1;
                }
        if (!film_pad_count || film_pad_at >= film_pad_count) return 0;
    }
    for (u64 i = 0; i < count; i++)
        if (polls[i].fd == PAD_FD) {
            polls[i].revents = POLLIN;
            return 1;
        }
    return 0;
}

static long failed(void) { return -(long)errno; }
static int film_folder(long fd) { return fd == AT_FDCWD ? FILM_CWD : (int)fd; }

#ifdef __APPLE__
/* The menu walks one folder at a time to find collections. Keep the stream
 * until close and return one Linux directory entry with each read. */
static DIR *film_dir;
static long film_entry(int fd, unsigned char *out, size_t room) {
    if (!film_dir && !(film_dir = fdopendir(fd))) return failed();
    if (dirfd(film_dir) != fd) return -16;
    errno = 0;
    struct dirent *entry = readdir(film_dir);
    if (!entry) return failed();
    size_t n = strlen(entry->d_name) + 1, size = (19 + n + 7) & ~(size_t)7;
    if (size > room) return -22;
    memset(out, 0, size);
    out[16] = (unsigned char)size;
    out[17] = (unsigned char)(size >> 8);
    out[18] = entry->d_type;
    memcpy(out + 19, entry->d_name, n);
    return (long)size;
}
#endif

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3, long a4, long a5) {
    char one[512], two[512];
    long got;
    (void)a4, (void)a5;
    switch (number) {
    case 56: { /* openat */
        const char *path = (const char *)a1;
        int flags = 0;
        if (!strcmp(path, BIRD_DEVICE_INPUT_NODE)) return PAD_FD;
        if (!strcmp(path, "/dev/fb0")) return FB_FD;
        if (a2 & O_WRONLY) flags |= FILM_WRONLY;
        if (a2 & O_RDWR) flags |= FILM_RDWR;
        if (a2 & O_CREAT) flags |= FILM_CREAT;
        if (a2 & O_TRUNC) flags |= FILM_TRUNC;
        if (a2 & O_APPEND) flags |= FILM_APPEND;
        if (a2 & O_NONBLOCK) flags |= FILM_NONBLOCK;
        got = openat(film_folder(a0), film_path(path, one, sizeof(one)), flags, (int)a3);
        if (getenv("FILM_OPENS")) fprintf(stderr, "open %s %ld\n", path, got);
        return got < 0 ? failed() : got;
    }
    case 198: return a0 == 1 ? LEVEL_FD : -38;
    case 206: /* what the menu asks bird-chime to sound, for tools/showcase/sound.py */
        if (a0 != LEVEL_FD || a2 != 1 || !a4 || memcmp((const char *)a4 + 3, "bird-chime", 10)) return -38;
        fprintf(stderr, "chime %llu %c\n", (unsigned long long)film_frames, *(const char *)a1);
        return 1;
    case 200: return a0 == LEVEL_FD ? 0 : -38;
    case 57:
#ifdef __APPLE__
        if (film_dir && dirfd(film_dir) == a0) {
            got = closedir(film_dir);
            film_dir = NULL;
            return got < 0 ? failed() : got;
        }
#endif
        return a0 == PAD_FD || a0 == FB_FD || a0 == LEVEL_FD ? 0 : close((int)a0);
#ifdef __APPLE__
    case 61: return film_entry((int)a0, (void *)a1, (size_t)a2);
#else
    case 61: got = syscall(SYS_getdents64, (int)a0, (void *)a1, a2); return got < 0 ? failed() : got;
#endif
    case 62: got = lseek((int)a0, a1, (int)a2); return got < 0 ? failed() : got;
    case 63:
        if (a0 == PAD_FD) {
            if (film_pad_at >= film_pad_count) return -11;
            memcpy((void *)a1, &film_pad[film_pad_at++], sizeof(struct input_event));
            return sizeof(struct input_event);
        }
        if (a0 == LEVEL_FD) {
            long length = (long)strlen(film_level);
            if (!length) return -11;
            memcpy((void *)a1, film_level, (size_t)length);
            film_level[0] = 0;
            return length;
        }
        got = read((int)a0, (void *)a1, a2);
        return got < 0 ? failed() : got;
    case 64: got = write((int)a0, (const void *)a1, a2); return got < 0 ? failed() : got;
    case 67: got = pread((int)a0, (void *)a1, a2, a3); return got < 0 ? failed() : got;
    case 68: got = pwrite((int)a0, (const void *)a1, a2, a3); return got < 0 ? failed() : got;
    case 44: { /* fstatfs: a made-up 64 GB card, 38.2 GB of it free */
        unsigned long long *v = (void *)a1;
        v[1] = 32768, v[2] = 1953125, v[3] = v[4] = 1165771;
        return 0;
    }
    case 82: got = FILM_FSYNC((int)a0); return got < 0 ? failed() : got;
    case 34: return mkdirat(film_folder(a0), film_path((const char *)a1, one, sizeof(one)), (mode_t)a2) ? failed() : 0;
    case 35: return unlinkat(film_folder(a0), film_path((const char *)a1, one, sizeof(one)), 0) ? failed() : 0;
    case 276: /* renameat2, used to take a name only when it is free */
#ifdef __APPLE__
        if (a4 != 1) return -22;
        got = renameatx_np(film_folder(a0), film_path((const char *)a1, one, sizeof(one)),
                           film_folder(a2), film_path((const char *)a3, two, sizeof(two)), RENAME_EXCL);
#else
        got = syscall(SYS_renameat2, a0, film_path((const char *)a1, one, sizeof(one)),
                      a2, film_path((const char *)a3, two, sizeof(two)), a4, 0L);
#endif
        return got < 0 ? failed() : got;
    case 38:
        return renameat(film_folder(a0), film_path((const char *)a1, one, sizeof(one)), film_folder(a2),
                        film_path((const char *)a3, two, sizeof(two))) ? failed() : 0;
    case 29:
        if (a0 == FB_FD && a1 == 0x4600) {
            struct fb_var_screeninfo *v = (void *)a2;
            memset(v, 0, sizeof(*v));
            v->xres = v->xres_virtual = RG34XX_FB_WIDTH;
            v->yres = v->yres_virtual = RG34XX_FB_HEIGHT;
            v->bits_per_pixel = 32;
            v->red.offset = 16, v->green.offset = 8;
            v->red.length = v->green.length = v->blue.length = 8;
        } else if (a0 == FB_FD && a1 == 0x4602) {
            struct fb_fix_screeninfo *f = (void *)a2;
            memset(f, 0, sizeof(*f));
            f->type = FB_TYPE_PACKED_PIXELS, f->visual = FB_VISUAL_TRUECOLOR;
            f->xpanstep = f->ypanstep = 1;
            f->line_length = RG34XX_FB_STRIDE, f->smem_len = RG34XX_FB_BYTES;
        } else if (a0 == PAD_FD && (a1 & 0xffff) == 0x4518) {
            memset((void *)a2, 0, 96); /* no key is held, but for D */
            if (film_held) ((u8 *)a2)[BTN_DPAD_DOWN / 8] |= (u8)(1 << (BTN_DPAD_DOWN % 8));
        }
        return 0;
    case 73: return film_wait((void *)a0, a1, (const void *)a2);
    case 101: return 0;
    case 113: {
        struct timespec *t = (void *)a1;
#ifdef BIRD_KIT
        film_ms = kit_us() / 1000;
#endif
        u64 ms = film_ms;
        /* The evening of 2026-12-24, as the clock of the handheld would have it. */
        if (a0 == 0) ms += 1798143300ULL * 1000ULL;
        /* A film of several menus in turn: the hour goes on. */
        if (a0 == 0 && getenv("FILM_SINCE_MS")) ms += strtoull(getenv("FILM_SINCE_MS"), 0, 10);
        t->sec = ms / 1000, t->nsec = ms % 1000 * 1000000;
        return 0;
    }
    case 215: return 0;
    case 222:
#ifdef BIRD_KIT
        if (a4 == FB_FD) return (long)kit_screen;
#endif
        if (a4 == FB_FD) return (long)film_screen;
        got = (long)mmap(0, a1, PROT_READ, MAP_PRIVATE, (int)a4, 0);
        return got == -1 ? failed() : got;
    case 233: got = FILM_MADVISE((void *)a0, (size_t)a1, (int)a2); return got < 0 ? failed() : got;
    default: return -38;
    }
}

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "usage: film ROOT SCRIPT\n");
        return 2;
    }
    film_root = argv[1];
    film_script = fopen(argv[2], "r");
    if (!film_script) return 2;
    film_due = 1000;
#ifdef BIRD_KIT
    {
        const char *into_memory = getenv("KIT_RAM");
        int fd = into_memory ? -1 : open("/dev/fb0", O_RDWR);
        kit_screen = film_screen;
        if (!into_memory) {
            struct fb_fix_screeninfo fix;
            if (fd < 0 || ioctl(fd, 0x4602, &fix) || fix.line_length != RG34XX_FB_STRIDE ||
                (kit_screen = mmap(0, RG34XX_FB_BYTES, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0)) == MAP_FAILED) {
                fprintf(stderr, "kit: no screen of the expected size (KIT_RAM=1 runs without one)\n");
                return 1;
            }
        }
        atexit(kit_report); /* a menu that ends early still says what it took */
        kit_start = kit_us();
        film_due = kit_start / 1000 + 1000;
        film_ms = kit_start / 1000;
    }
#endif
    /* The menu's log goes where ours does; the pictures keep the real stdout. */
    film_video = fdopen(dup(1), "wb");
    if (getenv("FILM_FRAMES")) {
        film_list = fopen(getenv("FILM_FRAMES"), "w");
        if (!film_list) return 2;
        if (getenv("FILM_MARKED")) {
            film_marked = film_video;
            film_video = fopen("/dev/null", "wb");
            if (!film_video) return 2;
        }
    }
#ifdef BIRD_KIT /* only the report is wanted: the menu's own log is dropped */
    dup2(open("/dev/null", O_WRONLY), 2);
#else
    dup2(2, 1);
#endif
    int action = application();
    /* FILM_HOLD=ms: what stays on the screen while the chosen thing loads. */
    if (getenv("FILM_HOLD")) film_advance(film_ms + strtoull(getenv("FILM_HOLD"), 0, 10));
    film_end();
    fprintf(stderr, "menu left with %d after %llu frames\n", action, (unsigned long long)film_frames);
    return 0;
}
