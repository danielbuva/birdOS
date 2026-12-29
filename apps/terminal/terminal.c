/* A command line for the buttons (apps/terminal/README.md).
 *
 * libvterm understands what programs send. This file draws its cells into the kit's
 * canvas, keeps the lines that scrolled away and turns buttons into keys. Nothing runs
 * while nothing changes: the kit sleeps on the buttons and on the shell's output. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pty.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
#include <vterm.h>
#include "../kit/bird-kit.h"
#include "font.h"

#define COUNT(a) ((int)(sizeof(a) / sizeof(*(a))))
#define KEY_ROW 28
#define KEYS_Y (KIT_H - 5 * (KEY_ROW + 6))
#define HELP_H 24
#define PAST 2000               /* lines kept after they scrolled away */
#define COLUMNS 90
#define ROWS 30
#define COMMANDS 40

struct cell {
    uint32_t letter;            /* 0 an empty cell */
    uint32_t ink, paper;        /* 0xRRGGBB, underline and strike in the top byte of ink */
};
#define UNDER 0x1000000U
#define STRIKE 0x2000000U
struct line {
    int count;
    struct cell *cell;
};

static VTerm *term;
static VTermScreen *screen;
static int columns, rows, cell_w, cell_h;
static bool small, typing = true, control, cursor_shown = true, full, quit;
static bool shell_output, shell_failed;
static VTermPos cursor;
static bool dirty[ROWS];
static struct line past[PAST];
static int past_first, past_count, back;    /* back: how far the person looks up */
static struct pollfd pty = { -1, POLLIN, 0 };
static pid_t shell;
/* What a command line needs most often is on the first page. */
static const char *const pages[3] = {
    "1234567890qwertyuiopasdfghjkl/zxcvbnm.-|",
    "1234567890QWERTYUIOPASDFGHJKL~ZXCVBNM*_$",
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~        ",
};
static struct kit_keys keys = { .y = KEYS_Y, .row_height = KEY_ROW, .pages = pages, .row = 1,
                                .action = { "SPACE", "TAB", "CTRL", "ENTER" },
                                .code = { ' ', KIT_KEY_TAB, KIT_KEY_CTRL, KIT_KEY_ENTER }, .actions = 4 };

/* ---- Drawing ---- */

static int find(const uint16_t *codes, int count, uint32_t letter)
{
    if (letter >= 32 && letter < 127)
        return (int)letter - 32;
    int low = 95, high = count - 1;
    while (low <= high) {
        int middle = (low + high) / 2;
        if (codes[middle] == letter)
            return middle;
        if (codes[middle] < letter)
            low = middle + 1;
        else
            high = middle - 1;
    }
    return '?' - 32;
}

static void draw_cell(uint32_t *out, struct cell c, bool turned)
{
    uint32_t ink = c.ink & 0xffffff, paper = c.paper;
    if (turned) {
        paper = KIT_ACTIVE;
        ink = KIT_ACTIVE_TEXT;
    }
    int at = c.letter <= 32 ? 0 : small ? find(code_8x16, COUNT(code_8x16), c.letter)
                                        : find(code_12x24, COUNT(code_12x24), c.letter);
    for (int line = 0; line < cell_h; line++, out += KIT_W) {
        /* Both rows are left-aligned in 8 or 16 bits. */
        unsigned bits = small ? (unsigned)glyph_8x16[at][line] << 8 : glyph_12x24[at][line];
        if ((c.ink & UNDER && line == cell_h - 2) || (c.ink & STRIKE && line == cell_h / 2))
            bits = 0xffff;
        for (int i = 0; i < cell_w; i++, bits <<= 1)
            out[i] = bits & 0x8000 ? ink : paper;
    }
}

static struct cell cell_at(VTermPos at)
{
    VTermScreenCell from;
    struct cell c = { 0, KIT_TEXT, KIT_BACK };
    if (!vterm_screen_get_cell(screen, at, &from))
        return c;
    vterm_screen_convert_color_to_rgb(screen, &from.fg);
    vterm_screen_convert_color_to_rgb(screen, &from.bg);
    c.ink = (uint32_t)from.fg.rgb.red << 16 | (uint32_t)from.fg.rgb.green << 8 | from.fg.rgb.blue;
    c.paper = (uint32_t)from.bg.rgb.red << 16 | (uint32_t)from.bg.rgb.green << 8 | from.bg.rgb.blue;
    if (from.attrs.reverse) {
        uint32_t ink = c.ink;
        c.ink = c.paper;
        c.paper = ink;
    }
    c.letter = from.attrs.conceal || from.chars[0] == (uint32_t)-1 ? 0 : from.chars[0];
    c.ink |= (from.attrs.underline ? UNDER : 0) | (from.attrs.strike ? STRIKE : 0);
    return c;
}

