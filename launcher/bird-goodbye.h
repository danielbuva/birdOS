/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A still picture for the time switching off takes anyway (docs/POWER_OFF.md).
 * A look with its own says LOOK_GOODBYE in its code and defines look_goodbye();
 * every other menu gets the plain one, so a new look needs no work. Only with
 * -DBIRD_GOODBYE, which no build passes yet. Part of bird-launcher.c.
 *
 * A process of its own draws it, beside the switching off, which therefore
 * waits for nothing. PID 1 ends it with everything else if it is still at it. */

#include "goodbye-quail.generated.h"

/* Tells the supervisor to leave the light on (supervisor.sh, request_poweroff). */
#define GOODBYE_MARKER "/run/bird/goodbye-drawn"

static void plain_goodbye(void) {
    struct launcher_palette palette;
    load_launcher_palette(&palette);
    rectangle(0, 0, RG34XX_FB_WIDTH, RG34XX_FB_HEIGHT, palette.menu_panel);
    const int left = (RG34XX_FB_WIDTH - GOODBYE_QUAIL_W) / 2, top = 92;
    u32 at = 0U;
    for (u32 i = 0U; i < sizeof(goodbye_quail_runs); i += 2U) {
        u32 value = goodbye_quail_palette[goodbye_quail_runs[i]];
        u32 alpha = (value >> 24) + (value >> 31), count = goodbye_quail_runs[i + 1U];
        for (; count; count--, at++) {
            if (!alpha) continue;
            volatile u32 *to = (volatile u32 *)(fb + (u64)(u32)(top + (int)(at / GOODBYE_QUAIL_W)) *
                                                         RG34XX_FB_STRIDE) +
                               left + (int)(at % GOODBYE_QUAIL_W);
            u32 under = palette.menu_panel, keep = 256U - alpha;
            *to = ((((under & 0xff00ffU) * keep + (value & 0xff00ffU) * alpha) >> 8) & 0xff00ffU) |
                  ((((under & 0x00ff00U) * keep + (value & 0x00ff00U) * alpha) >> 8) & 0x00ff00U);
        }
    }
    const char *word = menu_word[WORD_GOODBYE];
    draw_text((RG34XX_FB_WIDTH - ((int)string_length(word) * 6 - 1) * 6) / 2, top + GOODBYE_QUAIL_H + 36, word, 6,
              palette.primary);
}

static void goodbye_draw(void) {
#ifdef LOOK_GOODBYE
    look_goodbye();
#else
    plain_goodbye();
#endif
    framebuffer_barrier();
}

/* Never waited for. Without a process of its own there is no picture, and the
 * light goes out at once as it always did. */
static void goodbye(void) {
    long child, fd;
#ifdef LOOK_GUEST /* an emulated screen of the same shape (tools/frontend/check.py) */
    if (fb_fix.line_length == RG34XX_FB_STRIDE && fb_var.bits_per_pixel == 32U)
        framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
#endif
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) return;
    fixed_unlink(GOODBYE_MARKER);
    child = syscall6(220 /* clone */, 17 /* SIGCHLD: a plain fork */, 0, 0, 0, 0, 0);
    if (!child) {
        goodbye_draw();
        sys_exit(0);
    }
    if (child < 0) return;
    fd = fixed_create(GOODBYE_MARKER, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd >= 0) sys_close((int)fd);
}
