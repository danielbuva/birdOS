// SPDX-License-Identifier: GPL-2.0-or-later
/* Lab only. Tries the rules of ahead-screen.h on made-up frames in made-up
 * time: a core that hands rows over when it likes, stalls of every length,
 * rows taken back, runs without a picture, and a light that reads the screen
 * row by row as the RG34XX-SP's panel does. Nothing here waits or reads a
 * clock, so a seed always gives the same run. docs/AHEAD_OF_LIGHT.md.
 *
 *   ahead-check [WORLDS]        (400: calm, one stall, pushed and wild ones in turn)
 *   ahead-check --stalls [N]    what one stall costs: the table of the document
 *
 * Every refresh is held against what the rules said of it:
 *   one that showed rows of two pictures had been counted (late rows, spoiled);
 *   one that nothing was counted for showed its own frame's picture if that
 *   frame went on screen, and else the last picture that did, whole;
 *   a frame that did not go on screen wrote nothing where the panel reads;
 *   nothing was written while the refresh before could still read it.
 * Calm worlds, where the head start is the slowest frame's need: every frame
 * goes on screen and nothing is counted. (With a copy a frame can only go on
 * screen in a call of its core between two refreshes. A core that leaves more
 * than the blank between two calls may have none there: such worlds are run,
 * but not held to this.)
 * One stall shorter than `reach`: the frame goes on screen whole or not at
 * all, and nothing is counted. The stall begins before a call of the core, or
 * at a moment by the clock: anywhere in the frame, or aimed at the moment it
 * goes on screen. With a flip that holds without exception. With a copy it
 * holds unless the stall begins inside the copy: then rows are late, they are
 * counted, and the count of such frames is reported (`copy_torn`).
 * Pushed worlds, where a frame also starts late by anything up to 6 ms, so the
 * head start no longer protects it: still whole or not at all and nothing
 * counted, as long as the stall is shorter than `reach` less one call's work
 * and the core draws each call's rows faster than the light reads them. This
 * is the promise of the rule itself: mutations of it fail here.
 * Worlds take turns in how a frame goes on screen (a copy, a flip) and when
 * (at the last moment only, or as soon as it has its rows). All of the above
 * must hold in each.
 *
 * A flip is taken by the panel at the first blank that begins after it was
 * asked for. The player here keeps to what a real one must: it draws only into
 * the picture the panel does not read, and after a flip that came too late for
 * its refresh it leaves both pictures alone until that flip is taken.
 * Prints one JSON line. Exit 1 and the first failure on stderr. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ahead-screen.h"

enum { LINE = 31269, PERIOD = LINE * 533, ACTIVE = LINE * 480, BLANK = PERIOD - ACTIVE };
enum { ROWS_MAX = 240, FRAMES = 400, STALLS = 3, EVERY = 8 };
enum mode { CALM, ONE_STALL, PUSHED, WILD, MODES, TABLE = MODES };
#define ASK 300000                  /* a flip is asked for this long before the blank at the latest */
#define NEVER INT64_MAX

struct script {
    int32_t ready[ROWS_MAX];    /* when a row is drawn, from the frame's start */
    int32_t picture;            /* when the picture is finished */
    int32_t stall[STALLS];      /* a stall of this length ... */
    int16_t stall_at[STALLS];   /* ... before this call (the picture is call `calls`) */
    int32_t timed;              /* a stall of this length that begins ... */
    int32_t timed_from;         /* ... this long after the panel reads the frame's first row */
    int16_t take_back;          /* the core takes its rows back before this call, or -1 */
    int16_t handed;             /* rows it hands over: the rest comes with the picture */
    int16_t wrong;              /* this call names a wrong first row, or -1 */
    int32_t wake_late, sleeps_over;
    bool no_picture;
};

static struct world {
    enum mode mode;
    unsigned rows, strip;
    int64_t reach, allow, edge, guard, near, write, ask, early, head;
    int64_t far;                /* before the last moment: only with this lead on the light. 0: never */
    bool sparse;                /* its calls are further apart than the blank is long */
    bool soon;                  /* on screen as soon as the rows are there */
    bool flip;                  /* on screen with a flip */
} w;

