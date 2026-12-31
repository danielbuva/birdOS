/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A small message over the menu (docs/MENU.md, The toast): one line of text that slides
 * up above the button hints, stays about three seconds and goes. It takes no button and
 * never delays one. Part of bird-launcher.c.
 *
 * Like the volume bar (bird-level.h) it is drawn on the screen while all other drawing
 * goes to a copy, so every look has it without knowing about it. One of the two is up at
 * a time and the bar comes first. Without a message it costs a menu frame nothing.
 *
 * A look has it in its quick panel's colours and letters. It names in its look.h what
 * should be another way, and one that draws that panel itself names its letters:
 *   LOOK_TOAST_COLOURS         back, edge, letters
 *   LOOK_TOAST_WIDTH(text)     how wide the text is in the look's letters, and
 *   LOOK_TOAST_TEXT(x, mid, text, colour)  draws it, its middle at mid
 *   LOOK_TOAST_INTO            the picture that goes to, if it isn't saver_hold
 *   LOOK_TOAST_BEGIN           what has to be set before, such as where it may draw
 *   LOOK_TOAST_NAME, LOOK_TOAST_WORDS  a game's name and a sentence as its letters want
 *                              them: (text, out, size), and the answer is what to draw
 *   LOOK_TOAST_MID             the middle of the toast, if the usual place covers the hints
 *                              or the chosen thing. Rows that go down to it: look_chosen(y0, y1)
 *                              where the chosen one is drawn, and the toast stands above it
 *   LOOK_TOAST_X               its center, if that isn't the middle of the screen (360)
 *   LOOK_TOAST_HIGH            how high it is, for very large or small letters (34)
 *   LOOK_TOAST_STILL           nothing slides in this look
 *   LOOK_TOAST_NONE            a look for children who can't read */

enum { TOAST_NOTICE = 1, TOAST_WARNING };
enum { TOAST_GONE, TOAST_COMES, TOAST_STANDS, TOAST_GOES };
enum { TOAST_STAY_MS = 3000, TOAST_READ_MS = 1500, TOAST_LOOK_MS = 500, TOAST_LINE = 96,
       TOAST_W = 656, TOAST_H = 48, TOAST_PAD = 16, TOAST_ROWS = 40, TOAST_TRIES = 4 };
#ifdef LOOK_TOAST_STILL
enum { TOAST_SLIDE_MS = 0, TOAST_STEP_MS = 16 };
#else
enum { TOAST_SLIDE_MS = 150, TOAST_STEP_MS = 16 };
#endif
#ifndef LOOK_TOAST_MID
#define LOOK_TOAST_MID 412
#endif
#ifndef LOOK_TOAST_X
#define LOOK_TOAST_X ((int)RG34XX_FB_WIDTH / 2)
#endif
#ifndef LOOK_TOAST_HIGH
#define LOOK_TOAST_HIGH 34
#endif
#ifndef LOOK_TOAST_INTO
#define LOOK_TOAST_INTO saver_hold
#endif

struct toast_message {
    char text[TOAST_LINE];
    u16 stay_ms; /* 0: until toast_end() */
    u8 kind;     /* 0: none */
};
static struct toast_message toast_now, toast_next; /* on the screen, and one that waits */
static u8 toast_phase;
static u64 toast_since_ms;
/* The drawn toast: a colour, and how much of it covers the screen, 0 to 16, on top. */
static u32 toast_ink[TOAST_W * TOAST_H] __attribute__((aligned(RETURN_PAGE)));
static struct quick_rect toast_at;
static u16 toast_rows; /* how much of the screen is in the copy already */
static u8 toast_tries;

#if !defined LOOK_TOAST_TEXT && !defined LOOK_PANEL_DRAWS /* the panel's letters */
#define TOAST_PANEL_STYLE 1
static struct quick_style toast_style;
static u8 toast_letters; /* the panel's, which the text already has when it is drawn */
#define LOOK_TOAST_NAME(text, out, size) toast_cased(text, out, size, 0)
#define LOOK_TOAST_WORDS(words, out, size) toast_cased(words, out, size, 1)
#define LOOK_TOAST_WIDTH(text) quick_width(&toast_style, 1, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) quick_text(&toast_style, 1, x, mid, text, colour, colour)
#ifndef LOOK_TOAST_COLOURS
#define LOOK_TOAST_COLOURS toast_style.back, quick_mix(toast_style.text, toast_style.back, 5U), toast_style.text
#endif
#endif
#ifndef LOOK_TOAST_COLOURS
#define LOOK_TOAST_COLOURS 0x101216U, 0x5a626cU, 0xf4f7faU
#endif

