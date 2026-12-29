/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The menu program a new card starts with in place of its theme (BIRD_WELCOME_FIRST,
 * apps/welcome/README.md): the welcome's own quail flies in while the card is made
 * ready. It is the menu with its picture held back, so the card is taken over exactly
 * as the menu takes it. Once the card is there:
 *
 *   the card has the welcome's mark    the welcome opens, when he has landed, and
 *                                      goes on with him sitting
 *   it has not (a start after that one)  the chosen theme's menu comes at once
 *
 * Either way the next menu is the theme the card was made with (Bird/state/start-look),
 * started from the card until themes.py has written it into the start. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define KIT_W ((int)RG34XX_FB_WIDTH)
#define KIT_H ((int)RG34XX_FB_HEIGHT)

#if __STDC_HOSTED__ /* the film (tools/look/film.c) has a C library */
#include <math.h>
#include <string.h>
#else
static inline float sqrtf(float x) { return __builtin_sqrtf(x); }
static inline float fabsf(float x) { return __builtin_fabsf(x); }
static inline float floorf(float x) { return __builtin_floorf(x); }
static inline float fminf(float a, float b) { return __builtin_fminf(a, b); }
static inline float fmaxf(float a, float b) { return __builtin_fmaxf(a, b); }

/* Within 0.00001 of the library's, which is far below one pixel of him. */
static float sinf(float x) {
    float turns = x * 0.15915494309f, y, y2;
    turns -= floorf(turns + 0.5f);
    if (turns > 0.25f) turns = 0.5f - turns;
    if (turns < -0.25f) turns = -0.5f - turns;
    y = turns * 6.28318530718f;
    y2 = y * y;
    return y * (1 + y2 * (-0.16666667f + y2 * (0.0083333310f + y2 * (-0.00019840874f + y2 * 2.7525562e-6f))));
}
static inline float cosf(float x) { return sinf(x + 1.57079632679f); }

void *memset(void *to, int byte, size_t count) {
    u8 *out = to;
    while (count--) *out++ = (u8)byte;
    return to;
}
void *memcpy(void *to, const void *from, size_t count) {
    u8 *out = to;
    const u8 *in = from;
    while (count--) *out++ = *in++;
    return to;
}
#endif

/* He is drawn here, and what changed goes to the panel: fb is the held menu's. */
static uint32_t welcome_canvas[KIT_W * KIT_H];
static uint32_t *kit_canvas(void) { return welcome_canvas; }
static void kit_changed(int x, int y, int w, int h) {
    if (!welcome_screen) return;
    for (int row = y; row < y + h; row++) {
        volatile u32 *to = (volatile u32 *)(welcome_screen + (u64)row * RG34XX_FB_STRIDE);
        for (int column = x; column < x + w; column++) to[column] = welcome_canvas[row * KIT_W + column];
    }
}

#define QUAIL_BARE
#include "../apps/welcome/quail3d.h"

/* Where the welcome's first line is said from (spots[CENTRE] in welcome.c). */
#define WELCOME_PERCH_X 360
#define WELCOME_PERCH_Y 236
/* Tells the welcome that he is sitting there already (supervisor.sh run_welcome). */
#define WELCOME_LANDED "/run/bird/welcome-landed"
#define WELCOME_LOOK MENU_DIM_SETTING_DIRECTORY "/start-look"
#define WELCOME_ON 13 /* the exit that only asks for the next menu */

static void welcome_fly_begin(void) {
    for (u32 i = 0U; i < KIT_W * KIT_H; i++) welcome_canvas[i] = WELCOME_BACK;
    quail_do(QUAIL_FLY_IN, WELCOME_PERCH_X, WELCOME_PERCH_Y, (int64_t)boot_ms());
}

static int welcome_landed(void) { return !welcome_screen || !q.flying; }

/* Draws him where he is now. Milliseconds until he wants drawing again. */
static __attribute__((noinline)) u64 welcome_fly(void) {
    int wait = quail_draw((int64_t)boot_ms());
    return wait < 0 ? (u64)-1 : (u64)wait;
}

/* The next menu names itself in the marker of the first frame, which the supervisor
 * reads when this one ends: the theme the card was made with, or ours. */
static __attribute__((noinline, minsize)) void welcome_name_next(void) {
    char look[40];
    long count = read_small_file(WELCOME_LOOK, look, sizeof(look));
    u32 length = 0U;
    long fd;
    while ((long)length < count &&
           ((look[length] >= 'a' && look[length] <= 'z') || (look[length] >= '0' && look[length] <= '9') ||
            look[length] == '-'))
        length++;
    fd = fixed_create(FIRST_FRAME_MARKER, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return;
    if (length) {
        look[length++] = '\n';
        sys_write((int)fd, look, length);
    }
    sys_close((int)fd);
}

/* The welcome is about to open. */
static __attribute__((noinline, minsize)) void welcome_leave_word(void) {
    long fd = fixed_create(WELCOME_LANDED, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd >= 0) sys_close((int)fd);
    welcome_name_next();
}

/* Top of every turn of the event loop, while he flies. The exit to take, or none. */
static __attribute__((noinline, minsize)) int welcome_turn(void) {
    if (!storage_ready) return ACTION_NONE;
    if (welcome_due) return ACTION_NONE; /* it opens when he has landed */
    welcome_name_next();
    return WELCOME_ON;
}