static void draw_rows(void)
{
    for (int row = 0; row < rows; row++) {
        if (!dirty[row])
            continue;
        dirty[row] = false;
        int line = past_count - back + row;
        const struct line *old = back && line < past_count ? &past[(past_first + line) % PAST] : NULL;
        uint32_t *out = kit_rows(row * cell_h, cell_h);
        for (int column = 0; column < columns; column++) {
            struct cell c = { 0, KIT_TEXT, KIT_BACK };
            VTermPos at = { row - back, column };
            if (old && column < old->count)
                c = old->cell[column];
            else if (!old)
                c = cell_at(at);
            draw_cell(out + column * cell_w, c, !back && cursor_shown && at.row == cursor.row && at.col == cursor.col);
        }
        kit_changed(0, row * cell_h, columns * cell_w, cell_h);
    }
}

static void all_dirty(void)
{
    for (int i = 0; i < ROWS; i++)
        dirty[i] = true;
}

static void draw_help(void)
{
    int y = typing ? KEYS_Y - HELP_H : KIT_H - HELP_H;
    char text[96];
    if (back)
        snprintf(text, sizeof(text), kit_word("%d LINES BACK   R2 DOWN   L2 UP   B GO TO END"), back);
    else if (control)
        snprintf(text, sizeof(text), "%s", kit_word("CTRL: PRESS ANOTHER KEY   L1 CANCEL"));
    else if (typing)
        snprintf(text, sizeof(text), "%s", kit_word("A TYPE  B DELETE  START ENTER  X LIST  Y SHIFT  SELECT HIDE"));
    else
        snprintf(text, sizeof(text), "%s", kit_word("A ENTER  B ESC  Y CTRL+C  X LIST  SELECT KEYS  MENU EXIT"));
    kit_fill(0, y, KIT_W, HELP_H, KIT_PANEL);
    kit_hint_center(0, KIT_W, y + 5, back || control ? KIT_ACTIVE : KIT_QUIET, KIT_PANEL, text);
}

/* The keyboard, the letters' size or both changed. */
static void arrange(void)
{
    int w = small ? 8 : 12, h = small ? 16 : 24;
    int across = KIT_W / w, down = ((typing ? KEYS_Y : KIT_H) - HELP_H) / h;
    bool first = !cell_w;
    cell_w = w;
    cell_h = h;
    back = 0;
    if (!first)
        kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    if (across != columns || down != rows) {
        columns = across;
        rows = down;
        vterm_set_size(term, rows, columns);
        struct winsize size = { .ws_row = (unsigned short)rows, .ws_col = (unsigned short)columns };
        ioctl(pty.fd, TIOCSWINSZ, &size);
    }
    vterm_screen_flush_damage(screen);
    /* Before the first read, only the cursor differs from the kit's blank screen. */
    if (first) {
        memset(dirty, 0, sizeof(dirty));
        if (cursor_shown && cursor.row >= 0 && cursor.row < rows)
            dirty[cursor.row] = true;
    } else
        all_dirty();
    draw_rows();
    draw_help();
    if (typing)
        kit_keys_draw(&keys);
}

static void look(int lines)
{
    int to = back + lines;
    to = to < 0 ? 0 : to > past_count ? past_count : to;
    if (full || to == back)     /* a full-screen program has no past */
        return;
    back = to;
    all_dirty();
    draw_rows();
    draw_help();
}

/* ---- What libvterm reports ---- */

static int on_damage(VTermRect r, void *user)
{
    (void)user;
    if (back)
        return 1;
    for (int row = r.start_row; row < r.end_row && row < ROWS; row++)
        dirty[row] = true;
    return 1;
}

