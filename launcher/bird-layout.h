/* Button layouts (docs/BUTTONS.md): which of the four face buttons says yes and
 * back in the menu and in our own apps, and how the screen draws each of them.
 * Games are not touched: they keep their console's positions.
 *
 * The original layouts below are the two legacy card words, kept in the same
 * order as the legacy choices in menu.tsv. New cards may instead have one
 * independent type, appearance and color record; both formats keep working.
 * Freestanding C: the launcher, the Wi-Fi screen, the app kit and the app starter
 * include it. */
#ifndef BIRD_LAYOUT_H
#define BIRD_LAYOUT_H

/* Read once and on a change: kept small, one copy each. */
#define LAYOUT_SMALL __attribute__((noinline, unused))

#define LAYOUT_SETTING "/storage/bird-data/Bird/state/button-layout"   /* the controller */
#define LAYOUT_STYLE_SETTING "/storage/bird-data/Bird/state/button-style"
#define LAYOUT_CONTROLS_SETTING "/storage/bird-data/Bird/state/button-controls"
#define LAYOUT_CONTROLS_TEMP LAYOUT_CONTROLS_SETTING ".new"
#define LAYOUT_RECORD_BYTES 64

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
#define L_FOUR {L_RED, L_YELLOW, L_BLUE, L_GREEN}

