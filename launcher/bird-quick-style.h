/* SPDX-License-Identifier: GPL-2.0-or-later */
/* How the quick panel is drawn (bird-quick.h). Without a look's say it is the
 * in-game menu's shape and colours in the menu's own letters. A look that wants
 * its own defines LOOK_PANEL in its look.h and, in its code:
 *
 *   static void look_panel(struct quick_style *s);
 *       changes what it likes in the default style, read at each draw
 *   static int look_panel_glyph(int small, u8 c, struct quick_glyph *g);
 *       a letter of its own, for the rows and title or for the hints below.
 *       0: it has none, and that whole text is in the menu's letters.
 *
 * A look that draws the whole panel in its own character defines LOOK_PANEL_DRAWS
 * instead, and in its code:
 *
 *   static struct quick_rect look_panel_draw(const struct quick_view *v);
 *       the whole panel, on fb, which holds the screen as it was before the
 *       panel, in ordinary memory: at opening and after every press in it. It
 *       answers where the panel is, and only that goes to the screen */
#ifndef BIRD_QUICK_STYLE_H
#define BIRD_QUICK_STYLE_H

/* n sixteenths of a colour over another one. */
static inline u32 quick_mix(u32 colour, u32 behind, u32 n) {
    return (((colour & 0xff00ffU) * n + (behind & 0xff00ffU) * (16U - n)) >> 4 & 0xff00ffU) |
           (((colour & 0x00ff00U) * n + (behind & 0x00ff00U) * (16U - n)) >> 4 & 0x00ff00U);
}

struct quick_style {
    u32 back;             /* the box */
    u32 edge;             /* its border, edge_px wide */
    u32 title_bar;        /* behind the title; the same as back for none */
    u32 title;            /* the title and the battery */
    u32 line;             /* under the title; the same as back for none */
    u32 text;             /* a row */
    u32 lit, lit_ink;     /* the chosen row */
    u32 lit_bar;          /* a stroke at its left; the same as lit for none */
    u32 quiet;            /* a value, and the hint words */
    u32 badge, badge_ink; /* the button before a hint; badge as back: no shape */
    u16 width;
    u8 row_h, edge_px;
    u8 title_h, foot_h, button; /* the badge's height and width */
    u8 radius, row_radius, badge_radius;
    u8 letters; /* 0: capitals, 1: Title Case, 2: small */
};

#define QUICK_RANDOM 0U       /* the other rows are nodes of the menu */
#define QUICK_BRIGHTNESS 255U
#define QUICK_WAY_BACK 254U   /* a theme's look: back to the built-in menu */
#define QUICK_MUSIC 253U      /* while something plays (docs/MUSIC.md) */
#define QUICK_ROWS 7 /* a theme.s look adds one (LOOK_WAY_BACK) */
struct quick_view {
    const char *title, *open, *back;  /* open: what A does on the chosen row */
    const char *label[QUICK_ROWS];    /* in the menu's capitals */
    u8 what[QUICK_ROWS];              /* the row's node, QUICK_RANDOM, _BRIGHTNESS */
    char value[8];                    /* the brightness, as "45%" */
    char battery[8];                  /* "64%", or empty */
    u8 count, at, light;              /* light: the row with a level (brightness), or QUICK_ROWS */
};

struct quick_rect { int x0, y0, x1, y1; };

/* What the last drawing of the panel may have changed: its box, or the whole
 * screen for the editor. A panel drawn out of sight needs no more than this copied
 * when it is shown: nothing else reaches the screen while Menu is down. The menu
 * draws to saver_hold, a bar cancels the panel and a message waits. */
static struct quick_rect quick_area;

/* A look that shows volume and brightness with something of its own, a knob
 * that turns, defines LOOK_LEVEL in its look.h and, in its code:
 *
 *   static struct quick_rect look_level(const struct level_view *v);
 *       draws on fb, which holds the screen as it is, at each press, and
 *       answers where. under is that screen without the bar. It is taken away
 *       again after about a second or by a button (bird-level.h) */
struct level_view {
    u8 kind, percent; /* 0 volume, 1 brightness */
    const u32 *under;
};

/* A look that keeps its screen in ordinary memory draws the panel there and
 * hands it over: the panel goes to fb and the art keeps what fb had. */
#ifdef LOOK_PANEL_DRAWS
static __attribute__((noinline, minsize)) void quick_swap(u32 *art, struct quick_rect at) {
    for (int y = at.y0; y < at.y1; y++)
        for (int x = at.x0; x < at.x1; x++) {
            u32 *out = (u32 *)(void *)fb + y * (int)RG34XX_FB_WIDTH + x;
            u32 *in = art + y * (int)RG34XX_FB_WIDTH + x;
            u32 drawn = *in;
            *in = *out;
            *out = drawn;
        }
}
#endif

/* For a look whose art is a third of the screen each way: this part of it, in
 * the art's own pixels, three times its size onto the screen. */
#if defined LOOK_PANEL_DRAWS
static __attribute__((noinline, minsize, unused)) void quick_art3(const u32 *art, int width,
                                                                 struct quick_rect at) {
    quick_area = (struct quick_rect){at.x0 * 3, at.y0 * 3, at.x1 * 3, at.y1 * 3};
    for (int y = at.y0 * 3; y < at.y1 * 3; y++)
        for (int x = at.x0 * 3; x < at.x1 * 3; x++)
            ((volatile u32 *)saver_display)[y * (int)RG34XX_FB_WIDTH + x] =
                art[y / 3 * width + x / 3];
}
#endif

struct quick_glyph {
    const u8 *mask;
    u8 runs;       /* 0: a byte of cover a pixel; 1: runs of 4 levels (condor) */
    int w, h;
    int left, top; /* top from the middle of the line */
    int advance;
};
#endif
