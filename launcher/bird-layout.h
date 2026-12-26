/* Button layouts (docs/BUTTONS.md): which of the four face buttons says yes and
 * back in the menu and in our own apps, and how the screen draws each of them.
 * Games are not touched: they keep their console's positions.
 *
 * A layout is a controller and a style of it, each saved as one word. One row
 * below is one layout; a controller's rows are together. The order of
 * controllers and styles is the order of the choices of "button-layout" and
 * "button-style" in launcher/menu.tsv.
 * Freestanding C: the launcher, the Wi-Fi screen, the app kit and the app starter
 * include it. */
#ifndef BIRD_LAYOUT_H
#define BIRD_LAYOUT_H

/* Read once and on a change: kept small, one copy each. */
#define LAYOUT_SMALL __attribute__((noinline, unused))

#define LAYOUT_SETTING "/storage/bird-data/Bird/state/button-layout"   /* the controller */
#define LAYOUT_STYLE_SETTING "/storage/bird-data/Bird/state/button-style"

/* Where a button sits. The handheld prints A, B, X and Y there, in this order,
 * and the pad sends 305, 304, 308 and 307 (BTN_EAST, SOUTH, WEST, NORTH). */
enum { AT_RIGHT, AT_BOTTOM, AT_TOP, AT_LEFT, AT_COUNT };

/* What a press does. Our programs know the four jobs by the codes and names the
 * printed buttons have: A says yes, B goes back, X sits on top, Y on the left. */
enum { DOES_A, DOES_B, DOES_X, DOES_Y };

/* What a button shows: a letter, a shape, or nothing but its colour. */
enum { SHAPE_CROSS = 1, SHAPE_CIRCLE, SHAPE_SQUARE, SHAPE_TRIANGLE };

enum { PAD_NINTENDO, PAD_XBOX, PAD_PLAYSTATION, PAD_DREAMCAST, PAD_GAMECUBE, PAD_NEOGEO, PAD_COUNT };
enum { STYLE_PLAIN, STYLE_COLOUR, STYLE_PURPLE, STYLE_NO_LETTERS, STYLE_COUNT };

struct bird_layout {
    unsigned char pad, style;
    unsigned char does[AT_COUNT];
    char mark[AT_COUNT];
    unsigned int colour[AT_COUNT];  /* 0xRRGGBB; 0: the screen's own */
    char menu[3];                   /* what the Menu button is called */
};

#define L_RED 0xd6363a
#define L_YELLOW 0xffd43e
#define L_BLUE 0x2e5ccd
#define L_GREEN 0x46be69
#define L_GREY 0xaeb2bc
#define L_PINK 0xeb82be
/* The four jobs: where Nintendo has them, and with yes and back the other way. */
#define L_EAST_YES {DOES_A, DOES_B, DOES_X, DOES_Y}
#define L_SOUTH_YES {DOES_B, DOES_A, DOES_X, DOES_Y}
/* GameCube: A is the bottom button, B left of it, X right of it, Y on top. */
#define L_CUBE {DOES_Y, DOES_A, DOES_X, DOES_B}
#define L_SHAPES {SHAPE_CIRCLE, SHAPE_CROSS, SHAPE_TRIANGLE, SHAPE_SQUARE}
#define L_PLAIN {0, 0, 0, 0}
/* The letters, one by one: a four-character string would have no room for its
 * end, which a newer clang refuses. */
#define L_ABXY {'A', 'B', 'X', 'Y'}
#define L_BAYX {'B', 'A', 'Y', 'X'}
#define L_XAYB {'X', 'A', 'Y', 'B'}
#define L_BADC {'B', 'A', 'D', 'C'}
#define L_FOUR {L_RED, L_YELLOW, L_BLUE, L_GREEN}