static const struct bird_layout bird_layouts[] = {
    {PAD_NINTENDO, STYLE_PLAIN, L_EAST_YES, {'A', 'B', 'X', 'Y'}, L_PLAIN, "M"},
    {PAD_NINTENDO, STYLE_COLOUR, L_EAST_YES, {'A', 'B', 'X', 'Y'}, L_FOUR, "M"},
    {PAD_NINTENDO, STYLE_PURPLE, L_EAST_YES, {'A', 'B', 'X', 'Y'}, {0x6046a0, 0x6046a0, 0xb2a5dc, 0xb2a5dc}, "M"},
    {PAD_NINTENDO, STYLE_NO_LETTERS, L_EAST_YES, {0, 0, 0, 0}, L_FOUR, "M"},
    {PAD_XBOX, STYLE_PLAIN, L_SOUTH_YES, {'B', 'A', 'Y', 'X'}, L_PLAIN, "M"},
    {PAD_XBOX, STYLE_COLOUR, L_SOUTH_YES, {'B', 'A', 'Y', 'X'}, {L_RED, L_GREEN, L_YELLOW, L_BLUE}, "M"},
    {PAD_PLAYSTATION, STYLE_PLAIN, L_SOUTH_YES, L_SHAPES, L_PLAIN, "PS"},
    {PAD_PLAYSTATION, STYLE_COLOUR, L_SOUTH_YES, L_SHAPES, {L_RED, L_BLUE, L_GREEN, L_PINK}, "PS"},
    {PAD_DREAMCAST, STYLE_PLAIN, L_SOUTH_YES, {'B', 'A', 'Y', 'X'}, L_PLAIN, "M"},
    {PAD_DREAMCAST, STYLE_COLOUR, L_SOUTH_YES, {'B', 'A', 'Y', 'X'}, {L_BLUE, L_RED, L_GREEN, L_YELLOW}, "M"},
    {PAD_GAMECUBE, STYLE_PLAIN, L_CUBE, {'X', 'A', 'Y', 'B'}, L_PLAIN, "M"},
    {PAD_GAMECUBE, STYLE_COLOUR, L_CUBE, {'X', 'A', 'Y', 'B'}, {L_GREY, L_GREEN, L_GREY, L_RED}, "M"},
    {PAD_NEOGEO, STYLE_PLAIN, L_SOUTH_YES, {'B', 'A', 'D', 'C'}, L_PLAIN, "M"},
    {PAD_NEOGEO, STYLE_COLOUR, L_SOUTH_YES, {'B', 'A', 'D', 'C'}, {L_YELLOW, L_RED, L_BLUE, L_GREEN}, "M"},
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

/* New independent choices. The first fourteen identities are the original
 * layouts, unchanged; every new identity still fits in a theme's byte key.
 * The legacy GameCube permutation is kept until Type is explicitly changed. */
enum { TYPE_NORMAL, TYPE_SWAP_AB, TYPE_SWAP_XY, TYPE_SWAP_BOTH, TYPE_LEGACY_CUBE, TYPE_COUNT };
enum { APPEAR_NINTENDO, APPEAR_XBOX, APPEAR_PLAYSTATION, APPEAR_DREAMCAST,
       APPEAR_GAMECUBE, APPEAR_NEOGEO, APPEAR_NES, APPEAR_FAMICOM, APPEAR_NO_LETTERS, APPEAR_COUNT };
enum { COLOR_PLAIN, COLOR_COLOUR, COLOR_PURPLE, COLOR_COUNT };
struct bird_controls { unsigned char type, appearance, color; };
static const char bird_type_word[TYPE_COUNT][12] = {"normal", "swap-ab", "swap-xy", "swap-both", "legacy-cube"};
static const char bird_appearance_word[APPEAR_COUNT][12] = {
    "nintendo", "xbox", "playstation", "dreamcast", "gamecube", "neogeo", "nes", "famicom", "no-letters"
};
static const char bird_color_word[COLOR_COUNT][12] = {"plain", "colour", "purple"};
_Static_assert(LAYOUT_COUNT + TYPE_COUNT * APPEAR_COUNT * COLOR_COUNT <= 256, "theme cache key");

static inline unsigned layout_compose(struct bird_controls c) {
    if (c.type >= TYPE_COUNT || c.appearance >= APPEAR_COUNT || c.color >= COLOR_COUNT) return 0;
    return LAYOUT_COUNT + (c.type * APPEAR_COUNT + c.appearance) * COLOR_COUNT + c.color;
}

static inline struct bird_controls layout_axes(unsigned layout) {
    struct bird_controls c = {0, 0, 0};
    if (layout < LAYOUT_COUNT) {
        const struct bird_layout *l = &bird_layouts[layout];
        c.type = l->pad == PAD_NINTENDO ? TYPE_NORMAL : l->pad == PAD_GAMECUBE ? TYPE_LEGACY_CUBE : TYPE_SWAP_AB;
        c.appearance = l->style == STYLE_NO_LETTERS ? APPEAR_NO_LETTERS : l->pad;
        c.color = l->style == STYLE_PURPLE ? COLOR_PURPLE : l->style == STYLE_PLAIN ? COLOR_PLAIN : COLOR_COLOUR;
    } else {
        unsigned n = layout - LAYOUT_COUNT;
        c.color = n % COLOR_COUNT; n /= COLOR_COUNT;
        c.appearance = n % APPEAR_COUNT; c.type = n / APPEAR_COUNT;
        if (c.type >= TYPE_COUNT) c = (struct bird_controls){0, 0, 0};
    }
    return c;
}

/* One decoded layout per program. Legacy rows remain direct constant lookups. */
static LAYOUT_SMALL const struct bird_layout *layout_get(unsigned layout) {
    if (layout < LAYOUT_COUNT) return &bird_layouts[layout];
    static struct bird_layout current;
    static unsigned known;
    if (known == layout) return &current;
    struct bird_controls c = layout_axes(layout);
    unsigned pad = c.appearance < PAD_COUNT ? c.appearance : PAD_NINTENDO;
    const struct bird_layout *plain = &bird_layouts[layout_row(pad, STYLE_PLAIN)];
    const struct bird_layout *colored = &bird_layouts[layout_row(pad, STYLE_COLOUR)];
    const struct bird_layout *cube = &bird_layouts[layout_row(PAD_GAMECUBE, STYLE_PLAIN)];
    current.pad = plain->pad;
    current.style = plain->style;
    for (unsigned i = 0; i < sizeof(current.menu); i++) current.menu[i] = plain->menu[i];
    for (unsigned i = 0; i < AT_COUNT; i++) {
        unsigned job = i;
        if ((job <= DOES_B && (c.type & 1U)) || (job >= DOES_X && (c.type & 2U))) job ^= 1U;
        current.does[i] = c.type == TYPE_LEGACY_CUBE ? cube->does[i] : job;
        current.mark[i] = c.appearance == APPEAR_NO_LETTERS ? 0 : plain->mark[i];
        current.colour[i] = 0;
        if (c.color == COLOR_PURPLE) current.colour[i] = i < 2U ? 0x6046a0 : 0xb2a5dc;
        else if (c.color == COLOR_COLOUR) {
            static const unsigned int nes[4] = {0xb7322b, 0xb7322b, 0xaaa8a2, 0xaaa8a2};
            static const unsigned int famicom[4] = {0x9c3136, 0x9c3136, 0xd9b769, 0xd9b769};
            current.colour[i] = c.appearance == APPEAR_NES ? nes[i] :
                c.appearance == APPEAR_FAMICOM ? famicom[i] : colored->colour[i];
        }
    }
    known = layout;
    return &current;
}

static inline const struct bird_layout *layout_view(unsigned layout) {
    return layout < LAYOUT_COUNT ? &bird_layouts[layout] : layout_get(layout);
}
static inline char layout_mark(unsigned layout, int at) { return layout_view(layout)->mark[at]; }
static inline unsigned layout_colour(unsigned layout, int at) { return layout_view(layout)->colour[at]; }
static inline const char *layout_menu(unsigned layout) { return layout_view(layout)->menu; }

/* Only the complete explicit versioned tuple takes precedence. A legacy card
 * is never rewritten just because a reader opened its settings. */
static LAYOUT_SMALL int layout_exact_word(const char (*words)[12], unsigned count,
                                          const char *text, long length) {
    for (unsigned i=0;i<count;i++) {
        long n=0;
        while(n<length && words[i][n] && words[i][n]==text[n]) n++;
        if(n==length && !words[i][n]) return (int)i;
    }
    return -1;
}

static LAYOUT_SMALL unsigned layout_controls(const char *text, long length) {
    if (length < 3 || length >= LAYOUT_RECORD_BYTES || text[0] != '1' || text[1] != ' ') return 0;
    while (length > 2 && (text[length-1]=='\n' || text[length-1]==' ')) length--;
    long at=2, begin=at;
    int v[3];
    const char (*word[3])[12] = {bird_type_word, bird_appearance_word, bird_color_word};
    const unsigned count[3] = {TYPE_COUNT, APPEAR_COUNT, COLOR_COUNT};
    for (int i=0;i<3;i++) {
        while(at<length && text[at]!=' ') at++;
        v[i]=layout_exact_word(word[i],count[i],text+begin,at-begin);
        if(v[i]<0 || (i<2 && at==length) || (i==2 && at!=length)) return 0;
        begin=++at;
    }
    return layout_compose((struct bird_controls){v[0],v[1],v[2]});
}

static LAYOUT_SMALL void layout_record(char text[LAYOUT_RECORD_BYTES], struct bird_controls c) {
    const char *words[4] = {"1", bird_type_word[c.type], bird_appearance_word[c.appearance], bird_color_word[c.color]};
    unsigned n=0;
    for (int i=0;i<4;i++) {
        if(i) text[n++]=' ';
        for(const char *p=words[i];*p;) text[n++]=*p++;
    }
    text[n++]='\n';text[n]=0;
}

/* The code a press stands for under a layout. Every other button is itself. */
static LAYOUT_SMALL int layout_code(unsigned layout, int code) {
    static const unsigned char at[4] = {AT_BOTTOM, AT_RIGHT, AT_LEFT, AT_TOP}; /* 304..308 */
    static const unsigned short means[4] = {305, 304, 308, 307};
    if (code < 304 || code > 308 || code == 306) return code;
    return means[layout_view(layout)->does[at[code == 308 ? 3 : code == 307 ? 2 : code - 304]]];
}

/* Where the button is that does a job. */
static LAYOUT_SMALL int layout_at(unsigned layout, int job) {
    const struct bird_layout *l = layout_view(layout);
    for (int at = 0; at < AT_COUNT; at++)
        if (l->does[at] == job) return at;
    return 0;
}

#endif
