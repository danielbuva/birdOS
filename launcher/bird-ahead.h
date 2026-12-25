/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Get an emulator ready while somebody looks at its console's games (docs/
 * APPS_READY_PATH.md, Later). Part of bird-launcher.c. The menu only names one of
 * its games to bird-ahead, a service of bird-init that may start after the last
 * game's read-ahead, runs at idle priority and gives way to every game and app.
 *
 * Resting on a console, or on one of its games, for AHEAD_REST_MS is what asks.
 * Each console is asked for once until the next menu, so looking again costs
 * nothing, and a new one takes the place of the one before. Without AHEAD_ON, in
 * memory, nothing is asked, so a card without the switch is never touched for it. */
#define AHEAD_REST_MS 400U
#define AHEAD_REQUEST "/run/bird/ahead"
#define AHEAD_ON "/run/bird/ahead-on" /* bird-ready last, once at the start: this card wants it */

static u8 ahead_asked[(CATALOG_SYSTEM_CAPACITY + 7U) / 8U];
static u32 ahead_system = ITEM_NONE; /* rested on since ahead_since_ms */
static u32 ahead_refused = ITEM_NONE; /* rested on, and AHEAD_ON was not there */
static u64 ahead_since_ms;
static u8 ahead_open; /* the request lies in /run */

/* The console somebody rests on and that nobody asked for yet. */
static __attribute__((noinline, minsize)) u32 ahead_candidate(void) {
    u32 item = storage_ready ? item_on_row(selection) : ITEM_NONE;
    if (item < catalog.entry_count) item = catalog_entry_system(item);
    else if (item - ITEM_SYSTEM < catalog.system_count) item -= ITEM_SYSTEM;
    else return ITEM_NONE;
    if (item != ahead_refused) ahead_refused = ITEM_NONE;
    return item == ahead_refused || ahead_asked[item / 8U] & (1U << item % 8U) || !catalog_system_entry_count(item)
        ? ITEM_NONE : item;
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
    waited = waited < AHEAD_REST_MS ? AHEAD_REST_MS - waited : 0U;
    return waited < timeout_ms ? waited : timeout_ms;
}

/* After a wait that brought no input. */
static __attribute__((noinline, minsize)) void service_ahead(long poll_result) {
    u32 item = item_on_row(selection);
    const char *path;
    int fd;
    if (poll_result != 0 || ahead_system == ITEM_NONE || ahead_candidate() != ahead_system ||
        boot_ms() - ahead_since_ms < AHEAD_REST_MS)
        return;
    fd = (int)fixed_open(AHEAD_ON, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        ahead_refused = ahead_system;
        return;
    }
    sys_close(fd);
    ahead_asked[ahead_system / 8U] |= (u8)(1U << ahead_system % 8U);
    path = catalog_entry_path(item < catalog.entry_count ? item : catalog_system_first(ahead_system));
    fd = (int)fixed_create(AHEAD_REQUEST, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0) return;
    (void)sys_write(fd, path, string_length(path));
    sys_close(fd);
    tell_init("restart bird-ahead", sizeof("restart bird-ahead") - 1U);
    ahead_open = 1;
}

/* The menu goes. Without the file bird-ahead stops at its next block, so what
 * was chosen has the card for itself, and a part can be deleted. */
static __attribute__((noinline, minsize)) void end_ahead(void) {
    if (ahead_open) fixed_unlink(AHEAD_REQUEST);
}
