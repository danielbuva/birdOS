/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The volume and brightness bar over the menu (docs/MENU.md, The level bar).
 * Part of bird-launcher.c. bird-fixed-controls owns the keys and the levels and
 * says the new one in a datagram. Like the quick panel the bar is drawn on the
 * screen while all other drawing goes to a copy, which is brought to the screen
 * around the bar, so every look has it without knowing about it. A button takes
 * it away at once and then does what it does. Hidden it costs one idle socket.
 * A small message uses the same copy (bird-toast.h). */

#include "bird-level-draw.h"

#define LEVEL_SHOW_MS 1200U
#define LEVEL_SOCKET "bird-menu-level"

/* A look whose title is at the top says in its look.h how far down the bar goes. */
#ifndef LOOK_LEVEL_Y
#define LOOK_LEVEL_Y BIRD_LEVEL_TOP
#endif

static int level_fd = -1; /* -2: none could be made */
static u64 level_until_ms;
static struct quick_rect level_at;

static __attribute__((noinline, minsize)) void level_open(void) {
    /* An abstract name: a zero, then its bytes. The end that C adds isn't sent. */
    static const struct { u16 family; char name[sizeof(LEVEL_SOCKET) + 1]; } address = {
        1, "\0" "bird-menu-level"};
    int fd = (int)sys_socket(1, 2 | O_CLOEXEC | O_NONBLOCK, 0);
    level_fd = -2;
    if (fd < 0) return;
    if (syscall6(200, fd, (long)&address, 2 + sizeof(LEVEL_SOCKET), 0, 0, 0) < 0)
        sys_close(fd);
    else
        level_fd = fd;
}

static void toast_compose(void);
static void toast_settle(void);
static void toast_clear(void);
static void page_take(void);
static u8 toast_look; /* another program's message may lie in the file */
static u64 toast_look_ms;

/* Everything but the bar goes from the copy to the screen, if something was drawn. */
static __attribute__((noinline)) void level_present(void) {
    volatile u32 *to = (volatile u32 *)saver_display;
    if (!level_owns || !framebuffer_drawn) return;
    if (level_up == LEVEL_TOAST) toast_settle();
    const u32 wide = RG34XX_FB_WIDTH, y0 = (u32)level_at.y0, y1 = (u32)level_at.y1, x1 = (u32)level_at.x1;
    copy_pixels(to, saver_hold, y0 * wide);
    for (u32 row = y0 * wide; row < y1 * wide; row += wide) {
        copy_pixels(to + row, saver_hold + row, (u32)level_at.x0);
        copy_pixels(to + row + x1, saver_hold + row + x1, wide - x1);
    }
    copy_pixels(to + y1 * wide, saver_hold + y1 * wide, (RG34XX_FB_HEIGHT - y1) * wide);
    if (level_up == LEVEL_TOAST) toast_compose();
    framebuffer_barrier();
    framebuffer_drawn = 0U;
}

/* From here on all drawing goes to the copy. */
static __attribute__((noinline, minsize)) void level_own(u32 what) {
    saver_display = fb;
    fb = (volatile u8 *)saver_hold;
    level_owns = 1U;
    level_up = (u8)what;
    framebuffer_drawn = 0U;
}

/* What the bar covered, as the screen is now without it. */
static __attribute__((noinline, minsize)) void level_uncover(void) {
    for (int y = level_at.y0; y < level_at.y1; y++)
        for (int x = level_at.x0; x < level_at.x1; x++)
            ((volatile u32 *)saver_display)[y * (int)RG34XX_FB_WIDTH + x] =
                saver_hold[y * (int)RG34XX_FB_WIDTH + x];
}

static __attribute__((noinline, minsize)) void level_release(void) {
    level_up = 0;
    if (level_owns) {
        level_owns = 0;
        fb = saver_display;
        copy_screen((volatile u32 *)fb, saver_hold);
        discard_pages(saver_hold, sizeof(saver_hold));
    } else {
        level_uncover();
        /* The bar lay over the panel: what was under it is the panel again. */
        if (saver == SAVER_PANEL && !quick_screen) quick_draw(1);
    }
    framebuffer_barrier();
}

static __attribute__((noinline, minsize)) void level_hide(void) {
    if (level_up == LEVEL_BAR) level_release();
}

/* Before something else takes the whole screen. */
static __attribute__((noinline, minsize)) void level_clear(void) {
    level_hide();
    toast_clear();
}