static struct script scripts[FRAMES];
static int32_t pictures[2][ROWS_MAX], lit[FRAMES + 8][ROWS_MAX], final[FRAMES + 8], late_shows[FRAMES + 8];
static bool counted[FRAMES + 8], went_on[FRAMES + 8];
static int64_t table_from[FRAMES + 8], table_stall;
static uint64_t light_n, random_state, seed;
static unsigned light_row, frame_n, wrote, in_mine;
static int front, flip_to;              /* the panel: the picture it reads, and one it was told to read next */
static int reads, coming, mine;         /* the player: what it knows of that, and the picture this frame draws into */
static int64_t flip_asked, coming_at;
static int64_t now, behind;
static int64_t stall_from, stall_for, stalled_at;   /* a stall by the clock, and when it held the player up */
static int64_t copy_from, copy_to;
static bool late_flip, late_mix;
static struct ahead_plan plan;
static struct ahead_frame frame;
enum { T_FRAMES, T_ON, T_OFF, T_LOST, T_COUNTED, T_MIXED, T_NEW, T_OLD, T_SPARSE, T_SOON, T_SOON_ON, T_FLIP,
       T_FLIP_ON, T_FLIP_COUNTED, T_COPY_TORN, T_LATE_FLIP, T_TIMED, TOTALS };
static uint64_t total[MODES + 1][TOTALS];

static uint64_t rnd(void)
{
    random_state ^= random_state >> 12;
    random_state ^= random_state << 25;
    random_state ^= random_state >> 27;
    return random_state * 2685821657736338717ull;
}

static int64_t pick(int64_t low, int64_t high)
{
    return high <= low ? low : low + (int64_t)(rnd() % (uint64_t)(high - low + 1));
}

static int fail(const char *what)
{
    static const char *const names[] = { "calm", "one stall", "pushed", "wild", "table" };
    fprintf(stderr, "ahead-check: world %llu (%s, %s, %s, %u rows, strip %u, reach %lld us, far %lld us), frame %u: %s\n",
            (unsigned long long)seed, names[w.mode], w.flip ? "a flip" : "a copy",
            w.soon ? "on screen as soon as it can" : w.far ? "on screen with a lead" : "on screen at the last moment",
            w.rows, w.strip, (long long)(w.reach / 1000), (long long)(w.far / 1000), frame_n, what);
    exit(1);
}

static int64_t blank_of(uint64_t n)
{
    return (int64_t)n * PERIOD;
}

static int64_t top_of(uint64_t n)
{
    return blank_of(n) + BLANK;
}

/* The panel takes a flip at the first blank that begins at or after `asked`. */
static int64_t taken_at(int64_t asked)
{
    return (asked + PERIOD - 1) / PERIOD * PERIOD;
}

static int panel_reads(int64_t at)
{
    return flip_to >= 0 && taken_at(flip_asked) <= at ? flip_to : front;
}

/* The light reads every row whose time has come. A row read at the very
 * moment it is written is read as it was. */
static void light_to(int64_t t)
{
    while (light_n < FRAMES + 8 && top_of(light_n) + (int64_t)ACTIVE * light_row / w.rows <= t) {
        if (!light_row && flip_to >= 0 && flip_asked <= blank_of(light_n)) {
            front = flip_to;
            flip_to = -1;
        }
        lit[light_n][light_row] = pictures[front][light_row];
        if (++light_row == w.rows) {
            light_row = 0;
            light_n++;
        }
    }
}

/* A stall by the clock: nothing of the player runs from stall_from for stall_for. */
static void wait_until(int64_t t)
{
    if (t > now)
        now = t;
    if (now >= stall_from && now < stall_from + stall_for) {
        stalled_at = now;
        now = stall_from + stall_for;
    }
}

/* Work or a write of this length. A stall that begins before it is done holds
 * up all that comes after it. */
static void spend(int64_t length)
{
    wait_until(now);
    if (stall_from >= now && stall_from < now + length) {
        stalled_at = stall_from;
        now += stall_for;
        behind += stall_for;
    }
    now += length;
}

/* Rows go where the panel reads, or will from the blank on. */
static void put(unsigned from, unsigned end, int32_t picture)
{
    for (unsigned row = from; row < end; row++) {
        light_to(now);
        if (now < ahead_free(&plan))
            fail("a row was written while the refresh before could still read it");
        pictures[w.flip ? mine : 0][row] = picture;
        wrote++;
        spend(w.write);
        ahead_wrote(&frame, &plan, row, row + 1, now);
    }
    if (w.flip && end > in_mine)
        in_mine = end;
}

/* With a flip: rows of this frame go into its own picture, which the panel does
 * not read. Only a frame whose flip came too late writes into one that the
 * panel may have taken meanwhile, and that is told. */