static int on_cursor(VTermPos at, VTermPos old, int visible, void *user)
{
    (void)visible;
    (void)user;
    if (!back && old.row >= 0 && old.row < ROWS)
        dirty[old.row] = true;
    if (!back && at.row >= 0 && at.row < ROWS)
        dirty[at.row] = true;
    cursor = at;
    return 1;
}

static int on_property(VTermProp property, VTermValue *value, void *user)
{
    (void)user;
    if (property == VTERM_PROP_CURSORVISIBLE) {
        cursor_shown = value->boolean;
        if (!back && cursor.row >= 0 && cursor.row < ROWS)
            dirty[cursor.row] = true;
    } else if (property == VTERM_PROP_ALTSCREEN)
        full = value->boolean;
    return 1;
}

static int on_push(int count, const VTermScreenCell *cells, void *user)
{
    (void)cells;
    (void)user;
    /* The line is still the top one of the screen, and cell_at() knows its colours. */
    struct cell line[COLUMNS];
    int used = 0;
    for (int i = 0; i < count && i < COLUMNS; i++) {
        line[i] = cell_at((VTermPos){ 0, i });
        if (line[i].letter || line[i].paper != KIT_BACK)
            used = i + 1;
    }
    struct line *into;
    if (past_count == PAST) {
        into = &past[past_first];
        past_first = (past_first + 1) % PAST;
        free(into->cell);
    } else
        into = &past[(past_first + past_count++) % PAST];
    into->cell = used ? malloc(sizeof(*line) * (size_t)used) : NULL;
    into->count = into->cell ? used : 0;
    if (into->cell)
        memcpy(into->cell, line, sizeof(*line) * (size_t)used);
    /* New output doesn't move what the person is reading. */
    if (back && back < past_count)
        back++;
    return 1;
}

static int on_pop(int count, VTermScreenCell *cells, void *user)
{
    (void)user;
    if (!past_count)
        return 0;
    struct line *from = &past[(past_first + --past_count) % PAST];
    memset(cells, 0, sizeof(*cells) * (size_t)count);
    for (int i = 0; i < count; i++) {
        struct cell c = i < from->count ? from->cell[i] : (struct cell){ 0, KIT_TEXT, KIT_BACK };
        cells[i].width = 1;
        cells[i].chars[0] = c.letter;
        cells[i].attrs.underline = !!(c.ink & UNDER);
        cells[i].attrs.strike = !!(c.ink & STRIKE);
        vterm_color_rgb(&cells[i].fg, c.ink >> 16 & 255, c.ink >> 8 & 255, c.ink & 255);
        vterm_color_rgb(&cells[i].bg, c.paper >> 16 & 255, c.paper >> 8 & 255, c.paper & 255);
    }
    free(from->cell);
    *from = (struct line){ 0 };
    return 1;
}

static int on_clear(void *user)
{
    (void)user;
    while (past_count) {
        struct line *line = &past[(past_first + --past_count) % PAST];
        free(line->cell);
        *line = (struct line){ 0 };
    }
    back = 0;
    return 1;
}

static void on_output(const char *text, size_t length, void *user)
{
    (void)user;
    while (length) {
        ssize_t n = write(pty.fd, text, length);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)             /* a program that reads nothing: drop it, never block */
            return;
        text += n;
        length -= (size_t)n;
    }
}

/* ---- The shell ---- */

static void read_shell(void *unused)
{
    static char text[16384];
    int64_t end = kit_now() + 12;       /* then a picture, so a flood stays visible and stoppable */
    int was = back;
    (void)unused;
    do {
        ssize_t n = read(pty.fd, text, sizeof(text));
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0 && errno == EAGAIN)
            break;
        if (n <= 0) {
            shell_failed = !shell_output;
            pty.events = 0;
            close(pty.fd);
            pty.fd = -1;
            quit = true;
            kit_post();
            return;
        }
        shell_output = true;
        vterm_input_write(term, text, (size_t)n);
    } while (kit_now() < end);
    vterm_screen_flush_damage(screen);
    if (!back)
        draw_rows();
    if (was != back)
        draw_help();
}

static const char *terminal_name(void)
{
    static const char *const names[] = { "xterm-256color", "xterm", "linux" };
    static const char *const places[] = { "/usr/share/terminfo", "/usr/lib/terminfo", "/lib/terminfo", "/etc/terminfo" };
    char path[96];
    for (int i = 0; i < COUNT(names); i++)
        for (int k = 0; k < COUNT(places); k++) {
            snprintf(path, sizeof(path), "%s/%c/%s", places[k], names[i][0], names[i]);
            if (!access(path, R_OK))
                return names[i];
        }
    return "xterm";
}