static void level_rect(void *to, int x, int y, int w, int h, unsigned colour) {
    (void)to;
    rectangle(x, y, w, h, colour);
}

/* LOOK_LEVEL_COLOURS in a look.h: back, edge, filled, empty, sign and number.
 * Else the look's quick panel colours, else a neutral dark bar. */
static __attribute__((noinline, minsize)) void level_colours(struct bird_level_colours *c) {
#ifdef LOOK_LEVEL_COLOURS
    *c = (struct bird_level_colours){LOOK_LEVEL_COLOURS};
#elif defined LOOK_PANEL_DRAWS && !defined LOOK_PANEL_WHEN
    *c = (struct bird_level_colours){0x101216U, 0x3a4048U, 0xf4f7faU, 0x3a4048U, 0xf4f7faU};
#else
    struct quick_style s;
    quick_style_now(&s);
    *c = (struct bird_level_colours){s.back, s.edge_px ? s.edge : s.lit, s.lit,
                                     quick_mix(s.text, s.back, 4U), s.text};
#endif
}

/* The next thing drawn over the menu goes to the screen, all else to a copy
 * that is brought there around it. Also the strip of moving things
 * (bird-move.h). */
static __attribute__((noinline, minsize)) void level_take(void) {
    if (saver == SAVER_PICTURE) stop_saver();
    toast_clear();
    if (level_up) {
        level_uncover();
    } else if (!saver) {
        finish_slide();
        clip_stop();
        copy_screen(saver_hold, (volatile u32 *)fb);
        level_own(LEVEL_BAR);
    }
    level_up = LEVEL_BAR;
}

static __attribute__((noinline, minsize)) void level_show(u32 kind, u32 percent) {
    volatile u8 *hold;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) return;
    /* Menu is held for a volume key: letting go does nothing. */
    menu_cancel();
    level_take();
    level_until_ms = boot_ms() + LEVEL_SHOW_MS;
    menu_dim_deadline_ms = 0U;
    hold = fb;
    fb = saver_display;
#ifdef LOOK_LEVEL
    if (level_owns) { /* a panel or a page of details gets the plain bar */
        struct level_view v = {(u8)kind, (u8)percent, saver_hold};
        level_at = look_level(&v);
    } else
#endif
    {
        struct bird_level_colours colours;
        level_colours(&colours);
        level_at = (struct quick_rect){((int)RG34XX_FB_WIDTH - BIRD_LEVEL_W) / 2, LOOK_LEVEL_Y,
                                       ((int)RG34XX_FB_WIDTH + BIRD_LEVEL_W) / 2,
                                       LOOK_LEVEL_Y + BIRD_LEVEL_H};
        bird_level_draw(level_rect, 0, level_at.x0, level_at.y0, (int)kind, percent, &colours);
    }
    fb = hold;
    framebuffer_barrier();
}

/* "Volume 40" or "Brightness 40". Several that wait are one bar, the newest.
 * "Notice": another program left a message (bird-toast.h). "Page": the page it
 * fills has changed (bird-page.h). */
static __attribute__((noinline, minsize)) void level_receive(void) {
    char text[24];
    long got, last = 0;
    char kept[sizeof(text)];
    while ((got = sys_read(level_fd, text, sizeof(text) - 1U)) > 0) {
        if (text[0] == 'N') toast_look = 1U, toast_look_ms = 0U;
        else if (text[0] == 'P') page_take();
        else for (last = 0; last < got; last++) kept[last] = text[last];
    }
    if (!last) return;
    u32 percent = 0U, at = 0U;
    while (at < (u32)last && kept[at] != ' ') at++;
    for (at++; at < (u32)last && kept[at] >= '0' && kept[at] <= '9'; at++)
        percent = percent * 10U + (u32)(kept[at] - '0');
    /* "Is 40" answers the quick panel's Volume row: no bar. */
    if (kept[0] == 'V' || kept[0] == 'I') quick_level_told(1, percent > 100U ? 100U : percent);
    else if (kept[0] == 'B') quick_level_told(0, 0U);
    if (kept[0] == 'V' || kept[0] == 'B')
        level_show(kept[0] == 'B' ? BIRD_LEVEL_BRIGHTNESS : BIRD_LEVEL_VOLUME,
                   percent > 100U ? 100U : percent);
}

static __attribute__((noinline, minsize)) u64 level_poll_timeout(u64 timeout_ms) {
    u64 now, wait;
    if (level_up != LEVEL_BAR) return timeout_ms;
    now = boot_ms();
    wait = level_until_ms > now ? level_until_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}
