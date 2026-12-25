/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What every look may use. Part of bird-launcher.c, included before the look's
 * own code (bird-look.h). */

/* 0: this framebuffer is not the handheld's. LOOK_GUEST takes an emulated
 * screen of the same shape, for tools/frontend/check.py. */
static int look_screen(void) {
#ifdef LOOK_GUEST
    if (fb_fix.line_length == RG34XX_FB_STRIDE && fb_var.bits_per_pixel == 32U)
        framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
#endif
    return framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888;
}

/* Whether a look may move by itself: not before the card is open. Built with
 * -DLOOK_ANIMATE_AFTER_APPS, also not before applications are ready, so that the
 * two can be measured against each other. The hold ends by itself after
 * LOOK_HOLD_MS in a start that never gets there. */
#ifdef LOOK_ANIMATE_AFTER_APPS
#define LOOK_APPS_READY "/run/bird/application-contract-ready"
#define LOOK_CHECK_MS 100U
#define LOOK_HOLD_MS 10000U
static u64 look_check_ms, look_hold_end_ms;
static int look_apps_ready;

static int look_may_animate(void) { return look_apps_ready; }

/* From look_poll_timeout: wake to look again. */
static u64 look_hold_timeout(u64 now, u64 timeout_ms) {
    u64 wait;
    if (!storage_ready || look_apps_ready) return timeout_ms;
    wait = look_check_ms > now ? look_check_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* From look_service. 1 once: the hold has just ended. */
static int look_hold_over(u64 now) {
    long fd;
    if (!storage_ready || look_apps_ready || now < look_check_ms) return 0;
    look_check_ms = now + LOOK_CHECK_MS;
    if (!look_hold_end_ms) look_hold_end_ms = now + LOOK_HOLD_MS;
    fd = fixed_open(LOOK_APPS_READY, O_RDONLY);
    if (fd >= 0) sys_close((int)fd);
    else if (now < look_hold_end_ms) return 0;
    look_apps_ready = 1;
    return 1;
}
#else
static int look_may_animate(void) { return storage_ready; }
static u64 look_hold_timeout(u64 now, u64 timeout_ms) { (void)now; return timeout_ms; }
static int look_hold_over(u64 now) { (void)now; return 0; }
#endif

#ifdef LOOK_PANEL_DRAWS
/* The look draws the whole quick panel itself. */
#include "bird-quick-style.h"
static struct quick_rect look_panel_draw(const struct quick_view *v);
#endif
#ifdef LOOK_PANEL_SURPRISE
/* Under the menu lock the panel is one thing: a random favorite. */
#include "bird-quick-style.h"
static struct quick_rect look_panel_surprise(void);
#endif
#ifdef LOOK_PANEL
/* The quick panel in the look's own colours and letters. */
#include "bird-quick-style.h"
static void look_panel(struct quick_style *s);
static int look_panel_glyph(int small, u8 c, struct quick_glyph *g);

/* A letter of a font as xmbird made them: a byte of cover a pixel, `top` from
 * the top of a line whose middle is 55 hundredths of the ascent below. */
#define QUICK_XMB_GLYPH(g, glyphs, bits, ascent, c)                                      \
    do {                                                                                 \
        const struct xmb_glyph *of = &(glyphs)[(u32)(c) - 32U];                          \
        if ((c) < 32 || (c) > 126) return 0;                                             \
        *(g) = (struct quick_glyph){(bits) + of->at, 0, of->width, of->height, of->left, \
                                    of->top - (ascent) * 55 / 100 - 2, of->advance};     \
        return 1;                                                                        \
    } while (0)
#endif
