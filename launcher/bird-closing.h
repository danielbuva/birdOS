/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The game that was left still closes behind the menu (docs/RETURN_PATH.md, The menu
 * first). The menu is used as always. What would leave it waits here: another game, the
 * same one, an app, a restart, power off. A small message says so (bird-toast.h), and a
 * game that only closes is named once it has taken a second. B or moving on takes a
 * waiting game back, only B a restart or power off. Sleep never waits. Nothing waits for
 * ever: after 28 s the menu is left all the same, and the supervisor asks once more.
 * Who presses the exit buttons a second time means the game, which is on its way out:
 * for the first two seconds Select and Start do nothing here.
 * Part of bird-launcher.c. The file is there before the menu starts or not at all:
 * without it this is one look for it at the start, and nothing after. */

#define CLOSING_GAME LIVE_ROOT "/run/bird/content-runner-closing.state"
enum { CLOSING_WAITS_MS = 300, CLOSING_ALONE_MS = 1000, CLOSING_LOOK_MS = 20, CLOSING_IDLE_MS = 100, CLOSING_LONGEST_MS = 28000,
       CLOSING_AGAIN_MS = 2000 };

static char closing_name[64];                    /* as the menu keeps names, in capitals */
static u32 closing_game;                         /* its number in the catalog, or none */
static u64 closing_look_ms, closing_tell_ms, closing_end_ms; /* closing_tell_ms 0: it was said */
static u64 closing_again_ms;                     /* until then the exit buttons are the game's */
static struct pending_launch_state closing_next; /* what opens when it is gone */
static int closing_leave;                        /* or how the menu is left then */

/* Its name as the lists show it, from the line "path=" in the file. */
static __attribute__((noinline, minsize)) void closing_read(void) {
    char text[1024];
    long got = read_small_file(CLOSING_GAME, text, sizeof(text));
    u32 at = 0U, length = 0U;
    const char *from;
    closing_game = ~0U;
    (void)append_text(closing_name, 0U, "...");
    if (got <= 0) return;
    while (at < (u32)got && !(string_starts_with(text + at, "path=") && (!at || text[at - 1U] == '\n'))) at++;
    if (at >= (u32)got) return;
    from = text + at + 5U;
    while (from[length] && from[length] != '\n') length++;
    closing_game = catalog_find_entry_by_path(from, length);
    if (closing_game < catalog.entry_count) {
        from = catalog_entry_name(closing_game);
        length = string_length(from);
    } else { /* the file's name without its ending */
        for (at = length; at && from[at - 1U] != '/'; at--) {}
        from += at;
        length -= at;
        for (at = length; at > 1U && from[at - 1U] != '.'; at--) {}
        if (at > 1U) length = at - 1U;
    }
    if (!length) return;
    if (length >= sizeof(closing_name)) length = sizeof(closing_name) - 1U;
    for (at = 0U; at < length; at++)
        closing_name[at] = from[at] >= 'a' && from[at] <= 'z' ? (char)(from[at] - 32) : from[at];
    closing_name[length] = 0;
}

/* Only "no such file" says that nothing closes. */
static int closing_there(void) {
    long file = fixed_open(CLOSING_GAME, O_RDONLY | O_CLOEXEC);
    if (file >= 0) sys_close((int)file);
    return file != -ENOENT;
}

static __attribute__((noinline, minsize)) void closing_begin(void) {
    if (!closing_there()) return;
    closing_read();
    closing = 1U;
    closing_look_ms = boot_ms();
    closing_tell_ms = closing_look_ms + CLOSING_ALONE_MS;
    closing_again_ms = closing_look_ms + CLOSING_AGAIN_MS;
}

static int closing_exit_again(u16 code) {
    return (code == BTN_SELECT || code == BTN_START) && boot_ms() < closing_again_ms;
}

static int closing_power(void) { return closing_leave == ACTION_REBOOT || closing_leave == ACTION_SHUTDOWN; }
static int closing_waits(void) { return closing_leave != ACTION_NONE || closing_next.kind != PENDING_LAUNCH_NONE; }

/* A sentence with a name for its %, in the look's letters, short enough for the screen:
 * the name gets shorter, not the words. */