static bool start_shell(void)
{
    struct winsize size = { .ws_row = (unsigned short)rows, .ws_col = (unsigned short)columns };
    shell = forkpty(&pty.fd, NULL, NULL, &size);
    if (shell < 0)
        return false;
    if (!shell) {
        const char *home = getenv("TERMINAL_HOME");
        home = home ? home : "/storage";
        setenv("HOME", home, 1);
        setenv("TERM", terminal_name(), 1);
        setenv("LANG", "C.UTF-8", 1);
        setenv("SHELL", "/bin/bash", 1);
        setenv("PS1", "\\[\\e[33m\\]\\w\\[\\e[0m\\] # ", 1);
        /* Every command is remembered at once, for the list on X and for a power cut. */
        setenv("PROMPT_COMMAND", "history -a", 1);
        setenv("HISTCONTROL", "ignoreboth:erasedups", 1);
        static const char *const ours[] = { "BIRD_APP", "BIRD_HOME", "BIRD_FILES", "LD_LIBRARY_PATH",
                                            "TERMINAL_HOME", "KIT_FB", "KIT_PAD", "KIT_RUN" };
        for (int i = 0; i < COUNT(ours); i++)
            unsetenv(ours[i]);
        if (chdir(home))
            (void)!chdir("/");
        /* A script that starts this in the background ignores CTRL+C, and that is inherited. */
        static const int usual[] = { SIGPIPE, SIGINT, SIGQUIT, SIGHUP, SIGTERM, SIGTSTP, SIGTTIN, SIGTTOU, SIGCHLD };
        for (int i = 0; i < COUNT(usual); i++)
            signal(usual[i], SIG_DFL);
        execl("/bin/bash", "-bash", (char *)NULL);
        execl("/bin/sh", "-sh", (char *)NULL);
        _exit(127);
    }
    if (fcntl(pty.fd, F_SETFL, O_NONBLOCK) || fcntl(pty.fd, F_SETFD, FD_CLOEXEC)) {
        close(pty.fd);
        kill(shell, SIGHUP);
        return false;
    }
    return true;
}

/* ---- Buttons and keys ---- */

static void type(uint32_t letter)
{
    VTermModifier with = control ? VTERM_MOD_CTRL : VTERM_MOD_NONE;
    look(-back);
    if (letter < 32 || letter == 127) {     /* a real keyboard's CTRL */
        char raw = (char)letter;
        on_output(&raw, 1, NULL);
    } else if (control && letter >= 'A' && letter <= 'Z')
        vterm_keyboard_unichar(term, letter + 32, with);
    else
        vterm_keyboard_unichar(term, letter, with);
    if (control) {
        control = false;
        draw_help();
    }
}

static void key(VTermKey code)
{
    look(-back);
    vterm_keyboard_key(term, code, control ? VTERM_MOD_CTRL : VTERM_MOD_NONE);
    if (control) {
        control = false;
        draw_help();
    }
}

static void type_code(int code)
{
    switch (code) {
    case KIT_KEY_MOVED: case KIT_KEY_PAGE: break;
    case KIT_KEY_CTRL: control = !control; draw_help(); break;
    case KIT_KEY_DELETE: key(VTERM_KEY_BACKSPACE); break;
    case KIT_KEY_ENTER: key(VTERM_KEY_ENTER); break;
    case KIT_KEY_TAB: key(VTERM_KEY_TAB); break;
    case KIT_KEY_ESCAPE: key(VTERM_KEY_ESCAPE); break;
    case KIT_KEY_UP: key(VTERM_KEY_UP); break;
    case KIT_KEY_DOWN: key(VTERM_KEY_DOWN); break;
    case KIT_KEY_LEFT: key(VTERM_KEY_LEFT); break;
    case KIT_KEY_RIGHT: key(VTERM_KEY_RIGHT); break;
    case KIT_KEY_HOME: key(VTERM_KEY_HOME); break;
    case KIT_KEY_END: key(VTERM_KEY_END); break;
    case KIT_KEY_PAGE_UP: key(VTERM_KEY_PAGEUP); break;
    case KIT_KEY_PAGE_DOWN: key(VTERM_KEY_PAGEDOWN); break;
    case KIT_KEY_FORWARD_DELETE: key(VTERM_KEY_DEL); break;
    default:
        if (code > 0 && code < 0x110000)
            type((uint32_t)code);
    }
}