static void stash(unsigned end, int32_t picture)
{
    for (; in_mine < end; in_mine++) {
        light_to(now);
        if (panel_reads(now) == mine) {
            if (!late_flip)
                fail("rows that are kept back were written into the picture the panel reads");
            late_mix = true;
        }
        pictures[mine][in_mine] = picture;
        spend(w.write);
    }
}

/* With a flip: the frame goes on screen by saying so. */
static void ask_flip(void)
{
    if (flip_to >= 0 || coming >= 0)
        fail("a flip was asked for while another was on its way");
    spend(w.ask);
    light_to(now);
    flip_asked = now;
    flip_to = coming = mine;
    coming_at = taken_at(now);
    if (coming_at > blank_of(frame_n)) {        /* too late for this refresh: the panel takes it at the next */
        if (stalled_at == NEVER || stalled_at < copy_from)     /* only a stall since the rules said yes excuses it */
            fail("the rules let a frame go on screen when its flip could no longer be taken");
        ahead_skip(&frame);
        late_flip = true;
    } else
        ahead_wrote(&frame, &plan, 0, frame.shown, now);
}

static unsigned calls_of(const struct script *s)
{
    return ((unsigned)s->handed + w.strip - 1) / w.strip;
}

/* What the frame asks of the head start, worked out from the script alone. */
static int64_t need_of(const struct script *s)
{
    int64_t most = 0;
    for (unsigned call = 0; call < calls_of(s); call++) {
        unsigned first = call * w.strip, end = first + w.strip > (unsigned)s->handed ? (unsigned)s->handed
                                                                                      : first + w.strip;
        int64_t after = w.reach + w.guard - (int64_t)ACTIVE * first / w.rows;
        int64_t need = s->ready[end - 1] + (after < w.edge ? after : w.edge);
        most = need > most ? need : most;
    }
    return most;
}

/* What a player would have learned by watching the scripts: the longest time
 * between two calls, and the slowest frame's need. Writing rows takes time too. */
static void learn_world(void)
{
    int64_t gap = 0, need = 0, writes = (int64_t)w.rows * w.write;
    for (unsigned n = 0; n < FRAMES; n++) {
        const struct script *s = &scripts[n];
        for (unsigned call = 1; call < calls_of(s); call++) {
            unsigned end = (call + 1) * w.strip > (unsigned)s->handed ? (unsigned)s->handed : (call + 1) * w.strip;
            int64_t between = s->ready[end - 1] - s->ready[call * w.strip - 1];
            gap = between > gap ? between : gap;
        }
        need = need_of(s) > need ? need_of(s) : need;
    }
    /* A copy can be decided on until `guard` before the light, a flip only until `edge`. */
    w.early = gap + writes + 1000 - (w.flip ? 0 : w.edge - w.guard);
    w.early = w.soon ? (w.flip ? PERIOD : BLANK) : w.early < 100000 ? 100000 : w.early;
    w.head = need + writes + (w.flip ? w.ask : 0) + (w.mode == TABLE ? w.allow : 0);
    w.sparse = !w.flip && gap + writes + 1000 > BLANK - 2 * w.guard;
    /* Pushed worlds: the stall is shorter than `reach` less one call's work. */
    for (unsigned n = 0; n < FRAMES && w.mode == PUSHED; n++) {
        struct script *s = &scripts[n];
        int64_t most = w.reach - gap - writes - (w.flip ? w.ask : 0) - 1000;
        s->stall[0] = most > 0 ? (int32_t)pick(0, most) : 0;
        s->stall_at[0] = (int16_t)pick(0, calls_of(s));
        s->wake_late = rnd() % 2 ? (int32_t)pick(0, 6000000) : 0;
    }
    /* One stall: for every second frame it begins at a moment by the clock, anywhere
     * in the frame or around the moment the frame goes on screen. */
    for (unsigned n = 0; n < FRAMES && w.mode == ONE_STALL; n++) {
        struct script *s = &scripts[n];
        int64_t most = w.reach - writes - (w.flip ? w.ask : 0) - 1000;
        if (most <= 0)
            continue;
        s->stall[0] = (int32_t)pick(0, most);
        s->stall_at[0] = (int16_t)pick(0, calls_of(s));
        if (rnd() % 2)
            continue;
        s->timed = s->stall[0];
        s->stall[0] = 0;
        if (rnd() % 2)
            s->timed_from = (int32_t)pick(-w.head, -w.head + s->picture + 200000);
        else
            s->timed_from = (int32_t)pick(-w.edge - (w.soon ? BLANK : w.early) - 30000,
                                          w.flip ? -w.edge + w.ask + 30000 : -w.guard + writes + 30000);
    }
}