static __attribute__((noinline, minsize)) void closing_say(u32 stay_ms, const char *words, const char *name) {
    char line[TOAST_LINE], cased[2][80];
    u32 at, all, keep;
#ifdef LOOK_TOAST_WORDS
    /* A language with letters of its own is in no look's: then all of it is the menu's. */
    int own = 1;
    for (const char *c = words; *c; c++) own &= !language_byte(*c);
    if (own) {
        name = LOOK_TOAST_NAME(name, cased[0], sizeof(cased[0]));
        words = LOOK_TOAST_WORDS(words, cased[1], sizeof(cased[1]));
    }
#else
    (void)cased;
#endif
    all = keep = (u32)string_length(name);
    if (keep > 60U) keep = 57U;
    for (;; keep--) {
        at = 0U;
        for (const char *c = words; *c && at + keep + 4U < sizeof(line); c++) {
            if (*c != '%') {
                line[at++] = *c;
                continue;
            }
            for (u32 i = 0U; i < keep; i++) line[at++] = name[i];
            if (keep < all) {
                while (at && line[at - 1U] == ' ') at--;
                at = append_text(line, at, "...");
            }
        }
        line[at] = 0;
        if (keep < 4U || toast_width(line) <= TOAST_W - 2 * TOAST_PAD) break;
    }
    toast_say(TOAST_NOTICE, stay_ms, line);
}

static __attribute__((noinline, minsize)) void closing_tell(void) {
    closing_tell_ms = 0U;
    if (closing_leave == ACTION_REBOOT) closing_say(0U, menu_word[WORD_RESTARTS_NEXT], "");
    else if (closing_leave == ACTION_SHUTDOWN) closing_say(0U, menu_word[WORD_TURNS_OFF_NEXT], "");
    else if (closing_next.kind == PENDING_LAUNCH_NONE)
        closing_say(closing_leave == ACTION_NONE ? TOAST_STAY_MS : 0U, menu_word[WORD_CLOSING], closing_name);
    else
        closing_say(0U, menu_word[closing_next.kind == PENDING_LAUNCH_GAME && closing_next.index == closing_game
                                      ? WORD_OPENS_AGAIN_NEXT : WORD_OPENS_NEXT],
                    pending_launch_name(&closing_next));
}

/* Does this wait? 1: it does now, in place of what waited before, and the menu stays. A
 * restart or power off that waits stays too, whatever is picked. */
static __attribute__((noinline, minsize)) int closing_holds(const struct pending_launch_state *launch, int leave) {
    u64 now = boot_ms();
    if (leave == ACTION_SLEEP || leave == ACTION_RECOVER) return 0;
    if (launch && launch->kind == PENDING_LAUNCH_TOOL && menu_node[launch->index].target == ACTION_SLEEP) return 0;
    if (closing_power()) return 1;
    closing_next.kind = PENDING_LAUNCH_NONE;
    closing_leave = ACTION_NONE;
    if (launch) closing_next = *launch;
    else closing_leave = leave;
    closing_look_ms = now;
    closing_end_ms = now + CLOSING_LONGEST_MS;
    /* A line that stands says the new one at once. */
    if (toast_now.kind) closing_tell_ms = now;
    else if (!closing_tell_ms || closing_tell_ms > now + CLOSING_WAITS_MS) closing_tell_ms = now + CLOSING_WAITS_MS;
    return 1;
}

static __attribute__((noinline, minsize)) void closing_take_back(void) {
    closing_next.kind = PENDING_LAUNCH_NONE;
    closing_leave = ACTION_NONE;
    closing_tell_ms = 0U;
    toast_end();
}

/* Something else was pressed: a waiting game must not open by surprise. */
static __attribute__((noinline, minsize)) void closing_moved(void) {
    if (closing_waits() && !closing_power()) closing_take_back();
}

static __attribute__((noinline, minsize)) u64 closing_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait = closing_look_ms > now ? closing_look_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* Once a loop turn, after the buttons. Its answer is how the menu is left. */
static __attribute__((noinline, minsize)) int closing_service(void) {
    u64 now = boot_ms();
    if (now < closing_look_ms) return ACTION_NONE;
    closing_look_ms = now + (closing_waits() ? CLOSING_LOOK_MS : CLOSING_IDLE_MS);
    if (closing_there() && !(closing_waits() && now >= closing_end_ms)) {
        if (closing_tell_ms && now >= closing_tell_ms) closing_tell();
        return ACTION_NONE;
    }
    closing = 0U;
    if (closing_leave != ACTION_NONE) return closing_leave;
    return start_launch(&closing_next);
}