/* The last different commands, newest first, then a few that help to look around. */
static int commands(char *text[COMMANDS])
{
    static const char *const useful[] = { "df -h", "free -m", "top", "ls -la", "dmesg | tail -50", "ip addr" };
    static char tail[16384];
    const char *home = getenv("TERMINAL_HOME");
    char path[512];
    int count = 0;
    snprintf(path, sizeof(path), "%s/.bash_history", home ? home : "/storage");
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = 0;
    if (fd >= 0) {
        off_t end = lseek(fd, 0, SEEK_END), from = end > (off_t)sizeof(tail) - 1 ? end - (off_t)sizeof(tail) + 1 : 0;
        n = pread(fd, tail, sizeof(tail) - 1, from);
        close(fd);
        n = n < 0 ? 0 : n;
    }
    while (n && tail[n - 1] == '\n')
        n--;
    tail[n] = 0;
    while (n && count < COMMANDS - COUNT(useful)) {
        char *line = memrchr(tail, '\n', (size_t)n);
        char *start = line ? line + 1 : tail;
        bool again = !*start || *start == '#';
        for (int i = 0; i < count && !again; i++)
            again = !strcmp(text[i], start);
        if (!again)
            text[count++] = start;
        if (!line)
            break;
        n = line - tail;
        *line = 0;
    }
    for (int i = 0; i < COUNT(useful); i++) {
        bool again = false;
        for (int k = 0; k < count && !again; k++)
            again = !strcmp(text[k], useful[i]);
        if (!again)
            text[count++] = (char *)useful[i];
    }
    return count;
}

static bool at_prompt(void)
{
    return tcgetpgrp(pty.fd) == shell;
}

static void save_size(void)
{
    char path[512];
    const char *home = getenv("HOME");
    snprintf(path, sizeof(path), "%s/small", home ? home : "/tmp");
    if (!small)
        unlink(path);
    else {
        int fd = open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
        if (fd >= 0)
            close(fd);
    }
}

static void show_list(void)
{
    char *found[COMMANDS];
    const char *item[COMMANDS + 1];
    int count = commands(found);
    item[0] = small ? "BIG LETTERS" : "SMALL LETTERS";
    for (int i = 0; i < count; i++)
        item[i + 1] = found[i];
    int chosen = kit_choose("INSERT INTO COMMAND LINE", item, count + 1);
    if (!chosen) {
        small = !small;
        arrange();
        save_size();
    } else if (chosen > 0 && !quit) {
        look(-back);
        /* Without ENTER: the person reads it once more, or changes it. */
        for (const char *c = found[chosen - 1]; *c; c++)
            on_output(c, 1, NULL);
    }
}

static void leave(void)
{
    if (at_prompt() || kit_confirm("LEAVE", "A program is still running. If you exit, it will stop.", "LEAVE", "STAY"))
        quit = true;
}

static void button(struct kit_event e)
{
    bool press = e.type == KIT_PRESS;
    switch (e.code) {               /* the same with and without the keyboard */
    case KIT_L2: look(rows - 1); return;
    case KIT_R2: look(1 - rows); return;
    case KIT_STICK2_UP: look(3); return;
    case KIT_STICK2_DOWN: look(-3); return;
    case KIT_STICK_UP: key(VTERM_KEY_UP); return;
    case KIT_STICK_DOWN: key(VTERM_KEY_DOWN); return;
    case KIT_STICK_LEFT: key(VTERM_KEY_LEFT); return;
    case KIT_STICK_RIGHT: key(VTERM_KEY_RIGHT); return;
    case KIT_L1: if (press) type_code(KIT_KEY_CTRL); return;
    case KIT_R1: if (press) key(VTERM_KEY_TAB); return;
    case KIT_START: if (press) key(VTERM_KEY_ENTER); return;
    case KIT_X: if (press) show_list(); return;
    case KIT_MENU: if (press) leave(); return;
    case KIT_SELECT:
        if (press) {
            typing = !typing;
            arrange();
        }
        return;
    case KIT_B:
        if (back && press) {
            look(-back);
            return;
        }
        break;
    }
    if (typing) {
        type_code(kit_keys_event(&keys, e));
        return;
    }
    switch (e.code) {
    case KIT_UP: key(VTERM_KEY_UP); break;
    case KIT_DOWN: key(VTERM_KEY_DOWN); break;
    case KIT_LEFT: key(VTERM_KEY_LEFT); break;
    case KIT_RIGHT: key(VTERM_KEY_RIGHT); break;
    case KIT_A: if (press) key(VTERM_KEY_ENTER); break;
    case KIT_B: if (press) key(VTERM_KEY_ESCAPE); break;
    case KIT_Y: if (press) type(3); break;
    }
}

