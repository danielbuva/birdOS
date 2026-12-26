/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What every look may use. Part of bird-launcher.c, included before the look's
 * own code (bird-look.h). */

/* A look's picture at Shutdown (bird-goodbye.h): what it shows before the
 * buttons work, in its own colours and shapes, and one word in its own
 * lettering. In that program a name the look writes is the word too. */
#ifdef BIRD_GOODBYE
#define LOOK_SAYS(name) ((name)[1] >= 'a' ? goodbye_title() : goodbye_word)
/* A corner too small for the word stays empty, and the word goes in the middle. */
#define LOOK_UNSAID(name) ""
/* "GOODBYE" as "Goodbye", for lettering that has small letters. */
static __attribute__((unused)) const char *goodbye_title(void) {
    static char title[48];
    u32 i = 0U;
    for (; goodbye_word[i] && i < sizeof(title) - 1U; i++) {
        char c = goodbye_word[i];
        title[i] = i && c >= 'A' && c <= 'Z' ? (char)(c + 32) : c;
    }
    title[i] = 0;
    return title;
}
/* The screen into a look's own back buffer, and back. */
static __attribute__((unused)) void goodbye_take(u32 *to) {
    for (u32 y = 0U; y < RG34XX_FB_HEIGHT; y++)
        for (u32 x = 0U; x < RG34XX_FB_WIDTH; x++)
            to[y * RG34XX_FB_WIDTH + x] = ((volatile u32 *)(fb + (u64)y * RG34XX_FB_STRIDE))[x];
}
static __attribute__((unused)) void goodbye_give(const u32 *from) {
    for (u32 y = 0U; y < RG34XX_FB_HEIGHT; y++)
        for (u32 x = 0U; x < RG34XX_FB_WIDTH; x++)
            ((volatile u32 *)(fb + (u64)y * RG34XX_FB_STRIDE))[x] = from[y * RG34XX_FB_WIDTH + x];
}
/* No hints follow, so their strip takes the colour above it. */
static __attribute__((unused)) void goodbye_foot(u32 from) {
    for (u32 y = from; y < RG34XX_FB_HEIGHT; y++)
        for (u32 x = 0U; x < RG34XX_FB_WIDTH; x++)
            ((volatile u32 *)(fb + (u64)y * RG34XX_FB_STRIDE))[x] =
                ((volatile u32 *)(fb + (u64)(from - 1U) * RG34XX_FB_STRIDE))[x];
}
#else
#define LOOK_SAYS(name) name
#define LOOK_UNSAID(name) name
#endif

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
#ifdef LOOK_LEVEL
/* The volume bar is the look's own drawing. */
#include "bird-quick-style.h"
static struct quick_rect look_level(const struct level_view *v);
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
