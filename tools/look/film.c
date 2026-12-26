/* SPDX-License-Identifier: GPL-2.0-or-later
 * Runs a look, with the real menu, on a computer: a pretend handheld with a folder for
 * its card, a pad that presses a script of buttons and a clock that only moves
 * while the menu waits. Writes each 1/30 s of the screen to stdout (bgr0,
 * 720x480). Order, looks and behaviour are the menu's own; times say nothing
 * about a handheld.
 *
 * usage: film ROOT SCRIPT | ffmpeg -f rawvideo -pix_fmt bgr0 -s 720x480 -r 30 -i - OUT.mp4
 * ROOT holds storage/, sys/ and so on. SCRIPT has lines "WAIT_MS BUTTON": u d l r
 * a b x y m (Menu) s (Start) t (Select) L R, Z C (L2 R2), D holds Down until ^, "." only waits, "p NAME" waits and notes the frame,
 * G: the game that was left has closed (bird-closing.h), "N notice 3000 box-art-finished": another
 * program has something to say (bird-notice.h), W: the lid opens after a sleep (bird-standby),
 * "V 40" and "S 40" are the volume and brightness keys' word to the menu. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#if !defined(BIRD_LOOK) && !defined(FILM_PLAIN) /* cc -DBIRD_LOOK='"NAME/look.h"', or -DFILM_PLAIN for ours */
#define BIRD_LOOK "xmbird/look.h"
#endif
#define BIRD_NO_HOME_NOTE 1
#include "../../launcher/bird-launcher.c"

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

static const char *film_path(const char *path, char *out, size_t size) {
    if (path[0] != '/' || !strncmp(path, film_root, strlen(film_root))) return path;
    snprintf(out, size, "%s%s", film_root, path);
    return out;
}

static void film_advance(u64 to) {
    while (film_frames * 1000 / 30 + 1000 <= to) {
        if (film_frames * 1000 / 30 + 1000 >= film_ms) film_ms = film_frames * 1000 / 30 + 1000;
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
        snprintf(film_note, sizeof(film_note), "%s", button[0] == 'p' || button[0] == 'j' || button[0] == 'V' || button[0] == 'S' || button[0] == 'N' ? name : "");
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
    if (film_pad_at >= film_pad_count) {
        if (!film_button) film_read_script();
        if (film_due > end) {
            film_advance(end);
            return 0;
        }
        film_advance(film_due > film_ms ? film_due : film_ms);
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
            fflush(film_video);
            fprintf(stderr, "filmed %llu frames\n", (unsigned long long)film_frames);
            exit(0);
        }
        if (film_button == 'p')
            fprintf(stderr, "frame %llu %s\n", (unsigned long long)(film_frames - 1), film_note);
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

extern int *__errno_location(void);
static long failed(void) { return -(long)*__errno_location(); }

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
        if (a2 & O_WRONLY) flags |= 1;
        if (a2 & O_RDWR) flags |= 2;
        if (a2 & O_CREAT) flags |= 0100;
        if (a2 & O_TRUNC) flags |= 01000;
        if (a2 & O_NONBLOCK) flags |= 04000;
        got = openat((int)a0, film_path(path, one, sizeof(one)), flags, (int)a3);
        if (getenv("FILM_OPENS")) fprintf(stderr, "open %s %ld\n", path, got);
        return got < 0 ? failed() : got;
    }
    case 198: return a0 == 1 ? LEVEL_FD : -38;
    case 200: return a0 == LEVEL_FD ? 0 : -38;
    case 57: return a0 == PAD_FD || a0 == FB_FD || a0 == LEVEL_FD ? 0 : close((int)a0);
    case 61: got = syscall(SYS_getdents64, (int)a0, (void *)a1, a2); return got < 0 ? failed() : got;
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
    case 82: return 0;
    case 35: return unlinkat((int)a0, film_path((const char *)a1, one, sizeof(one)), 0) ? failed() : 0;
    case 38: case 276:
        return renameat((int)a0, film_path((const char *)a1, one, sizeof(one)), (int)a2,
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
        u64 ms = film_ms;
        /* The evening of 2026-12-24, as the clock of the handheld would have it. */
        if (a0 == 0) ms += 1798143300ULL * 1000ULL;
        t->sec = ms / 1000, t->nsec = ms % 1000 * 1000000;
        return 0;
    }
    case 215: return 0;
    case 222:
        if (a4 == FB_FD) return (long)film_screen;
        got = (long)mmap(0, a1, PROT_READ, MAP_PRIVATE, (int)a4, 0);
        return got == -1 ? failed() : got;
    case 233: return 0;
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
    /* The menu's log goes where ours does; the pictures keep the real stdout. */
    film_video = fdopen(dup(1), "wb");
    dup2(2, 1);
    int action = application();
    /* FILM_HOLD=ms: what stays on the screen while the chosen thing loads. */
    if (getenv("FILM_HOLD")) film_advance(film_ms + strtoull(getenv("FILM_HOLD"), 0, 10));
    fflush(film_video);
    fprintf(stderr, "menu left with %d after %llu frames\n", action, (unsigned long long)film_frames);
    return 0;
}
