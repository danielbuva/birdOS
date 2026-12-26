/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A still picture for the time switching off takes anyway (docs/POWER_OFF.md).
 * With -DBIRD_GOODBYE, bird-launcher.c is not the menu but a small program that
 * draws it and ends, so no start reads any of it: the supervisor runs it at
 * Shutdown, beside the switching off, which waits for nothing. PID 1 ends it
 * with everything else if it is still at it. No build ships it yet.
 *
 * A look with its own says LOOK_GOODBYE in its code and defines look_goodbye();
 * every other menu gets the plain one, so a new look needs no work. */

#include "goodbye-quail.generated.h"
#include "bird-label.h"
#include "bird-words.h"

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
    const char *word = goodbye_word;
    draw_text((RG34XX_FB_WIDTH - ((int)string_length(word) * 6 - 1) * 6) / 2, top + GOODBYE_QUAIL_H + 36, word, 6,
              palette.primary);
}

static void goodbye_draw(void) {
    goodbye_word = words_of("GOODBYE");
#ifdef LOOK_GOODBYE
    look_goodbye();
#elif defined(BIRD_LOOK)
    if (!look_startup())
        plain_goodbye();
#else
    plain_goodbye();
#endif
    framebuffer_barrier();
}

#ifndef BIRD_HOST_TEST
/* The word in the person's language. English needs no file. */
static void goodbye_language(void) {
    static const char folder[] = LIVE_STORAGE_ROOT "/bird-data/Bird/languages/";
    static char file[131072];
    const char *code = menu_setting[SETTING_LANGUAGE].choice[read_setting(SETTING_LANGUAGE)].value;
    char path[sizeof(folder) + 24U];
    if (!code[0]) return;
    (void)append_text(path, append_text(path, append_text(path, 0U, folder), code), ".birdlang");
    long size = read_small_file(path, file, sizeof(file));
    if (size > 0) (void)words_file(file, size);
}

__attribute__((noreturn, visibility("default"))) void _start(void) {
    if (open_fixed_framebuffer() < 0 || sys_ioctl(fb_fd, FBIOGET_VSCREENINFO, &fb_var) < 0 ||
        sys_ioctl(fb_fd, FBIOGET_FSCREENINFO, &fb_fix) < 0)
        sys_exit(1);
    configure_framebuffer_path();
#ifdef LOOK_GUEST /* an emulated screen of the same shape (tools/frontend/check.py) */
    if (fb_fix.line_length == RG34XX_FB_STRIDE && fb_var.bits_per_pixel == 32U)
        framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
#endif
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) sys_exit(1);
    fb = (volatile u8 *)sys_mmap(fb_fix.smem_len);
    if ((u64)fb >= (u64)-4095L) sys_exit(1);
    goodbye_language();
    goodbye_draw();
    sys_exit(0);
}
#endif
