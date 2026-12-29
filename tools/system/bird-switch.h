/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * From one game straight to another recent one, without the menu
 * (docs/GAME_SWITCH.md). bird-fixed-controls starts `bird-scope switch` when
 * Select is tapped while Menu is held. This process reads the buttons for as
 * long as Menu stays down, names the game it would open, and ends when the
 * choice is made: nothing of it is in memory during play.
 *
 * The in-game menu's switcher (a second tap on Menu) asks here too: `switch-list`
 * says which games it may offer, `switch-warm` reads one ahead, and a choice left in
 * switch-pick is taken by the `switch` that follows at once, instead of the taps.
 *
 * Two files under /run/bird carry the choice:
 *   switch-wanted  from here: the invocation being left, then a launch request
 *   switch-next    from the owner of that game, once it ended with its progress
 *                  handed over: the request alone, for the supervisor
 * A wanted file that nobody confirms never starts anything. */
#include <linux/input.h>
#include <netinet/in.h>
#include <sched.h>

#ifndef SWITCH_PAD
#define SWITCH_PAD "/dev/input/event4" /* BIRD_DEVICE_INPUT_NODE */
#endif
#ifndef SWITCH_VIEW
#define SWITCH_VIEW "/proc/1/ns/mnt"
#endif
#define SWITCH_WANTED BIRD_RUN "/switch-wanted"
#define SWITCH_NEXT BIRD_RUN "/switch-next"
#define SWITCH_LOCK BIRD_RUN "/switch.lock"
#define SWITCH_PICK BIRD_RUN "/switch-pick"
#define SWITCH_ENABLED BIRD_RUN "/game-switch" /* bird-fixed-controls reads it too */
#define PLAYER_NOW BIRD_RUN "/player"
#define PLAYER_ROOT DATA "/Bird/"
#include "bird-player.h"
#define RECENT_SHOWN STATE_DIR "/recent-games"
#define MENU_LOCK STATE_DIR "/lock"
#define SWITCH_LOG 8192      /* as much of the log as the menu reads */
#define SWITCH_GAMES 36      /* and as many games as its list can hold */
#ifndef SWITCH_SECONDS
#define SWITCH_SECONDS 10
#endif
#define SWITCH_READ (32 << 20) /* a larger file is a disc, read as it plays */
#define SWITCH_PICK_MS 2000    /* the keys follow the choice at once */

/* RECENT LIST counts here too: 9 without a choice, 0 is hidden. Kids see no
 * Recent, so nothing leads there from a game either. Any lock but the kiosk's,
 * which keeps every game open, counts as theirs. */
static int switch_limit(void)
{
    char text[8], *end;
    if (present(MENU_LOCK) && (load(MENU_LOCK, text, sizeof(text)) < 5 || strncmp(text, "kiosk", 5)))
        return 0;
    if (load(RECENT_SHOWN, text, sizeof(text)) <= 0 || !isdigit((unsigned char)*text))
        return 9;
    long n = strtol(text, &end, 10);
    return (*end && *end != '\n') || end - text > 2 ? 9 : n > SWITCH_GAMES ? SWITCH_GAMES : n;
}

/* What was opened last, newest first and once each. The first one has to be the
 * game that is running, so anything else on top means there is no answer. Songs
 * and apps below it are left out. */
static int switch_games(char *text, char *games[], int limit)
{
    char log[128];
    int fd = open(player_file(log, sizeof(log), "recent.txt"), O_RDONLY | O_CLOEXEC), count = 0;
    struct stat st;
    if (fd < 0)
        return 0;
    ssize_t n = fstat(fd, &st) ? -1 : pread(fd, text, SWITCH_LOG, st.st_size > SWITCH_LOG ? st.st_size - SWITCH_LOG : 0);
    close(fd);
    /* What never reached the card in a power cut is zeros. Later games stand behind them.
     * With none behind, nobody can say what was played last. */
    if (n <= 0 || !text[n - 1])
        return 0;
    for (char *zero = text; (zero = memchr(zero, 0, text + n - zero));)
        *zero = '\n';
    text[n] = 0;
    /* A cut first line is no whole path. One cut at the end fails access(). */
    char *first = st.st_size > SWITCH_LOG ? strchr(text, '\n') : text;
    for (char *end = text + n; first && end > first && count < limit;) {
        *end = 0;
        char *line = memrchr(first, '\n', end - first);
        end = line ? line : first;
        line = line ? line + 1 : first;
        if (!*line)
            continue;
        bool game = !strncmp(line, ROMS, sizeof(ROMS) - 1), again = false;
        if (!count && !game)
            return 0;
        for (int i = 0; i < count; i++)
            again |= !strcmp(games[i], line);
        if (game && !again)
            alias_view(line);
        if (game && !again && !access(line, R_OK))
            games[count++] = line;
        else if (!count)
            return 0;
    }
    return count;
}