#ifndef LOOK_TOAST_TEXT /* the menu's own letters */
#define LOOK_TOAST_WIDTH(text) ((int)string_length(text) * 12)
#define LOOK_TOAST_TEXT(x, mid, text, colour) draw_text(x, (mid) - 7, text, 2, colour)
#endif

#ifdef TOAST_PANEL_STYLE
static __attribute__((noinline, minsize)) void toast_style_now(void) {
    quick_style_now(&toast_style);
    toast_letters = toast_style.letters;
    toast_style.letters = 0U;
}

/* A name as quick_cased does it, and words as in a sentence. */
static __attribute__((noinline, minsize)) const char *toast_cased(const char *text, char *out, u32 size, int words) {
    u32 at = 0U, how;
    toast_style_now();
    how = toast_letters == 1U && words ? 3U : toast_letters;
    for (; text[at] && at + 1U < size; at++) {
        char before = at ? text[at - 1U] : ' ', c = text[at];
        int first = how == 3U ? !at : how == 1U && (before == ' ' || before == '-' || before == '&');
        out[at] = how && !first && c >= 'A' && c <= 'Z' ? (char)(c + 32) : c;
    }
    out[at] = 0;
    return out;
}
#endif

static __attribute__((noinline, minsize, unused)) void look_chosen(int y0, int y1) {
    chosen_at.y0 = y0, chosen_at.y1 = y1, chosen_at.row = selection, chosen_at.view = (u8)view;
}

/* Never over the chosen row: above it instead. */
static __attribute__((noinline, minsize)) int toast_mid(void) {
    const int half = LOOK_TOAST_HIGH / 2 + 3;
    if (chosen_at.y1 <= LOOK_TOAST_MID - half || chosen_at.y0 >= LOOK_TOAST_MID + half ||
        chosen_at.row != selection || chosen_at.view != (u8)view)
        return LOOK_TOAST_MID;
    return chosen_at.y0 - half;
}

static __attribute__((noinline, minsize)) int toast_width(const char *text) {
#ifdef TOAST_PANEL_STYLE
    toast_style_now();
#endif
    return LOOK_TOAST_WIDTH(text);
}

/* How much of a pixel lies in a box with round corners, 0 to 16. */
static __attribute__((noinline, minsize)) u32 toast_cover(int x, int y, int w, int h, int r) {
    u32 n = 0U;
    if (x < 0 || y < 0 || x >= w || y >= h) return 0U;
    if (x >= w - r) x = w - 1 - x;
    if (y >= h - r) y = h - 1 - y;
    if (x >= r || y >= r) return 16U;
    for (int i = 0; i < 16; i++) {
        int dx = (r - x) * 8 - (i % 4 * 2 + 1), dy = (r - y) * 8 - (i / 4 * 2 + 1);
        n += dx * dx + dy * dy <= r * r * 64;
    }
    return n;
}

/* "OPENING %" as "Opening %", for a look whose letters have both. A small letter
 * in the menu's words is a capital with a mark (menu-text): it stays. */
static __attribute__((noinline, minsize, unused)) const char *toast_sentence(const char *words, char *out, u32 size) {
    u32 at = 0U;
    for (; words[at] && at + 1U < size; at++)
        out[at] = at && words[at] >= 'A' && words[at] <= 'Z' ? (char)(words[at] + 32) : words[at];
    out[at] = 0;
    return out;
}

/* The look draws into a picture of its own, which gets back what it had there. */
static __attribute__((noinline, minsize)) void toast_draw(void) {
    volatile u32 *page;
    int wide = toast_width(toast_now.text) + 2 * TOAST_PAD, high = LOOK_TOAST_HIGH;
    int mid = toast_mid(), left;
    if (wide > TOAST_W) wide = TOAST_W;
    left = LOOK_TOAST_X - wide / 2;
    if (left < TOAST_PAD) left = TOAST_PAD;
    if (left > (int)RG34XX_FB_WIDTH - TOAST_PAD - wide) left = (int)RG34XX_FB_WIDTH - TOAST_PAD - wide;
    const u32 colour[3] = {LOOK_TOAST_COLOURS};
    toast_at = (struct quick_rect){left, mid - high / 2, left + wide, mid - high / 2 + high};
    page = (volatile u32 *)(LOOK_TOAST_INTO);
#ifdef LOOK_TOAST_BEGIN
    LOOK_TOAST_BEGIN;
#endif
    for (int y = 0; y < high; y++)
        for (int x = 0; x < wide; x++) {
            volatile u32 *in = page + (toast_at.y0 + y) * (int)RG34XX_FB_WIDTH + toast_at.x0 + x;
            toast_ink[y * TOAST_W + x] = *in;
            *in = colour[0];
        }
    (void)LOOK_TOAST_TEXT(toast_at.x0 + TOAST_PAD, mid, toast_now.text, colour[2]);
    for (int y = 0; y < high; y++)
        for (int x = 0; x < wide; x++) {
            volatile u32 *in = page + (toast_at.y0 + y) * (int)RG34XX_FB_WIDTH + toast_at.x0 + x;
            u32 drawn = *in;
            *in = toast_ink[y * TOAST_W + x];
            toast_ink[y * TOAST_W + x] =
                quick_mix(drawn, colour[1], toast_cover(x - 2, y - 2, wide - 4, high - 4, 8)) |
                toast_cover(x, y, wide, high, 10) << 24;
        }
}