static void make_world(void)
{
    static const unsigned heights[] = { 144, 160, 224, 239, 240 };
    static const unsigned strips[] = { 1, 1, 1, 2, 8, 16, 240 };
    static const int64_t reaches[] = { 2000000, 4000000, 8000000, 0 };
    random_state = seed * 0x9e3779b97f4a7c15ull + 1;
    for (int i = 0; i < 8; i++)
        rnd();
    w = (struct world){ .mode = (enum mode)(seed % MODES), .rows = heights[rnd() % 5], .strip = strips[rnd() % 7],
                        .edge = 400000, .guard = 200000, .near = 100000, .write = pick(0, 400),
                        .soon = seed / MODES % 2, .flip = seed / MODES / 2 % 2 };
    w.reach = reaches[rnd() % (w.mode == WILD ? 4 : 3)];
    w.allow = w.mode == WILD ? pick(0, 1500000) : 0;
    if (!w.soon && rnd() % 2)                   /* half of the others: with a lead on the light before the last moment */
        w.far = w.reach + pick(0, 8000000);
    if (w.flip) {
        w.edge = BLANK + ASK;
        w.ask = pick(20000, 100000);
    }
    if (w.strip > w.rows)
        w.strip = w.rows;
    /* A frame's work: before the first row, the rows, a short end. In wild worlds
     * some cores are too slow for the panel. */
    int64_t work = pick(1000000, w.mode == WILD ? 19000000 : w.flip ? 11400000 : 13000000);  /* a flip is asked for sooner */
    int64_t before = work * pick(5, 35) / 100, tail = pick(0, 100000);
    if (w.mode == PUSHED && work - before > (int64_t)ACTIVE / 2)
        work = before + ACTIVE / 2;             /* no row slower than three quarters of the light's pace */
    for (unsigned n = 0; n < FRAMES; n++) {
        struct script *s = &scripts[n];
        int64_t scale = pick(70, 100), at = before * scale / 100, each = (work - before) * scale / 100 / w.rows;
        *s = (struct script){ .take_back = -1, .wrong = -1, .handed = (int16_t)w.rows };
        for (unsigned row = 0; row < w.rows; row++) {
            at += each * pick(50, 150) / 100 * (rnd() % 64 || w.mode == PUSHED ? 1 : pick(2, 6));
            s->ready[row] = (int32_t)at;
        }
        s->picture = (int32_t)(at + tail);
        if (w.mode != WILD)
            continue;
        for (int i = 0; i < STALLS && !(rnd() % 4); i++) {
            unsigned kind = rnd() % 20;
            s->stall[i] = (int32_t)pick(1, kind < 10 ? 1000000 : kind < 16 ? 6000000 : kind < 19 ? 20000000 : 60000000);
            s->stall_at[i] = (int16_t)pick(0, calls_of(s));
        }
        if (!(rnd() % 6)) {
            s->timed = (int32_t)pick(1, rnd() % 4 ? 3000000 : 30000000);
            s->timed_from = (int32_t)pick(-PERIOD, PERIOD);
        }
        if (!(rnd() % 30))
            s->handed = (int16_t)pick(0, w.rows);
        if (!(rnd() % 50))
            s->take_back = (int16_t)pick(0, calls_of(s));
        if (!(rnd() % 80) && calls_of(s))
            s->wrong = (int16_t)pick(0, calls_of(s) - 1);
        s->no_picture = !(rnd() % 60);
        s->wake_late = rnd() % 10 ? (int32_t)pick(0, 100000) : (int32_t)pick(0, 3000000);
        s->sleeps_over = rnd() % 10 ? (int32_t)pick(0, 100000) : (int32_t)pick(0, 2500000);
    }
    learn_world();
}