/* The request the menu would write for this path, and its table row. */
static const struct tuple *switch_request(const char *path, char *name, size_t size, char *kind)
{
    const char *title = path + sizeof(ROMS) - 1, *base = strrchr(path, '/') + 1, *dot = strrchr(base, '.');
    size_t used = 0;
    const struct tuple *t = folder_tuple(title);
    if (!t)
        return NULL;
    *kind = !strcmp(t->program, "retroarch") ? '1' : !strcmp(t->program, "ppsspp") ? '2' :
            !strcmp(t->program, "bash") ? '3' : !strcmp(t->program, "drastic") ? '4' : 0;
    /* As the menu names it: capitals without their marks (display_name in
     * generate-launcher-catalog.py), which is all that the kiosk can draw. */
    static const char plain[] = "AAAAAA?CEEEEIIII?NOOOOO??UUUUY??";
    for (const unsigned char *c = (const unsigned char *)base; *c && (const char *)c != dot && used + 1 < size; c++)
        if (*c >= 32 && *c < 127)
            name[used++] = toupper(*c);
        else if (*c == 0xc3 && c[1] >= 0x80 && plain[c[1] & 31] != '?')
            name[used++] = plain[c[1] & 31];
    name[used] = 0;
    if (!used)
        snprintf(name, size, "UNTITLED");
    return *kind ? t : NULL;
}

/* One line in whatever draws the screen, as bird-fixed-controls does for the
 * volume. "(USA)" and the like only take room. */
