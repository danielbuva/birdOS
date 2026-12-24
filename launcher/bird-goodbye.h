/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A still picture for the time switching off takes anyway (docs/POWER_OFF.md).
 * A look with its own says LOOK_GOODBYE in its code and defines look_goodbye();
 * every other menu gets the plain one, so a new look needs no work. Only with
 * -DBIRD_GOODBYE, which no build passes yet. Part of bird-launcher.c. */

#include "goodbye-quail.generated.h"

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
    draw_text((RG34XX_FB_WIDTH - (7 * 6 - 1) * 6) / 2, top + GOODBYE_QUAIL_H + 36, "GOODBYE", 6, palette.primary);
}

static void goodbye(void) {
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) return;
#ifdef LOOK_GOODBYE
    look_goodbye();
#else
    plain_goodbye();
#endif
    framebuffer_barrier();
}