/* Does what the rules said. `whole`: the rows are the finished picture's. */
static void act(enum ahead_do what, int32_t picture, unsigned end, bool whole)
{
    if (!w.flip) {
        if (what == AHEAD_SHOW) {
            copy_from = now;
            put(0, end, picture);
            copy_to = now;
        } else if (what == AHEAD_WRITE)
            put(frame.from, end, picture);
        return;
    }
    switch (what) {
    case AHEAD_SHOW:
        copy_from = now;
        if (whole && frame.broken)
            in_mine = 0;                        /* rows the core took back are not the picture */
        stash(end, picture);
        ask_flip();
        break;
    case AHEAD_WRITE:
        put(frame.from, end, picture);
        break;
    case AHEAD_KEEP:
        if (frame.state == AHEAD_OPEN && !frame.broken)
            stash(end, picture);
        else if (late_flip && whole) {          /* it will be shown a refresh late: all of it */
            in_mine = 0;
            stash(end, picture);
        }
        break;
    default:
        break;
    }
}

static void run_world(void)
{
    struct ahead_memory needs = {0}, gaps = {0};
    bool mixed = false;
    uint64_t *t = total[w.mode];
    memset(pictures, 0, sizeof(pictures));
    memset(counted, 0, sizeof(counted));
    memset(went_on, 0, sizeof(went_on));
    memset(final, 0, sizeof(final));
    memset(late_shows, 0, sizeof(late_shows));
    light_n = 1;                                /* refresh 0 is not looked at */
    light_row = 0;
    now = 0;
    front = reads = 0;
    flip_to = coming = -1;
    stall_from = NEVER;
    for (frame_n = 1; frame_n < FRAMES; frame_n++) {
        const struct script *s = &scripts[frame_n];
        int64_t head = w.head, early = w.early;
        if (w.mode == WILD) {                   /* as core-race learns them */
            head = frame_n < 8 ? PERIOD / 2 : ahead_slowest(&needs) + w.allow;
            early = ahead_slowest(&gaps) + 50000 - (w.flip ? 0 : w.edge - w.guard);
            early = w.soon ? (w.flip ? PERIOD : BLANK) : early < 100000 ? 100000 : early;
        }
        if (head > PERIOD - 1000000)
            head = PERIOD - 1000000;
        int64_t begin = top_of(frame_n) - head;
        t[T_FRAMES]++;
        if (w.mode == TABLE) {
            stall_from = table_stall ? table_from[frame_n / EVERY * EVERY + EVERY / 2] : NEVER;
            stall_for = table_stall;
        }
        if (now > begin + PERIOD) {             /* a whole picture behind: this one is not played */
            counted[frame_n] |= mixed;
            t[T_LOST]++;
            continue;
        }
        bool on_time = now <= begin;
        if (w.mode != TABLE) {
            bool timed = s->timed && (w.mode != ONE_STALL || on_time);
            stall_from = timed ? top_of(frame_n) + s->timed_from : NEVER;
            stall_for = s->timed;
            t[T_TIMED] += timed;
        }
        stalled_at = copy_from = copy_to = NEVER;
        wait_until(begin);
        now += s->wake_late;
        light_to(now);
        bool skip = false;
        if (w.flip) {
            if (coming >= 0 && now >= coming_at) {
                reads = coming;
                coming = -1;
            }
            skip = coming >= 0;                 /* the picture that is not read is on its way to the panel */
            mine = !reads;
        }
        in_mine = 0;
        late_flip = late_mix = false;
        plan = (struct ahead_plan){ .began = now, .top = top_of(frame_n), .active = ACTIVE, .blank = BLANK,
                                    .edge = w.edge, .early = early, .far = w.far, .reach = w.reach,
                                    .guard = w.guard, .near = w.near, .rows = w.rows, .flip = w.flip };
        ahead_begin(&frame, mixed);
        if (skip)
            ahead_skip(&frame);
        wrote = 0;
        behind = 0;
        int32_t picture = (int32_t)frame_n * 2;
        for (unsigned call = 0; call <= calls_of(s); call++) {
            for (int i = 0; i < STALLS; i++)
                if (s->stall[i] && s->stall_at[i] == (int)call && (w.mode != ONE_STALL || on_time))
                    behind += s->stall[i];
            if (s->take_back == (int)call) {
                ahead_void(&frame);
                picture = (int32_t)frame_n * 2 + 1;
            }
            if (call == calls_of(s))
                break;
            unsigned first = call * w.strip, end = first + w.strip > (unsigned)s->handed ? (unsigned)s->handed
                                                                                          : first + w.strip;
            int64_t at = plan.began + s->ready[end - 1] + behind;
            if (at > now)
                spend(at - now);
            if (s->wrong == (int)call)
                first += 1 + (unsigned)(rnd() % 3);
            enum ahead_do what = ahead_rows(&frame, &plan, first, end - first, now);
            act(what, (int32_t)frame_n * 2, frame.drawn, false);
        }
        if (!s->no_picture) {
            int64_t at = plan.began + s->picture + behind;
            if (at > now)
                spend(at - now);
            final[frame_n] = picture;
            enum ahead_do what = ahead_picture(&frame, &plan, now);
            while (what == AHEAD_WAIT) {
                wait_until(ahead_free(&plan));
                now += s->sleeps_over;
                what = ahead_whole(&frame, &plan, now);
            }
            act(what, picture, w.rows, true);
        }
        mixed = ahead_end(&frame, !s->no_picture);
        if (late_flip) {                        /* the panel shows this frame's picture a refresh late */
            t[T_LATE_FLIP]++;
            uint64_t taken = (uint64_t)(coming_at / PERIOD);
            if (late_mix || s->no_picture)
                mixed = true;                   /* and it is not one picture */
            else if (taken < FRAMES + 8)
                late_shows[taken] = picture;
        }

        for (unsigned i = 0; i < frame.hit && frame_n + i < FRAMES + 8; i++)
            counted[frame_n + i] = true;
        counted[frame_n] |= frame.spoiled;
        went_on[frame_n] = frame.state == AHEAD_ON && !s->no_picture;
        t[T_ON] += frame.state == AHEAD_ON;
        t[T_OFF] += frame.state != AHEAD_ON;
        t[T_SOON] += w.soon;
        t[T_SOON_ON] += w.soon && frame.state == AHEAD_ON;
        t[T_FLIP] += w.flip;
        t[T_FLIP_ON] += w.flip && frame.state == AHEAD_ON;
        if (frame.state != AHEAD_ON && wrote)
            fail("a frame that did not go on screen wrote rows");
        if (frame.state != AHEAD_ON && frame.could && w.soon)
            fail("a frame is said to have waited for the last moment where nothing waits for it");
        if (w.mode == WILD) {
            ahead_learn(&needs, frame.need);
            ahead_learn(&gaps, frame.gap);
            continue;
        }
        if (w.mode == TABLE)
            continue;
        /* A stall that began inside a copy: the one thing a copy cannot promise. */
        bool in_copy = !w.flip && stalled_at != NEVER && stalled_at >= copy_from && stalled_at <= copy_to;
        if ((frame.caught || frame.spoiled) && in_copy && w.mode == ONE_STALL)
            t[T_COPY_TORN]++;
        else if (frame.caught || frame.spoiled)
            fail(w.mode == CALM ? "a calm frame was counted late or spoiled"
                 : w.mode == ONE_STALL ? "one stall shorter than the reach let the light catch a row"
                                       : "a frame that went on screen late let the light catch a row");
        t[T_SPARSE] += w.sparse;
        if (w.mode == PUSHED)
            continue;
        bool free_run = on_time && !skip && !s->stall[0] && stalled_at == NEVER;
        if (frame.state != AHEAD_ON && on_time && !skip && !w.sparse && (w.mode == CALM || free_run))
            fail("a frame with nothing in its way did not go on screen");
        if (free_run && (frame.need < need_of(s) || frame.need > need_of(s) + (int64_t)w.rows * w.write + w.ask))
            fail("the need the rules worked out is not the script's");
    }
    light_to(top_of(FRAMES) - 1);

    int32_t held = final[1] * went_on[1];       /* the last picture that went on screen */
    for (frame_n = 2; frame_n < FRAMES; frame_n++) {
        bool one = true, is_new = true, is_old = true;
        if (late_shows[frame_n])                /* a flip that came a refresh late is taken now */
            held = late_shows[frame_n];
        for (unsigned row = 0; row < w.rows; row++) {
            one &= lit[frame_n][row] == lit[frame_n][0];
            is_new &= lit[frame_n][row] == final[frame_n];
            is_old &= lit[frame_n][row] == held;
        }
        if (went_on[frame_n])
            held = final[frame_n];
        t[T_MIXED] += !one;
        t[T_NEW] += one && is_new && went_on[frame_n];
        t[T_OLD] += one && !(is_new && went_on[frame_n]);
        t[T_COUNTED] += counted[frame_n];
        t[T_FLIP_COUNTED] += counted[frame_n] && w.flip;
        if (counted[frame_n])
            continue;
        if (!one)
            fail("a refresh showed rows of two pictures and nothing had counted it");
        if (went_on[frame_n] ? !is_new : !is_old)
            fail(went_on[frame_n] ? "a frame went on screen and its refresh showed another picture"
                                  : "a frame stayed off screen and its refresh did not show the last picture that went on");
    }
}