/* Its strip of the screen: the menu as it is now, and over it what has come up so far. */
static __attribute__((noinline)) void toast_compose(void) {
    volatile u32 *screen = (volatile u32 *)saver_display;
    int high = toast_at.y1 - toast_at.y0, wide = toast_at.x1 - toast_at.x0, below = 0;
    u32 shown = 256U;
    if (toast_phase != TOAST_STANDS) {
        u32 left = (u32)(boot_ms() - toast_since_ms) * 256U / (TOAST_SLIDE_MS + 1U);
        if (left > 256U) left = 256U;
        if (toast_phase == TOAST_COMES) left = 256U - left;
        shown = 256U - left * left / 256U;
        below = high - high * (int)shown / 256;
    }
    for (int y = 0; y < high; y++) {
        const u32 *hold = saver_hold + (toast_at.y0 + y) * (int)RG34XX_FB_WIDTH + toast_at.x0;
        volatile u32 *to = screen + (toast_at.y0 + y) * (int)RG34XX_FB_WIDTH + toast_at.x0;
        const u32 *ink = toast_ink + (y < below ? 0 : y - below) * TOAST_W;
        for (int x = 0; x < wide; x++) {
            u32 cover = y < below ? 0U : ink[x] >> 24;
            to[x] = cover == 16U ? ink[x] & 0xffffffU : cover ? quick_mix(ink[x], hold[x], cover) : hold[x];
        }
    }
    framebuffer_store_barrier();
}

/* The menu has drawn: the chosen row may be another one now. */
static __attribute__((noinline, minsize)) void toast_settle(void) {
    int high = toast_at.y1 - toast_at.y0;
    toast_at.y0 = toast_mid() - high / 2;
    toast_at.y1 = toast_at.y0 + high;
    level_at = toast_at;
}

/* This one is over: the one that waited takes its place. */
static __attribute__((noinline, minsize)) void toast_over(void) {
    toast_now.kind = toast_next.kind;
    toast_now.stay_ms = toast_next.stay_ms;
    (void)append_text(toast_now.text, 0U, toast_next.text);
    toast_next.kind = 0U;
    toast_rows = 0U;
}

/* Off the screen at once, for the bar, a panel, or the end of the menu. What nobody
 * could read yet comes back. */
static __attribute__((noinline, minsize)) void toast_clear(void) {
    if (level_up != LEVEL_TOAST) return;
    level_release();
    discard_pages(toast_ink, sizeof(toast_ink));
    if (toast_phase == TOAST_GOES ||
        (toast_phase == TOAST_STANDS && toast_now.stay_ms && boot_ms() - toast_since_ms >= TOAST_READ_MS))
        toast_over();
    toast_phase = TOAST_GONE;
}

/* The one way in for the menu itself. The newest is shown, but a notice waits behind a
 * warning. The same text again changes nothing. */
static __attribute__((noinline, minsize)) void toast_say(u32 kind, u32 stay_ms, const char *text) {
#ifdef LOOK_TOAST_NONE
    (void)kind, (void)stay_ms, (void)text;
#else
    struct toast_message *to = &toast_now;
    if (toast_now.kind > kind && toast_phase != TOAST_GOES) to = &toast_next;
    if (to->kind && string_equal(to->text, text) && (to != &toast_now || toast_phase != TOAST_GOES)) return;
    if (!toast_now.kind) toast_phase = TOAST_GONE;
    to->kind = (u8)kind;
    to->stay_ms = (u16)stay_ms;
    (void)append_text(to->text, 0U, text);
    if (to != &toast_now || toast_phase == TOAST_GONE) return;
    /* Another text where one stands: at once, nothing slides. */
    level_uncover();
    toast_draw();
    level_at = toast_at;
    toast_phase = TOAST_STANDS;
    toast_since_ms = boot_ms();
    toast_compose();
#endif
}