static void switch_say(const char *label, const char *name)
{
    char target[16] = "", text[96];
    int length = strcspn(name, "([");
    struct sockaddr_in udp = { .sin_family = AF_INET, .sin_port = htons(55355), .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    struct sockaddr_un box = { .sun_family = AF_UNIX };
    memcpy(box.sun_path + 1, "bird-kiosk-osd", 14);
    load(OSD, target, sizeof(target));
    bool kiosk = !strcmp(target, "kiosk\n");
    if (!kiosk && strcmp(target, "retroarch\n"))
        return;
    if (!length)
        length = strlen(name);
    while (length > 1 && name[length - 1] == ' ')
        length--;
    int n = snprintf(text, sizeof(text), kiosk ? "%s %.*s\n" : "SHOW_MSG %s: %.*s",
                     label, length > 40 ? 40 : length, name);
    int fd = socket(kiosk ? AF_UNIX : AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return;
    (void)!sendto(fd, text, n, MSG_DONTWAIT, kiosk ? (void *)&box : (void *)&udp,
                  kiosk ? offsetof(struct sockaddr_un, sun_path) + 15 : sizeof(udp));
    close(fd);
}

/* Its core and its file begin to arrive while the thumb is still on Menu and
 * the other game saves. Linux reads them by itself and may drop them again. */
static void switch_warm(const struct tuple *t, const char *path)
{
    char program[160];
    if (!strcmp(t->program, "retroarch"))
        snprintf(program, sizeof(program), PROVIDERS "%s_libretro.so", t->core);
    else
        snprintf(program, sizeof(program), "/usr/bin/%s", t->program);
    const char *const files[] = { program, path };
    for (int i = 0; i < 2; i++) {
        struct stat st;
        int fd = open(files[i], O_RDONLY | O_CLOEXEC | O_NONBLOCK);
        if (fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size <= SWITCH_READ)
            posix_fadvise(fd, 0, 0, POSIX_FADV_WILLNEED);
        if (fd >= 0)
            close(fd);
    }
}

/* Only the buttons this needs wake it. The sticks report 100 times a second. */
static int switch_pad(void)
{
    static const unsigned short wanted[] = { BTN_SELECT, BTN_START, BTN_MODE, BTN_SOUTH };
    unsigned char keys[KEY_CNT / 8] = {0}, types[8] = { 1 << EV_SYN | 1 << EV_KEY }; /* whole longs only */
    struct input_mask mask = { .type = EV_KEY, .codes_size = sizeof(keys), .codes_ptr = (uintptr_t)keys };
    int fd = open(SWITCH_PAD, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return -1;
    for (size_t i = 0; i < sizeof(wanted) / sizeof(*wanted); i++)
        keys[wanted[i] / 8] |= 1 << wanted[i] % 8;
    ioctl(fd, EVIOCSMASK, &mask);
    mask = (struct input_mask){ .type = EV_SYN, .codes_size = sizeof(types), .codes_ptr = (uintptr_t)types };
    ioctl(fd, EVIOCSMASK, &mask);
    return fd;
}

/* What happened to the buttons: another tap, go, or leave it. Waits up to
 * `left` microseconds. Lost events mean nobody knows, so nothing happens. */
enum { SWITCH_TAP, SWITCH_GO, SWITCH_STAY };
static int switch_wait(int pad, int64_t left)
{
    int64_t end = now_us() + left;
    struct input_event e;
    for (;;) {
        ssize_t n = read(pad, &e, sizeof(e));
        if (n == (ssize_t)sizeof(e)) {
            if (e.type == EV_SYN && e.code == SYN_DROPPED)
                return SWITCH_STAY;
            if (e.type != EV_KEY || e.value == 2)
                continue;
            if (e.code == BTN_MODE && !e.value)
                return SWITCH_GO;
            if (e.code == BTN_SELECT && e.value)
                return SWITCH_TAP;
            if ((e.code == BTN_START || e.code == BTN_SOUTH) && e.value)
                return SWITCH_STAY;
            continue;
        }
        struct pollfd p = { .fd = pad, .events = POLLIN };
        left = end - now_us();
        if (n >= 0 || (errno != EAGAIN && errno != EINTR) || left <= 0 ||
            (poll(&p, 1, left / 1000 + 1) < 0 && errno != EINTR))
            return SWITCH_STAY;
    }
}

/* bird-fixed-controls has its own view of the mounts, as old as its start
 * (bird-init.c), and this program begins with it. What was mounted later, like
 * a second card and its games or an emulator of its own (bird-part.h), is only in PID 1's. */
static bool common_view(void)
{
    int fd = open(SWITCH_VIEW, O_RDONLY | O_CLOEXEC);
    bool there = fd >= 0 && !setns(fd, CLONE_NEWNS);
    if (fd >= 0)
        close(fd);
    return there;
}

/* Whether another game may be asked for now, and the games, the running one
 * first. 0: no. Every refusal of the chord and of the switcher is here. */
static int switch_ready(struct scope *s, struct lease *l, char *text, char *games[])
{
    char path[128], state[64];
    /* That trial keeps the display open behind the next screen, and nobody has
     * tried a second game in that moment. */
    if (present(BIRD_RUN "/quick-close"))
        return 0;
    /* Not from an app, and only from a game whose owner can say how it ended:
     * run-content.sh runs a few games itself. */
    int count = native && !present(BIRD_RUN "/app-open") && foreground(s, l) ? switch_limit() : 0;
    snprintf(path, sizeof(path), BIRD_RUN "/content-runner-%s.state", l->token);
    if (!count || load(path, state, sizeof(state)) <= 0 || strncmp(state, "version=3\n", 10))
        return 0;
    if (!common_view())
        puts("Bird switch: games on a second card are not seen");
    /* The running one is the last stop of a round: letting go there stays. */
    count = switch_games(text, games, count < 2 ? 2 : count);
    return count < 2 ? 0 : count;
}

/* For the switcher: the running game's invocation, then one line for each other
 * game it may offer, newest first, the name as the chord says it and the path. */
static int switch_list(struct scope *s)
{
    static char text[SWITCH_LOG + 1];
    char *games[SWITCH_GAMES], name[512], kind;
    struct lease l = {0};
    int count = present(SWITCH_ENABLED) ? switch_ready(s, &l, text, games) : 0;
    if (count)
        printf("%s\n", l.invocation);
    for (int i = 1; i < count; i++)
        if (switch_request(games[i], name, sizeof(name), &kind))
            printf("%s\t%s\n", name, games[i]);
    return fflush(stdout) || !count;
}

/* The switcher rests on a game. */
static int switch_ahead(const char *path)
{
    char name[512], kind;
    const struct tuple *t = strncmp(path, ROMS, sizeof(ROMS) - 1) || strstr(path, "/../") ?
                            NULL : switch_request(path, name, sizeof(name), &kind);
    if (t)
        switch_warm(t, path);
    return !t;
}

/* The switcher's choice is three lines: the invocation it was made over, when
 * by the clock that can't be set, and the path. It counts only over that game
 * and for a moment: one that was left behind must never turn a later, ordinary
 * chord into a switch. NULL: not a choice for now. "": the choice made over this
 * game, come too late. Then the keys that follow it are still the menu's, not a
 * person's quick chord, so nothing at all is done. */
static const char *switch_picked(char *text, const char *invocation)
{
    struct timespec t;
    char *when = strchr(text, '\n'), *end;
    if (!when || when - text != (ptrdiff_t)strlen(invocation) || strncmp(text, invocation, when - text))
        return NULL;
    long long then = strtoll(when + 1, &end, 10);
    if (end == when + 1 || *end != '\n' || clock_gettime(CLOCK_BOOTTIME, &t))
        return NULL;
    long long age = (long long)t.tv_sec * 1000 + t.tv_nsec / 1000000 - then;
    if (age > SWITCH_PICK_MS)
        return "";
    if (age < 0)
        return NULL;
    end[1 + strcspn(end + 1, "\n")] = 0;
    return end + 1;
}

static int end_foreground(struct scope *s, struct lease *l, const struct timespec *t, bool menu);
static int switch_game(struct scope *s)
{
    static char text[SWITCH_LOG + 1];
    char *games[SWITCH_GAMES], request[8192], name[512], pick[4096], kind;
    unsigned char held[KEY_CNT / 8] = {0};
    struct lease l = {0};
    struct timespec t = {0};
    const struct tuple *to;
    clock_gettime(CLOCK_BOOTTIME, &t);
    /* Gone before anything can end this early. */
    ssize_t left = load(SWITCH_PICK, pick, sizeof(pick));
    unlink(SWITCH_PICK);
    int lock = open(SWITCH_LOCK, O_RDWR | O_CREAT | O_CLOEXEC, 0600), pad = switch_pad();
    if (lock < 0 || flock(lock, LOCK_EX | LOCK_NB) || pad < 0)
        return 1;
    int count = switch_ready(s, &l, text, games);
    if (!count)
        return 1;
    int at = 0, what = SWITCH_TAP;
    const char *picked = left > 0 ? switch_picked(pick, l.invocation) : NULL;
    if (picked && !*picked)
        return 1;
    if (picked) {
        for (at = count - 1; at && strcmp(games[at], picked); at--) {}
        if (!at || !(to = switch_request(games[at], name, sizeof(name), &kind)))
            return 1;
        goto ask;
    }
    int64_t end = now_us() + SWITCH_SECONDS * (int64_t)SECOND;
    /* Asking for the keys also empties the queue of older ones. The first tap
     * may be over by now, and so may the whole chord. */
    if (ioctl(pad, EVIOCGKEY(sizeof(held)), held) < 0)
        return 1;
#define HELD(key) (held[(key) / 8] >> (key) % 8 & 1)
    if (HELD(BTN_START))
        return 1;
    bool released = !HELD(BTN_MODE);
#undef HELD
    while (what == SWITCH_TAP) {
        /* A folder that nothing here plays is passed over. */
        do
            at = (at + 1) % count;
        while (!(to = switch_request(games[at], name, sizeof(name), &kind)) && at);
        if (at) {
            switch_say("NEXT", name);
            switch_warm(to, games[at]);
        } else
            switch_say("STAY", to ? name : "HERE");
        what = released ? SWITCH_GO : switch_wait(pad, end - now_us());
    }
    if (what != SWITCH_GO || !at) {
        if (what != SWITCH_GO)
            switch_say("STAY", switch_request(games[0], name, sizeof(name), &kind) ? name : "HERE");
        return 0;
    }
ask:
    close(pad);
    int n = snprintf(request, sizeof(request), "%s\n%c\n%s\n%s\n%s\n", l.invocation, kind, to->core, name, games[at]);
    if (n >= (int)sizeof(request) || !store(SWITCH_WANTED, request))
        return 1;
    int result = end_foreground(s, &l, &t, false);
    /* Its owner has confirmed the switch by now, or never will. */
    if (result)
        unlink(SWITCH_WANTED);
    return result;
}

/* The owner's part, before the saves are written behind the next screen. The
 * next game starts only after one that ended by itself with its progress on the
 * card or whole in its claim (docs/RETURN_PATH.md). Otherwise the menu comes.
 * Without a switch this is one name that isn't there. */
static void confirm_switch(const char *invocation, bool ended)
{
    char text[8192], claim[128], job[136];
    if (access(SWITCH_WANTED, F_OK))
        return;
    ssize_t n = load(SWITCH_WANTED, text, sizeof(text));
    unlink(SWITCH_WANTED);
    snprintf(claim, sizeof(claim), BIRD_RUN "/unsaved-%.32s", invocation);
    snprintf(job, sizeof(job), "%s/job", claim);
    if (n < 34 || strlen(invocation) != 32 || strncmp(text, invocation, 32) || text[32] != '\n')
        puts("Bird switch was not for this game");
    else if (!ended || (present(claim) && !present(job)))
        puts("Bird switch refused, the game did not end well");
    else if (store(SWITCH_NEXT, text + 33))
        puts("Bird switch confirmed");
}