/* ---- What one stall costs ---- */

/* A console as the counts of profile.py --table have it at 1.0 ns an instruction,
 * middle game: rows, rows a call, a picture's usual and slowest time, and the
 * share of a frame before its first row. */
static const struct console {
    const char *name;
    unsigned rows, strip;
    int32_t usual, slowest;
    unsigned before;
} consoles[] = {
    { "Game Boy and Color", 144, 9, 1300000, 1700000, 9 },
    { "Mega Drive", 224, 1, 3400000, 3800000, 9 },
    { "NES", 240, 8, 4700000, 4800000, 2 },
    { "SNES", 224, 8, 4700000, 5500000, 16 },
    { "GBA", 160, 1, 3800000, 6300000, 29 },
};
enum { CONSOLES = sizeof(consoles) / sizeof(*consoles), LEAD = 1500000 };

static void make_table_world(const struct console *c, bool flip, bool soon, int64_t far)
{
    random_state = seed * 0x9e3779b97f4a7c15ull + 1;
    for (int i = 0; i < 8; i++)
        rnd();
    w = (struct world){ .mode = TABLE, .rows = c->rows, .strip = c->strip, .reach = 4000000, .allow = 1500000,
                        .edge = flip ? BLANK + ASK : 400000, .guard = 200000, .near = 100000, .write = 400,
                        .ask = flip ? 50000 : 0, .far = far, .soon = soon, .flip = flip };
    for (unsigned n = 0; n < FRAMES; n++) {
        struct script *s = &scripts[n];
        int64_t work = n == 1 ? c->slowest : rnd() % 64 ? pick(c->usual * 9 / 10, c->usual) : pick(c->usual, c->slowest);
        int64_t before = work * c->before / 100;
        *s = (struct script){ .take_back = -1, .wrong = -1, .handed = (int16_t)w.rows, .picture = (int32_t)work };
        for (unsigned row = 0; row < w.rows; row++)
            s->ready[row] = (int32_t)(before + (work - before) * (row + 1) / w.rows);
        table_from[n] = top_of(n) - pick(0, PERIOD - 1);
    }
    learn_world();
}

