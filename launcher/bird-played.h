/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * How long one game was played (docs/PLAYTIME.md), for its page
 * (bird-details.h): read when the page shows it, never before. The includer
 * brings fixed_open, sys_read, sys_close, person_id (bird-person.h),
 * CATALOG_PATH_MAX_BYTES, PLAYED_TOTALS and PLAYED_LOG. */

/* What is being added up: the game's time, as the Playtime app counts it
 * (docs/PLAYTIME.md). Its totals hold the starts it has seen; the journal holds
 * the ones since. */
#define PLAYED_BOOTS 128U
static struct {
    const char *path;
    u64 seconds, opened, asleep, last;
    char boot[8], folded[PLAYED_BOOTS][8];
    u32 boots;
    int open, mine, sleeping;
} played;

static int played_same(const char *a, const char *b) {
    for (u32 i = 0U; i < 8U; i++)
        if (a[i] != b[i]) return 0;
    return 1;
}

/* Whether "[@ID ]PATH" is the chosen game, of the person playing. */
static __attribute__((noinline, minsize)) int played_is_mine(const char *at) {
    u32 i = 0U;
    if (person_id[0]) {
        if (*at++ != '@') return 0;
        while (person_id[i] && *at == person_id[i]) at++, i++;
        if (person_id[i] || *at++ != ' ') return 0;
    }
    for (i = 0U; played.path[i] && at[i] == played.path[i];) i++;
    return !played.path[i] && !at[i];
}

static const char *played_number(const char *at, u64 *value) {
    *value = 0U;
    while (*at == ' ') at++;
    while (*at >= '0' && *at <= '9') *value = *value * 10U + (u64)(*at++ - '0');
    while (*at == ' ') at++;
    return at;
}

static __attribute__((noinline, minsize)) void played_total_line(const char *line) {
    u64 seconds, skip;
    const char *at;
    if (line[0] == 'b' && line[1] == ' ') {
        for (u32 i = 0U; i < 8U && line[2 + i]; i++)
            played.folded[played.boots % PLAYED_BOOTS][i] = line[2 + i];
        played.boots++;
    } else if (line[0] == 't' && line[1] == ' ') {
        at = played_number(line + 2, &seconds);
        at = played_number(at, &skip);
        at = played_number(at, &skip);
        if (played_is_mine(at)) played.seconds += seconds;
    }
}

static __attribute__((noinline, minsize)) void played_close(u64 up) {
    if (played.open && up > played.opened) {
        u64 slept = played.sleeping && up > played.asleep ? up - played.asleep : 0U;
        u64 ran = up - played.opened;
        played.seconds += ran > slept ? ran - slept : 0U;
    }
    played.open = 0;
}

/* "<type> <boot> <uptime> <clock>[ <address>]" */
static __attribute__((noinline, minsize)) void played_log_line(const char *line) {
    char type = line[0];
    const char *at;
    u64 up, clock;
    u32 i = 0U, known = played.boots < PLAYED_BOOTS ? played.boots : PLAYED_BOOTS;
    while (i < 11U && line[i]) i++;
    if (i < 11U || line[1] != ' ' || line[10] != ' ') return;
    if (!played_same(line + 2, played.boot)) {
        /* A start with no end: it ran until that boot's last line. */
        played_close(played.last);
        for (i = 0U; i < 8U; i++) played.boot[i] = line[2 + i];
        played.sleeping = 0;
        played.mine = !person_id[0];
    }
    for (i = 0U; i < known; i++)
        if (played_same(line + 2, played.folded[i])) return;
    at = played_number(line + 11, &up);
    at = played_number(at, &clock);
    played.last = up;
    if (type == 'u') {
        for (i = 0U; person_id[i] && at[i] == person_id[i];) i++;
        played.mine = person_id[0] && !person_id[i] && !at[i];
    } else if (type == 's') {
        played.asleep = up, played.sleeping = 1;
    } else if (type == 'w') {
        if (played.sleeping && played.open && up > played.asleep && played.asleep >= played.opened)
            played.opened += up - played.asleep;
        played.sleeping = 0;
    } else if (type == 'e') {
        played_close(up);
    } else if (type == 'g') {
        u32 n = 0U;
        played_close(up);
        while (played.path[n] && at[n] == played.path[n]) n++;
        if (played.mine && !played.path[n] && !at[n]) played.open = 1, played.opened = up;
        played.mine = !person_id[0];
    }
}

/* Years of play are under 1 MB. A press waits for this, so a damaged length ends here. */
#define PLAYED_MOST (4U << 20)

static __attribute__((noinline, minsize)) void played_lines(const char *path,
                                                             void (*each)(const char *)) {
    static char block[4096];
    char line[CATALOG_PATH_MAX_BYTES + 64U];
    u32 used = 0U, all = 0U;
    long got, fd = fixed_open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return;
    while (all < PLAYED_MOST && (got = sys_read((int)fd, block, sizeof(block))) > 0) {
        all += (u32)got;
        for (long i = 0; i < got; i++) {
            if (block[i] != '\n') {
                if (used < sizeof(line) - 1U) line[used++] = block[i];
                continue;
            }
            line[used] = 0;
            if (used) each(line);
            used = 0U;
        }
    }
    sys_close((int)fd);
}

/* Seconds played. 0: never, or no Playtime. */
static __attribute__((noinline, minsize)) u64 played_seconds(const char *path) {
    played.path = path;
    played.seconds = played.last = 0U;
    played.boots = 0U;
    played.open = 0;
    played.boot[0] = 0;
    played_lines(PLAYED_TOTALS, played_total_line);
    played_lines(PLAYED_LOG, played_log_line);
    played_close(played.last);
    return played.seconds;
}
