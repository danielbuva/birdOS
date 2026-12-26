/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Get an emulator ready while somebody looks at its console's games (docs/
 * APPS_READY_PATH.md, Later). Part of bird-launcher.c. The menu only names one of
 * its games to bird-ahead, a service of bird-init that may start after the last
 * game's read-ahead, runs at idle priority and gives way to every game and app.
 *
 * Resting on a console, or on one of its games, for AHEAD_REST_MS is what asks.
 * Each console is asked for once until the next menu, so looking again costs
 * nothing, and a new one takes the place of the one before. It is Manage >
 * Content > Read ahead, off unless the person turns it on. Without AHEAD_ON, in
 * memory, nothing is asked, so nothing is read or started while it is off.
 *
 * Resting on a game for AHEAD_GAME_REST_MS asks for its own file too (up to 32 MB,
 * bird-ready.c), named by the word "game" on a second line. Moving on takes the
 * request away, so the reader stops at its next block; scrolling never rests. */
#define AHEAD_REST_MS 400U
#define AHEAD_GAME_REST_MS 200U
#define AHEAD_REQUEST "/run/bird/ahead"
#define AHEAD_ON "/run/bird/ahead-on" /* bird-ready last at the start, or the setting turned on */

static u8 ahead_asked[(CATALOG_SYSTEM_CAPACITY + 7U) / 8U];
static u32 ahead_system = ITEM_NONE; /* rested on since ahead_since_ms */
static u32 ahead_refused = ITEM_NONE; /* rested on, and AHEAD_ON was not there */
static u64 ahead_since_ms;
static u8 ahead_open; /* the request lies in /run */
static u32 ahead_game = ITEM_NONE; /* the game whose file was asked for and not moved off */

/* What somebody rests on and nobody asked for yet: a game, else its console.
 * A game is its entry, a console is ITEM_SYSTEM with its number. */
static __attribute__((noinline, minsize)) u32 ahead_candidate(void) {
    u32 item = storage_ready ? item_on_row(selection) : ITEM_NONE;
    u32 system;
    if (item != ahead_game && ahead_game != ITEM_NONE) {
        fixed_unlink(AHEAD_REQUEST);
        ahead_game = ITEM_NONE;
    }
    if (item < catalog.entry_count) system = catalog_entry_system(item);
    else if (item - ITEM_SYSTEM < catalog.system_count) system = item - ITEM_SYSTEM;
    else return ITEM_NONE;
    if (system != ahead_refused) ahead_refused = ITEM_NONE;
    if (system == ahead_refused) return ITEM_NONE;
    if (item < catalog.entry_count) return item == ahead_game ? ITEM_NONE : item;
    return ahead_asked[system / 8U] & (1U << system % 8U) || !catalog_system_entry_count(system)
        ? ITEM_NONE : item;
}

static __attribute__((always_inline)) inline u32 ahead_rest_ms(u32 item) {
    return item < ITEM_SYSTEM ? AHEAD_GAME_REST_MS : AHEAD_REST_MS;
}

static __attribute__((noinline, minsize)) u64 ahead_poll_timeout(u64 timeout_ms) {
    u32 system = ahead_candidate();
    u64 waited;
    if (system != ahead_system) {
        ahead_system = system;
        ahead_since_ms = boot_ms();
    }
    if (system == ITEM_NONE) return timeout_ms;
    waited = boot_ms() - ahead_since_ms;
    waited = waited < ahead_rest_ms(system) ? ahead_rest_ms(system) - waited : 0U;
    return waited < timeout_ms ? waited : timeout_ms;
}

/* After a wait that brought no input. */
static __attribute__((noinline, minsize)) void service_ahead(long poll_result) {
    u32 item = ahead_system, system;
    const char *path;
    int fd;
    if (poll_result != 0 || item == ITEM_NONE || ahead_candidate() != item ||
        boot_ms() - ahead_since_ms < ahead_rest_ms(item))
        return;
    system = item < ITEM_SYSTEM ? catalog_entry_system(item) : item - ITEM_SYSTEM;
    fd = (int)fixed_open(AHEAD_ON, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        ahead_refused = system;
        return;
    }
    sys_close(fd);
    ahead_asked[system / 8U] |= (u8)(1U << system % 8U);
    path = catalog_entry_path(item < ITEM_SYSTEM ? item : catalog_system_first(system));
    fd = (int)fixed_create(AHEAD_REQUEST, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0) return;
    (void)sys_write(fd, path, string_length(path));
    if (item < ITEM_SYSTEM) {
        (void)sys_write(fd, "\ngame", 5U);
        ahead_game = item;
    }
    sys_close(fd);
    tell_init("restart bird-ahead", sizeof("restart bird-ahead") - 1U);
    ahead_open = 1;
}

/* The setting changed: it holds from this press on. */
static __attribute__((noinline, minsize)) void set_read_ahead(int on) {
    if (on) {
        int fd = (int)fixed_create(AHEAD_ON, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
        if (fd >= 0) sys_close(fd);
    } else {
        fixed_unlink(AHEAD_ON);
        fixed_unlink(AHEAD_REQUEST);
    }
    ahead_refused = ITEM_NONE;
    for (u32 i = 0U; i < sizeof(ahead_asked); i++) ahead_asked[i] = 0U;
}

/* The menu goes. Without the file bird-ahead stops at its next block, so what
 * was chosen has the card for itself, and a part can be deleted. */
static __attribute__((noinline, minsize)) void end_ahead(void) {
    if (ahead_open) fixed_unlink(AHEAD_REQUEST);
}