static void first_time(void)
{
    char path[512];
    const char *home = getenv("HOME");
    snprintf(path, sizeof(path), "%s/seen", home ? home : "/tmp");
    if (!access(path, F_OK))
        return;
    kit_message("FULL SYSTEM ACCESS", "Commands here can change and delete anything on the card, also games and saves.");
    int fd = open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
    if (fd >= 0)
        close(fd);
}

int main(void)
{
    static const VTermScreenCallbacks callbacks = {
        .damage = on_damage, .movecursor = on_cursor, .settermprop = on_property,
        .sb_pushline = on_push, .sb_popline = on_pop, .sb_clear = on_clear };
    char path[512];
    snprintf(path, sizeof(path), "%s/small", getenv("HOME") ? getenv("HOME") : "/tmp");
    small = !access(path, F_OK);
    columns = KIT_W / (small ? 8 : 12);
    rows = (KEYS_Y - HELP_H) / (small ? 16 : 24);
    signal(SIGPIPE, SIG_IGN);
    term = vterm_new(rows, columns);
    if (!term || !start_shell()) {
        fputs("terminal: no shell\n", stderr);
        return 1;
    }
    if (!kit_open(KIT_KEYBOARD)) {
        fputs("terminal: no panel or no buttons\n", stderr);
        return 1;
    }
    vterm_set_utf8(term, 1);
    vterm_output_set_callback(term, on_output, NULL);
    screen = vterm_obtain_screen(term);
    vterm_screen_set_callbacks(screen, &callbacks, NULL);
    vterm_screen_enable_altscreen(screen, 1);
    vterm_screen_set_damage_merge(screen, VTERM_DAMAGE_ROW);
    VTermColor ink, paper;
    vterm_color_rgb(&ink, KIT_TEXT >> 16 & 255, KIT_TEXT >> 8 & 255, KIT_TEXT & 255);
    vterm_color_rgb(&paper, KIT_BACK >> 16 & 255, KIT_BACK >> 8 & 255, KIT_BACK & 255);
    vterm_screen_set_default_colors(screen, &ink, &paper);
    vterm_state_set_bold_highbright(vterm_obtain_state(term), 1);
    vterm_screen_reset(screen, 1);
    arrange();
    first_time();
    kit_watch(&pty, 1, read_shell, NULL);
    while (!quit) {
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_QUIT)
            break;
        if (e.type == KIT_CHAR)
            type_code(e.code);
        else if (e.type == KIT_PRESS || e.type == KIT_REPEAT)
            button(e);
    }
    /* Closing its terminal ends the shell and what it started. */
    if (pty.fd >= 0)
        close(pty.fd);
    kill(shell, SIGHUP);
    /* Let a slow shell finish for up to half a second. A prompt exit
     * wakes us at once. Only poll by time if a descriptor is unavailable. */
    struct pollfd child = { (int)syscall(SYS_pidfd_open, shell, 0), POLLIN, 0 };
    int64_t until = kit_now() + 500;
    while (!waitpid(shell, NULL, WNOHANG)) {
        int left = (int)(until - kit_now());
        if (left <= 0)
            break;
        if (poll(&child, 1, child.fd < 0 && left > 25 ? 25 : left) < 0 && errno != EINTR)
            break;
    }
    if (child.fd >= 0)
        close(child.fd);
    kit_close();
    vterm_free(term);
    on_clear(NULL);
    /* A shell that could not even start gets the usual app error screen. */
    return shell_failed ? 1 : 0;
}