/* Late reading in the same world: whole pictures and a flip, read LEAD and the
 * slowest picture before the blank. A late picture waits for the next blank,
 * and the frames after it start later, as RetroArch's do. Returns the
 * refreshes that showed no new picture. */
static uint64_t late_reading(const struct console *c)
{
    int64_t head = c->slowest + LEAD, t = 0;
    uint64_t shown = 1, repeats = 0;
    for (unsigned n = 2; shown + 1 < FRAMES; n++) {
        uint64_t aim = shown + 1;
        int64_t from = table_stall ? table_from[aim / EVERY * EVERY + EVERY / 2] : NEVER;
        int64_t begin = blank_of(aim) - head;
        t = t > begin ? t : begin;
        if (t >= from && t < from + table_stall)
            t = from + table_stall;
        t += scripts[n % FRAMES].picture + (from >= t && from < t + scripts[n % FRAMES].picture ? table_stall : 0);
        uint64_t at = aim;
        while (blank_of(at) < t)
            at++;
        repeats += at - aim;
        shown = at;
        t = t > blank_of(at) ? t : blank_of(at);
    }
    return repeats;
}

static int stall_table(uint64_t stalls)
{
    static const int64_t lengths[] = { 0, 300000, 500000, 1000000, 1500000, 2000000, 3000000, 3500000, 5000000,
                                       8000000 };
    static const char *const ways[] = { "copy_last", "copy_soon", "flip_last", "flip_soon", "flip_far" };
    enum { WAYS = sizeof(ways) / sizeof(*ways), FAR = 8000000 };
    enum { LENGTHS = sizeof(lengths) / sizeof(*lengths), A_WORLD = FRAMES / EVERY };
    uint64_t worlds = (stalls + A_WORLD - 1) / A_WORLD;
    printf("{\"stalls\":%llu,\"reach_ms\":4,\"allow_ms\":1.5,\"far_ms\":%g,\"consoles\":[",
           (unsigned long long)(worlds * A_WORLD), FAR / 1e6);
    for (unsigned c = 0; c < CONSOLES; c++) {
        printf("%s{\"name\":\"%s\"", c ? "," : "", consoles[c].name);
        for (unsigned l = 0; l < LENGTHS; l++) {
            uint64_t late = 0, old[WAYS] = {0}, torn[WAYS] = {0};
            int64_t head[WAYS] = {0};
            table_stall = lengths[l];
            for (seed = 0; seed < worlds; seed++) {
                for (unsigned way = 0; way < WAYS; way++) {
                    make_table_world(&consoles[c], way >= 2, way == 1 || way == 3, way == 4 ? FAR : 0);
                    memset(total[TABLE], 0, sizeof(total[TABLE]));
                    run_world();
                    old[way] += total[TABLE][T_OLD] + total[TABLE][T_MIXED];
                    torn[way] += total[TABLE][T_MIXED];
                    head[way] = w.head;
                }
                late += late_reading(&consoles[c]);
            }
            if (!l) {
                printf(",\"buttons_to_top_ms\":{\"late_reading\":%.2f,\"copy\":%.2f,\"flip\":%.2f},\"per_100_stalls\":{",
                       (consoles[c].slowest + LEAD + BLANK) / 1e6, head[0] / 1e6, head[2] / 1e6);
                if (late || old[0] || old[1] || old[2] || old[3] || old[4]) {
                    fprintf(stderr, "ahead-check: %s: pictures were late with no stall at all\n", consoles[c].name);
                    return 1;
                }
                continue;
            }
            double per = 100.0 / (double)(worlds * A_WORLD);
            printf("%s\"%.1f\":{\"late_reading\":%.2f", l > 1 ? "," : "", lengths[l] / 1e6, late * per);
            for (unsigned way = 0; way < WAYS; way++) {
                printf(",\"%s\":[%.2f,%.2f]", ways[way], old[way] * per, torn[way] * per);
                if (way >= 2 && torn[way] && lengths[l] <= 3500000) {
                    fprintf(stderr, "ahead-check: %s, %s: a stall of %.1f ms tore a picture\n", consoles[c].name,
                            ways[way], lengths[l] / 1e6);
                    return 1;
                }
            }
            printf("}");
        }
        printf("}}");
    }
    printf("]}\n");
    return 0;
}

