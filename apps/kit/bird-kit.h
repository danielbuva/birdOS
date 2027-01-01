/* The birdOS app kit: the screen, the buttons and a few finished pieces for a
 * small app (apps/kit/README.md). Plain C, also from C++. An app compiles
 * bird-kit.c and qrcodegen.c in; there is no library to install and nothing
 * runs when the app doesn't.
 *
 * Drawing goes to memory. kit_wait() puts what changed on the panel, so an app
 * draws, waits, and draws again. Colours are 0xRRGGBB. */
#ifndef BIRD_KIT_H
#define BIRD_KIT_H
#include <poll.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "bird-look.h"
#ifdef __cplusplus
extern "C" {
#endif

/* The panel's size. The RG34XX-SP's, unless the build names another handheld's
 * contract (devices/README.md): KIT_FLAGS does that for every app. */
#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#define KIT_W ((int)BIRD_DEVICE_FB_WIDTH)
#define KIT_H ((int)BIRD_DEVICE_FB_HEIGHT)
#else
#define KIT_W 720
#define KIT_H 480
#endif

#if defined(BIRD_CONTRACT_HEADER) && BIRD_DEVICE_FB_WIDTH < 720U
#define KIT_NARROW 1
#else
#define KIT_NARROW 0
#endif

#if defined(BIRD_CONTRACT_HEADER) && BIRD_DEVICE_FB_HEIGHT > 480U
#define KIT_TALL 1
#else
#define KIT_TALL 0
#endif

/* birdOS's colours, or those of the frontend in use (bird-look.h). Known after
 * kit_open, so not for a static table. */
#define KIT_BACK (kit_look.back)        /* behind everything */
#define KIT_BAR (kit_look.bar)          /* the title, and the help at the bottom */
#define KIT_BAR_TEXT (kit_look.bar_text)
#define KIT_TEXT (kit_look.text)
#define KIT_QUIET (kit_look.quiet)      /* text that matters less */
#define KIT_PANEL (kit_look.panel)      /* keys, fields and boxes */
#define KIT_ACTIVE (kit_look.active)    /* what is selected */
#define KIT_ACTIVE_TEXT (kit_look.active_text)
#define KIT_GOOD (kit_look.good)
#define KIT_BAD (kit_look.bad)
extern struct bird_look kit_look;

/* ---- Start, wait, end ---- */

struct kit_event { int type, code; };    /* enum kit_type, and what it is about */

/* Opens the panel and the buttons. False: say so and leave.
 * KIT_KEYBOARD also reads USB and Bluetooth keyboards (KIT_CHAR).
 * KIT_THEMED is for the in-game menu's explicitly themed overlay only. */
enum { KIT_KEYBOARD = 1, KIT_THEMED = 2 };
bool kit_open(int flags);
/* The same on another picture: fd is memory for KIT_W * KIT_H pixels of 0xRRGGBB, as
 * the in-game menu gets from the game's program (docs/GAME_MENU.md). */
bool kit_open_on(int fd, int flags);
/* Called after changed pixels went to the panel. */
void kit_on_show(void (*shown)(void));
/* From the next moment on in which no button is held, no other program sees the
 * buttons, until kit_close or the end of this one. */
void kit_grab(void);
#ifdef BIRD_DEVICE_NO_STICKS
/* The owner of an exclusive grab handles Menu + X, including inside
 * a nested keyboard. The chord does not produce a text key. */
void kit_on_dpad(void (*change)(void));
#endif
/* Every press up to now was for somebody else: for a program that opened the buttons
 * before the person asked for it. */
void kit_forget(void);
/* Select and Start together leave a game, and every screen of the kit: kit_wait answers
 * KIT_QUIT from then on. An app that has its own use for the two says so first. */
void kit_keep_pair(void);
bool kit_left_by_pair(void);
/* Gives the buttons back, for the moment this program is about to end. Puts into codes
 * the kernel's names of those that went down after the last event it was told of, and
 * of Select and Start whenever they are down: no other program has heard of them. */
int kit_ungrab(int *codes, int most);
void kit_close(void);
/* Instead of kit_open, in a program built with -DKIT_PAGE that bird-init started for
 * the menu: its screens are a page of the menu itself, with the menu's rows and
 * letters (bird-kit-page.h). Text, kit_list, kit_status, kit_help and the questions
 * show; what is drawn by the pixel, and kit_ask, do not. */
bool kit_open_page(const char *name);
bool kit_is_page(void);
/* B is this screen's own from here on, or again the menu's, which leaves the page. */
void kit_page_back(bool own);
/* One more row under what is there. KIT_ROW_CHANGES stands between chevrons, and left and
 * right come back; KIT_ROW_FIRST is where the highlight begins, KIT_ROW_SHOWS has nothing for A. kit_page_pressed() is what
 * the last press was on, texts and rows counted together from 0, or -1. */
enum { KIT_ROW_CHANGES = 4, KIT_ROW_FIRST = 16, KIT_ROW_SHOWS = 32 };
void kit_page_row(int flags, const char *label, const char *value);
int kit_page_pressed(void);
/* What A and X do on each row of the list, instead of what kit_help says; NULL: nothing. */
void kit_page_words(const char *(*word)(int row, bool x));
/* The menu makes way for this program's own screen, or for a game it asked for. */
void kit_page_leave(void);
/* Nothing more to show: the menu goes back to where the page was opened. */
void kit_page_done(void);
/* For a program that already has a window and its own buttons, such as one under
 * bird-kiosk: the kit opens nothing. Read the picture with kit_read_row(). Every wait,
 * also inside the finished screens, calls yours. It shows kit_damage(), waits, and
 * returns a kit_event. */
void kit_open_inside(struct kit_event (*wait)(int limit_ms, void *data), void *data);
/* Open straight to the first titled page, clearing the canvas once. */
void kit_open_inside_page(struct kit_event (*wait)(int limit_ms, void *data), void *data, const char *title);
/* What was drawn since the last call. False: nothing. */
bool kit_damage(int *x, int *y, int *w, int *h);

enum kit_button {               /* as printed on the RG34XX-SP */
    KIT_NO_BUTTON, KIT_UP, KIT_DOWN, KIT_LEFT, KIT_RIGHT, KIT_A, KIT_B, KIT_X, KIT_Y,
    KIT_L1, KIT_R1, KIT_L2, KIT_R2, KIT_L3, KIT_R3, KIT_SELECT, KIT_START, KIT_MENU,
    KIT_STICK_UP, KIT_STICK_DOWN, KIT_STICK_LEFT, KIT_STICK_RIGHT,     /* left stick */
    KIT_STICK2_UP, KIT_STICK2_DOWN, KIT_STICK2_LEFT, KIT_STICK2_RIGHT, /* right stick */
    KIT_BUTTONS
};
enum kit_type {
    KIT_TIME,       /* the time limit passed */
    KIT_PRESS,
    KIT_REPEAT,     /* still held; comes again and again */
    KIT_RELEASE,
    KIT_CHAR,       /* a key of a real keyboard: code is a character or KIT_KEY_* */
    KIT_POSTED,     /* kit_post() was called */
    KIT_QUIT        /* the handheld wants the app gone: save and leave */
};
/* Shows what was drawn, then sleeps until something happens. limit_ms < 0
 * waits for ever. A time limit pauses while the handheld is in standby, so a
 * clock or an animation costs nothing with the lid closed. */
struct kit_event kit_wait(int limit_ms);
/* A press, or a repeat of a direction. What most screens want. */
struct kit_event kit_wait_press(int limit_ms);
bool kit_held(enum kit_button button);
int kit_button_of(int evdev_code);  /* BTN_EAST is KIT_A, and so on */

/* Your own files and sockets. Whenever one is ready, any kit_wait calls ready(),
 * also inside kit_confirm and the other finished screens. The array stays yours:
 * change fd and events in place, call again to change the count. ready() may draw,
 * and kit_post() makes the current kit_wait return. */
void kit_watch(struct pollfd *files, int count, void (*ready)(void *), void *data);
void kit_post(void);
/* After a minute without a press the panel dims, as at the menu, and any button lights
 * it and does its job. A QR code gets five minutes. Call this when something happens that
 * the person should see without a press: an alarm, the next picture. */
void kit_light(void);
void kit_show(void);            /* now, instead of at the next wait */
int64_t kit_now(void);          /* milliseconds, never goes back, counts sleep */
int64_t kit_menu_at(void);      /* when Menu last went down, by that clock; its press is told when let go */

/* ---- Drawing ---- */

void kit_fill(int x, int y, int w, int h, uint32_t color);
/* The text in the person's language, or itself (docs/LANGUAGES.md). Every call of
 * the kit that shows text does this on its own, for a whole text the catalogue
 * has. Only a format needs it: snprintf(line, size, kit_word("%d OF %d"), ...). */
const char *kit_word(const char *english) __attribute__((format_arg(1)));
/* Words of another language from here on; "" is English. For a screen on which
 * the person chooses one. */
void kit_language(const char *code);

/* UTF-8 in the menu's pixel letters. scale 2 is small (12 x 18 pixels a letter),
 * 3 is normal (18 x 27). Latin accents and the glyphs of the chosen language are
 * drawn, other letters show as '?'. */
void kit_text(int x, int y, int scale, uint32_t color, const char *text);
/* The same, cut with "..." when it is wider than w pixels. */
void kit_text_cut(int x, int y, int w, int scale, uint32_t color, const char *text);
void kit_text_right(int right, int y, int scale, uint32_t color, const char *text);
void kit_text_center(int y, int scale, uint32_t color, const char *text);
/* The first n letters of the text, for words that type in. Returns how many it has in all. */
int kit_text_typed(int x, int y, int scale, uint32_t color, const char *text, int n);
/* What the buttons do, small: "A OPEN   L1 R1 NEXT   B BACK", two spaces or more between
 * them. A button's name at the front stands on a button. behind is the colour it is drawn
 * over. As wide as kit_text at scale 2, and 5 pixels higher and lower. kit_help uses it. */
void kit_hint(int x, int y, uint32_t color, uint32_t behind, const char *text);
/* Exact button/caption extent; center it in a given horizontal region. */
int kit_hint_width(const char *text);
void kit_hint_center(int left, int width, int y, uint32_t color, uint32_t behind, const char *text);
/* One round button with its name, its top 5 pixels above y. Returns where it ends. */
int kit_button(int x, int y, uint32_t color, uint32_t behind, const char *name);
/* Wrapped at words, one line under the other. Returns the y below it. */
int kit_text_wrap(int x, int y, int w, int scale, uint32_t color, const char *text);
#if KIT_NARROW && defined(KIT_STATUS_SPACING)
/* App panels may reserve a full glyph height between rows. */
int kit_text_wrap_spacing(int x, int y, int w, int scale, int step, uint32_t color, const char *text);
#endif
int kit_text_width(const char *text, int scale);
/* 0xAARRGGBB pixels, alpha 0 is not drawn, any other alpha is solid. */
void kit_image(int x, int y, int w, int h, const uint32_t *pixels, int stride, int scale);
/* True if it fitted. Black on white with its quiet border, size pixels wide. */
bool kit_qr(int x, int y, int size, const char *text);
/* Read a row without allocating pixels for the rest of the screen.
 * Borrowed until the next drawing call. NULL outside the screen. */
const uint32_t *kit_read_row(int y);
uint32_t *kit_canvas(void);     /* KIT_W * KIT_H, for your own drawing... */
/* For drawing just these rows. As wide as the canvas, beginning at row y.
 * Finish writing and call kit_changed before drawing with the kit again.
 * NULL for an empty band or one outside the screen. */
uint32_t *kit_rows(int y, int height);
/* For an opaque picture that supplies every pixel across the whole band.
 * The returned rows are uninitialized. Replace the entire width of every
 * row and call kit_changed before any further drawing or display. */
uint32_t *kit_replace_rows(int y, int height);
void kit_changed(int x, int y, int w, int h); /* ...then say where */

/* ---- The usual screen ---- */

void kit_page(const char *title);           /* clears, and draws the title bar */
void kit_status(const char *text);          /* the line above the help */
/* Use only while the status line still shows the previous text. */
void kit_status_change(const char *before, const char *text);
void kit_help(const char *text);            /* "A OPEN   B BACK" */
void kit_progress(int y, int done, int all);/* a bar across the screen */

struct kit_list {
    int count, selected;
    /* What a row shows. value may be NULL, or return NULL. */
    const char *(*label)(void *data, int row);
    const char *(*value)(void *data, int row);
    void *data;
    int y, rows, scale;         /* 0 means 80, as many as fit, 3 */
    int top;                    /* the first row on screen, kept by the kit */
    /* Compile the extra layout only into the app that uses it. */
#if KIT_NARROW && defined(KIT_PROFILE_LIST)
    int margin;                 /* zero means the ordinary 50px side margin */
#endif
#if (KIT_NARROW || KIT_TALL) && defined(KIT_PICTURE_LIST)
    bool stack_long_value;      /* System names with compound values, 44px rows. */
#endif
};
void kit_list_draw(struct kit_list *list);
void kit_list_row(struct kit_list *list, int row); /* its text changed */
/* Up, down, left and right by a page. True if it was one of those. */
bool kit_list_event(struct kit_list *list, struct kit_event event);

/* Text that grows at its end, such as an answer or a log. Only the lines that
 * change are drawn. Up and down look back; new text then doesn't move it. */
struct kit_log {
    int x, y, w, h, scale;      /* set these, the rest stays zero */
    uint32_t color;
    char *text;                 /* the last 64 KB */
    int *line;                  /* where each line starts */
    int length, lines, back, shown;
};
void kit_log_add(struct kit_log *log, const char *text);
void kit_log_draw(struct kit_log *log);
bool kit_log_event(struct kit_log *log, struct kit_event event);
void kit_log_free(struct kit_log *log);

/* ---- Finished screens. Each waits for its answer ---- */

/* A box over the current screen, which comes back after it. */
bool kit_confirm(const char *title, const char *text, const char *yes, const char *no);
void kit_message(const char *title, const char *text);
int kit_choose(const char *title, const char *const *items, int count); /* -1: B */
/* A short choice page with values and an optional note below the rows. */
int kit_choose_rows(const char *title, const char *note, struct kit_list *list);

/* The pad keyboard. text holds the start and the answer, size its room in bytes.
 * False: the person left with B on an empty line or with SELECT. */
enum { KIT_SECRET = 1 };        /* can be hidden with X, starts readable */
bool kit_ask(const char *title, const char *hint, char *text, size_t size, int flags);

/* The keyboard alone, for a screen of its own (the terminal). */
enum {
    KIT_KEY_DELETE = 0x110000, KIT_KEY_ENTER, KIT_KEY_TAB, KIT_KEY_ESCAPE, KIT_KEY_UP,
    KIT_KEY_DOWN, KIT_KEY_LEFT, KIT_KEY_RIGHT, KIT_KEY_HOME, KIT_KEY_END, KIT_KEY_PAGE_UP,
    KIT_KEY_PAGE_DOWN, KIT_KEY_FORWARD_DELETE, KIT_KEY_CTRL, KIT_KEY_PAGE,
    KIT_KEY_MOVED               /* the event moved the highlight, nothing was typed */
};
struct kit_keys {
    int y;                      /* its top; it is 5 rows of row_height + 6 */
    int row_height;             /* 0 means 42 */
    const char *action[4];      /* the bottom row after the page key */
    int code[4];
    int actions;
    const char *const *pages;   /* NULL, or three times 40 characters of your own */
    int page, row, column;
};
void kit_keys_draw(struct kit_keys *keys);
void kit_keys_key(struct kit_keys *keys, int row, int column);
/* 0: not for the keyboard. Otherwise a character or KIT_KEY_*. */
int kit_keys_event(struct kit_keys *keys, struct kit_event event);

#ifdef __cplusplus
}
#endif
#endif
