/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What every look may use. Part of bird-launcher.c, included before the look's
 * own code (bird-look.h). */

/* A look's picture at Shutdown (bird-goodbye.h): what it shows before the
 * buttons work, in its own colours and shapes, and one word in its own
 * lettering. In that program a name the look writes is the word too. */
/* Whether a text with small letters in it is one of the menu's translated words
 * with a mark, not a name that came with its own small letters: a translated
 * word is mostly capitals. */
static inline int look_marked(const char *text) {
    int capitals = 0, small = 0, yes = 0;
    if (!language || language == LANGUAGE_UNKNOWN) return 0;
    for (; *text; text++) {
        capitals += *text >= 'A' && *text <= 'Z';
        small += *text >= 'a' && *text <= 'z';
        yes |= text[0] == 'S' && (text[1] == 'g' || text[1] == 'o');
    }
    /* "SÍ" and "SÌ" are one capital and one code, as "No" already cased is */
    return capitals > small || (yes && capitals == 1 && small == 1);
}

/* Whether a byte says this text is in the menu's own letters: every one of the
 * menu's words has a byte from 1 to 31, a narrow letter or the first of two.
 * Higher bytes alone are a look's own UTF-8, an arrow or a middle dot. */
static inline int look_menu_byte(char c) { return menu_glyphs && (u8)(c - 1) < 31U; }

/* A system's name, which the card keeps in capitals, as its maker writes it:
 * a word with a figure or in the list below keeps that spelling, any other is
 * a capital and small letters. */
static __attribute__((unused, noinline, minsize)) const char *look_system_name(const char *name,
                                                                             char *out, u32 size) {
    static const char spelled[] = "CD CPC CPS DOS DS HBMAME II III MAME MSX NAOMI NES PC PET PSP "
                                  "RPG SNES ST ZX ColecoVision FinalBurn ONScripter OpenBOR "
                                  "PlayStation ScummVM SuperGrafx WonderSwan ";
    u32 length = 0U;
    for (; name[length]; length++)
        if ((name[length] >= 'a' && name[length] <= 'z') || look_menu_byte(name[length]) ||
            length + 1U >= size)
            return name; /* someone's own spelling, or too long to change */
    for (u32 word = 0U, end; word < length; word = end + 1U) {
        int figure = 0;
        for (end = word; end < length && name[end] != ' '; end++)
            figure |= name[end] >= '0' && name[end] <= '9';
        for (u32 i = word; i < end; i++)
            out[i] = !figure && i > word && name[i] >= 'A' && name[i] <= 'Z' && name[i - 1U] != '-'
                         ? (char)(name[i] + 32) : name[i];
        out[end] = name[end];
        for (const char *w = spelled; *w; w++) {
            u32 n = 0U;
            while (word + n < end && (w[n] & ~32) == name[word + n]) n++;
            if (word + n == end && w[n] == ' ') {
                for (u32 i = 0U; i < n; i++) out[word + i] = w[i];
                break;
            }
            while (*w != ' ') w++;
        }
    }
    out[length] = 0;
    return out;
}

/* A translation writes its accented capitals as a to y (ACCENTED in
 * generate-launcher-menu.py). Writes the letter a look shows for one, as UTF-8:
 * a capital at the start of a word, else small. 0: c is not one. */
static inline int look_accented(char c, int first, char *out) {
    static const u8 accented[] = {0xc1, 0xc0, 0xc2, 0xc3, 0xc9, 0xca, 0xcd, 0xd3, 0xd4, 0xd5, 0xda,
                                  0xd1, 0xc7, 0xc8, 0xcc, 0xd2, 0xd9, 0xc4, 0xd6, 0xdc, 0xcb, 0xce,
                                  0xcf, 0xdb};
    if (c < 'a' || c - 'a' >= (int)sizeof(accented)) return 0;
    out[0] = (char)0xc3;
    out[1] = (char)((accented[c - 'a'] + (first ? 0 : 0x20)) - 0x40);
    return 1;
}

/* A label a look draws as it comes, in capitals: with its marked letters as
 * UTF-8, for lettering that has them. */
static inline const char *look_said(const char *text) {
    static char said[192];
    u32 n = 0U;
    if (!look_marked(text)) return text;
    for (u32 at = 0U; text[at] && n + 2U < sizeof(said); at++)
        if (look_accented(text[at], 1, said + n)) n += 2U;
        else said[n++] = text[at];
    said[n] = 0;
    return said;
}

#ifdef BIRD_GOODBYE
#define LOOK_SAYS(name) ((name)[1] >= 'a' ? goodbye_title() : goodbye_word)
/* A corner too small for the word stays empty, and the word goes in the middle. */
#define LOOK_UNSAID(name) ""
/* "GOODBYE" as "Goodbye", for lettering that has small letters. */
static __attribute__((unused)) const char *goodbye_title(void) {
    static char title[48];
    u32 i = 0U;
    for (u32 at = 0U; goodbye_word[at] && i < sizeof(title) - 2U; at++) {
        char c = goodbye_word[at];
        if (look_accented(c, !i, title + i)) {
            i += 2U;
            continue;
        }
        title[i] = i && c >= 'A' && c <= 'Z' ? (char)(c + 32) : c;
        i++;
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