int main(int argc, char **argv)
{
    static const char *const names[MODES] = { "calm", "one_stall", "pushed", "wild" };
    if (argc > 1 && !strcmp(argv[1], "--stalls"))
        return stall_table(argc > 2 ? strtoull(argv[2], NULL, 10) : 4000);
    uint64_t worlds = argc > 1 ? strtoull(argv[1], NULL, 10) : 400;
    for (seed = 0; seed < worlds; seed++) {
        make_world();
        run_world();
    }
    printf("{\"worlds\":%llu", (unsigned long long)worlds);
    for (int m = 0; m < MODES; m++)
        printf(",\"%s\":{\"frames\":%llu,\"on\":%llu,\"off\":%llu,\"not_played\":%llu,\"refreshes_counted\":%llu,"
               "\"mixed\":%llu,\"new\":%llu,\"old\":%llu,\"sparse_frames\":%llu,\"soon_frames\":%llu,"
               "\"soon_on\":%llu,\"flip_frames\":%llu,\"flip_on\":%llu,\"flip_counted\":%llu,"
               "\"stalls_by_the_clock\":%llu,\"copy_torn\":%llu,\"late_flips\":%llu}",
               names[m], (unsigned long long)total[m][T_FRAMES], (unsigned long long)total[m][T_ON],
               (unsigned long long)total[m][T_OFF], (unsigned long long)total[m][T_LOST],
               (unsigned long long)total[m][T_COUNTED], (unsigned long long)total[m][T_MIXED],
               (unsigned long long)total[m][T_NEW], (unsigned long long)total[m][T_OLD],
               (unsigned long long)total[m][T_SPARSE], (unsigned long long)total[m][T_SOON],
               (unsigned long long)total[m][T_SOON_ON], (unsigned long long)total[m][T_FLIP],
               (unsigned long long)total[m][T_FLIP_ON], (unsigned long long)total[m][T_FLIP_COUNTED],
               (unsigned long long)total[m][T_TIMED],
               (unsigned long long)total[m][T_COPY_TORN], (unsigned long long)total[m][T_LATE_FLIP]);
    printf("}\n");
    return 0;
}