static const struct bird_layout bird_layouts[] = {
    {PAD_NINTENDO, STYLE_PLAIN, L_EAST_YES, L_ABXY, L_PLAIN, "M"},
    {PAD_NINTENDO, STYLE_COLOUR, L_EAST_YES, L_ABXY, L_FOUR, "M"},
    {PAD_NINTENDO, STYLE_PURPLE, L_EAST_YES, L_ABXY, {0x6046a0, 0x6046a0, 0xb2a5dc, 0xb2a5dc}, "M"},
    {PAD_NINTENDO, STYLE_NO_LETTERS, L_EAST_YES, {0, 0, 0, 0}, L_FOUR, "M"},
    {PAD_XBOX, STYLE_PLAIN, L_SOUTH_YES, L_BAYX, L_PLAIN, "M"},
    {PAD_XBOX, STYLE_COLOUR, L_SOUTH_YES, L_BAYX, {L_RED, L_GREEN, L_YELLOW, L_BLUE}, "M"},
    {PAD_PLAYSTATION, STYLE_PLAIN, L_SOUTH_YES, L_SHAPES, L_PLAIN, "PS"},
    {PAD_PLAYSTATION, STYLE_COLOUR, L_SOUTH_YES, L_SHAPES, {L_RED, L_BLUE, L_GREEN, L_PINK}, "PS"},
    {PAD_DREAMCAST, STYLE_PLAIN, L_SOUTH_YES, L_BAYX, L_PLAIN, "M"},
    {PAD_DREAMCAST, STYLE_COLOUR, L_SOUTH_YES, L_BAYX, {L_BLUE, L_RED, L_GREEN, L_YELLOW}, "M"},
    {PAD_GAMECUBE, STYLE_PLAIN, L_CUBE, L_XAYB, L_PLAIN, "M"},
    {PAD_GAMECUBE, STYLE_COLOUR, L_CUBE, L_XAYB, {L_GREY, L_GREEN, L_GREY, L_RED}, "M"},
    {PAD_NEOGEO, STYLE_PLAIN, L_SOUTH_YES, L_BADC, L_PLAIN, "M"},
    {PAD_NEOGEO, STYLE_COLOUR, L_SOUTH_YES, L_BADC, {L_YELLOW, L_RED, L_BLUE, L_GREEN}, "M"},
};
#define LAYOUT_COUNT (sizeof(bird_layouts) / sizeof(*bird_layouts))

/* The words in the two files. An empty or unknown one is the first. */
static const char bird_pad_word[PAD_COUNT][12] = {"nintendo", "xbox", "playstation",
                                                  "dreamcast", "gamecube", "neogeo"};
static const char bird_style_word[STYLE_COUNT][12] = {"plain", "colour", "purple", "no-letters"};

static LAYOUT_SMALL unsigned layout_word(const char (*word)[12], unsigned count, const char *text,
                                   long length) {
    while (length > 0 && (text[length - 1] == '\n' || text[length - 1] == ' ')) length--;
    for (unsigned i = 1; i < count; i++) {
        long n = 0;
        while (n < length && word[i][n] && word[i][n] == text[n]) n++;
        if (n == length && !word[i][n]) return i;
    }
    return 0;
}

/* The row of a controller in a style. A style it doesn't have is its first. */
static LAYOUT_SMALL unsigned layout_row(unsigned pad, unsigned style) {
    unsigned first = 0;
    for (unsigned i = LAYOUT_COUNT; i--;)
        if (bird_layouts[i].pad == pad) {
            if (bird_layouts[i].style == style) return i;
            first = i;
        }
    return first;
}

static inline int layout_offers(unsigned pad, unsigned style) {
    return bird_layouts[layout_row(pad, style)].style == style;
}

/* The style a controller has when it is first picked. */
static inline unsigned layout_usual_style(unsigned pad) {
    return pad >= PAD_DREAMCAST ? STYLE_COLOUR : STYLE_PLAIN;
}

/* The row the two files' words name. */
static LAYOUT_SMALL unsigned layout_named(const char *pad, long pad_length, const char *style,
                                    long style_length) {
    return layout_row(layout_word(bird_pad_word, PAD_COUNT, pad, pad_length),
                      layout_word(bird_style_word, STYLE_COUNT, style, style_length));
}

/* The code a press stands for under a layout. Every other button is itself. */
static LAYOUT_SMALL int layout_code(unsigned layout, int code) {
    static const unsigned char at[4] = {AT_BOTTOM, AT_RIGHT, AT_LEFT, AT_TOP}; /* 304..308 */
    static const unsigned short means[4] = {305, 304, 308, 307};
    if (code < 304 || code > 308 || code == 306) return code;
    return means[bird_layouts[layout].does[at[code == 308 ? 3 : code == 307 ? 2 : code - 304]]];
}

/* Where the button is that does a job. */
static LAYOUT_SMALL int layout_at(unsigned layout, int job) {
    for (int at = 0; at < AT_COUNT; at++)
        if (bird_layouts[layout].does[at] == job) return at;
    return 0;
}

#endif