/* What stood until now goes. */
static __attribute__((noinline, minsize)) void toast_end(void) {
    if (toast_next.kind && !toast_next.stay_ms) toast_next.kind = 0U;
    if (!toast_now.kind || toast_now.stay_ms) return;
    if (toast_phase == TOAST_GONE) toast_over();
    else toast_phase = TOAST_GOES, toast_since_ms = boot_ms();
}

/* ---- messages from other programs ---- */

/* One line, "notice 3000 update-available": bird-notice.h writes it and says "Notice" on
 * the bar's socket. The menu also looks once when it starts, for what came during a game. */
#define TOAST_FILE LIVE_ROOT "/run/bird/menu-notice"
#define TOAST_TOLD LIVE_ROOT "/run/bird/menu-told" /* each is said once until the handheld is switched off, but for "always" */
#define TOAST_ASLEEP LIVE_ROOT "/run/bird/standby.state" /* bird-standby: the screen is dark, and it says "Notice" after that */
#define TOAST_APPS_READY LIVE_ROOT "/run/bird/application-contract-ready"

/* bird-closing.h: words with a name where their % is, cut to fit. */
static void closing_say(u32 stay_ms, const char *words, const char *name);

static __attribute__((noinline, minsize)) void toast_receive(void) {
    /* always: a warning that progress could be lost. It is said each time and may not be turned off. */
    static const struct { char name[18]; u8 always, word; } known[] = {
        {"update-available", 0U, WORD_UPDATE_AVAILABLE}, {"download-finished", 0U, WORD_DOWNLOAD_FINISHED},
        {"wifi-disconnected", 0U, WORD_WIFI_DISCONNECTED}, {"box-art-finished", 0U, WORD_BOX_ART_FINISHED},
        {"save-not-on-card", 1U, WORD_SAVE_NOT_ON_CARD}, {"saves-may-be-lost", 1U, WORD_SAVES_MAY_BE_LOST},
        {"battery-low", 1U, WORD_BATTERY_LOW}, {"almost-full", 1U, WORD_ALMOST_FULL},
        {"old-save-kept", 0U, WORD_OLD_SAVE_KEPT}};
    char line[64], told[512], *name;
    u32 at = 0U, stay = 0U, length;
    long fd = fixed_open(TOAST_FILE, O_RDONLY | O_CLOEXEC);
    toast_look = 0U;
    if (fd < 0) return;
    sys_close((int)fd);
    fd = fixed_open(TOAST_ASLEEP, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        sys_close((int)fd);
        return;
    }
    fd = fixed_open(TOAST_APPS_READY, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) sys_close((int)fd);
    if (fd < 0 || closing) { /* the start goes first, and what the person waits for */
        toast_look = 1U;
        toast_look_ms = boot_ms() + TOAST_LOOK_MS;
        return;
    }
    (void)read_small_file(TOAST_FILE, line, sizeof(line));
    fixed_unlink(TOAST_FILE);
    while (line[at] && line[at] != ' ') at++;
    while (line[at] == ' ') at++;
    for (; line[at] >= '0' && line[at] <= '9'; at++) stay = stay * 10U + (u32)(line[at] - '0');
    while (line[at] == ' ') at++;
    name = line + at;
    while (line[at] && line[at] != '\n') at++;
    line[at] = 0;
    length = (u32)(line + at - name);
    if (stay < 1000U || stay > 10000U) stay = TOAST_STAY_MS;
    /* A folder only the player can name. The index says each once, and its
     * list is written by now, so the row is there (Settings > Games). */
    if (string_starts_with(name, "unknown-folder ")) {
        if (menu_lock == MENU_LOCK_KIDS) return;
        menu_hidden &= ~HIDDEN_BIT(MENU_NODE_MANAGE_GAMES_FOLDERS);
        if (read_setting(SETTING_NOTIFICATIONS) == 1U) return;
        closing_say(stay, menu_word[WORD_NEW_FOLDER], name + 15);
        return;
    }
    /* The library index says this once for a card, with the system they are from. */
    if (string_starts_with(name, "saves-copied ")) {
        if (menu_lock != MENU_LOCK_KIDS && read_setting(SETTING_NOTIFICATIONS) != 1U)
            closing_say(stay, menu_word[WORD_SAVES_COPIED], name + 13);
        return;
    }
    for (u32 i = 0U; i < sizeof(known) / sizeof(known[0]); i++) {
        if (!string_equal(known[i].name, name)) continue;
        /* The files changed even if this notice is hidden or was already
         * shown. The usual idle work will fetch only visible pictures. */
        if (known[i].word == WORD_BOX_ART_FINISHED) {
            close_art();
            forget_pictures();
        }
        if (menu_lock == MENU_LOCK_KIDS) return;
        /* Every other program's note comes through here, so this is where Settings >
         * System > Notifications decides (docs/MENU.md, Notifications). */
        if (!known[i].always && read_setting(SETTING_NOTIFICATIONS) == 1U) return;
        told[0] = 0;
        if (!known[i].always) (void)read_small_file(TOAST_TOLD, told, sizeof(told));
        for (const char *c = told; *c; c++)
            if ((c == told || c[-1] == '\n') && string_starts_with(c, name) && c[length] == '\n') return;
        fd = known[i].always ? -1 : fixed_create(TOAST_TOLD, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
        if (fd >= 0) {
            line[at] = '\n';
            (void)write_exact((int)fd, name, length + 1U);
            sys_close((int)fd);
        }
        toast_say(line[0] == 'w' ? TOAST_WARNING : TOAST_NOTICE, stay, menu_word[known[i].word]);
        return;
    }
}

/* ---- in the loop ---- */

/* The screen is slow to read, a quarter of a microsecond for four pixels (an uncached load,
 * tools/a53/README.md). So the copy that all drawing goes to is made in pieces of about
 * 2 ms, and a press never waits for more than one. What is drawn meanwhile starts it again. */
static __attribute__((noinline, minsize)) int toast_copied(void) {
    u32 rows = TOAST_ROWS;
    if (framebuffer_drawn || !toast_rows) {
        framebuffer_drawn = 0U;
        toast_rows = 0U;
        toast_tries++;
    }
    if (toast_tries > TOAST_TRIES) rows = RG34XX_FB_HEIGHT; /* a look that always moves */
    copy_pixels(saver_hold + toast_rows * RG34XX_FB_WIDTH,
                (volatile u32 *)fb + toast_rows * RG34XX_FB_WIDTH, rows * RG34XX_FB_WIDTH);
    toast_rows = (u16)(toast_rows + rows);
    if (toast_rows < RG34XX_FB_HEIGHT) return 0;
    toast_rows = 0U;
    toast_tries = 0U;
    return 1;
}

static __attribute__((noinline, minsize)) void toast_service(void) {
    u64 now = boot_ms(), since;
    if (toast_look && now >= toast_look_ms) toast_receive();
    if (!toast_now.kind || level_up == LEVEL_BAR || saver || menu_dim_level || beside == BESIDE_SLIDING ||
        framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) {
        toast_rows = 0U;
        return;
    }
    if (toast_phase == TOAST_GONE) {
        if (!toast_copied()) return;
        level_own(LEVEL_TOAST);
        toast_draw();
        level_at = toast_at;
        toast_phase = TOAST_COMES;
        toast_since_ms = now;
    }
    since = now - toast_since_ms;
    if (toast_phase == TOAST_COMES && since >= TOAST_SLIDE_MS) {
        toast_phase = TOAST_STANDS;
        toast_since_ms = now;
    } else if (toast_phase == TOAST_STANDS) {
        if (!toast_now.stay_ms || since < toast_now.stay_ms) return;
        toast_phase = TOAST_GOES;
        toast_since_ms = now;
    }
    if (toast_phase == TOAST_GOES && now - toast_since_ms >= TOAST_SLIDE_MS) toast_clear();
    else toast_compose();
}

static __attribute__((noinline, minsize)) u64 toast_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due = now + TOAST_STEP_MS;
    /* What waits behind something else has no time of its own, and timeout_ms may be "forever". */
    if (!toast_now.kind || saver || menu_dim_level || level_up == LEVEL_BAR || beside == BESIDE_SLIDING) {
        if (!toast_look) return timeout_ms;
        due = toast_look_ms;
    } else if (toast_phase == TOAST_STANDS) {
        if (!toast_now.stay_ms) return timeout_ms;
        due = toast_since_ms + toast_now.stay_ms;
    } else if (toast_rows) due = now;
    due = due > now ? due - now : 0U;
    return due < timeout_ms ? due : timeout_ms;
}
