// SPDX-License-Identifier: GPL-2.0-or-later
/* Lab only. When a picture that is still being drawn may go on a screen that is
 * being read. docs/AHEAD_OF_LIGHT.md has the reasons. There is no clock and no
 * screen in here: the caller says what time it is and does with the rows what it
 * is told. Times are nanoseconds on one clock.
 *
 * The panel reads row r of the picture at  top + active * r / rows.  Rows drawn
 * before the decision are kept back. The decision is made for the moment
 * `edge` before `top`: the frame goes on screen only if every row the light
 * reaches within `reach` of that moment is drawn already. From then on the core
 * has to stay ahead of the light, and no stall shorter than `reach` lets the
 * light catch up. Otherwise nothing of the frame is shown, and the refresh
 * shows the picture before it, whole: a repeated picture, never a torn one.
 *
 * Going on screen is one of two things (`flip`):
 *   a copy  The rows kept back are written into the one picture the panel
 *           reads, between two refreshes. `edge` is the time that takes and a
 *           margin. The latest moment there is, but a copy is many writes: a
 *           stall that begins inside it leaves two pictures on the screen. That
 *           is counted like every late row. It cannot be ruled out.
 *   a flip  The rows kept back are in a second picture, and the panel is told
 *           to read that one from its next refresh on. `edge` is the blank and
 *           the time to say so. One step that happens or does not: a stall can
 *           only cost the frame its place. The caller has to know when a flip
 *           was taken (ahead_skip).
 *
 * How long before that moment may a frame with those rows go on screen? Once
 * it is on screen, a stall longer than its lead on the light tears it. While it
 * is not, a stall only costs it its place. `early` and `far` say:
 *   at the last moment   `early` is the core's longest time between two calls,
 *           `far` is 0. A stall of any length that is under way at that moment
 *           costs the frame its place and tears nothing, but the core has to
 *           be running in that short time: a stall of a third of a millisecond
 *           there repeats a picture.
 *   as soon as it can    `early` is as long as the blank (a copy) or a refresh
 *           (a flip). A short stall costs nothing. A long one that begins after
 *           the frame went on screen tears.
 *   with `far` in hand   `early` as at the last moment, and before it the frame
 *           goes on screen once a stall of `far` that began at that moment would
 *           not let the light reach the first row it lacks. Between the two.
 * A whole picture goes on screen at once in all three. None of this changes
 * what is promised: that is `reach`. It decides what a longer stall does.
 *
 * After every write the caller says when it was done (ahead_wrote). A row that
 * was not in place `near` before the light read it is counted: nothing can be
 * late on the screen without the count saying so. `near` is how well the
 * caller knows where the light is, `guard` that and the time to write a row. */
#ifndef AHEAD_SCREEN_H
#define AHEAD_SCREEN_H

#include <stdbool.h>
#include <stdint.h>

enum ahead_state {
    AHEAD_OPEN,         /* not decided: its rows are kept back */
    AHEAD_ON,           /* on screen: every further row is written at once */
    AHEAD_OFF           /* not in this refresh: nothing of it is written */
};

enum ahead_do {
    AHEAD_KEEP,         /* write nothing now */
    AHEAD_SHOW,         /* the frame goes on screen: write rows 0 to drawn-1 now */
    AHEAD_WRITE,        /* write the rows from `from` to drawn-1 now */
    AHEAD_WAIT          /* a finished picture: ask ahead_whole() again at ahead_free() */
};

struct ahead_plan {
    int64_t began;      /* the pad was read and the core started */
    int64_t top;        /* the panel reads the picture's first row */
    int64_t active;     /* from that to where a row after its last one would be read */
    int64_t blank;      /* the refresh before stopped reading this long before top */
    int64_t edge;       /* the decision is this long before top */
    int64_t early;      /* a call this long before that may say yes already: the core's longest
                         * time between two calls, or it could have no call to decide in */
    int64_t far;        /* before that: only with rows for a stall of this length from now on. 0: never */
    int64_t reach;      /* the stall that must not let the light catch up */
    int64_t guard;      /* a frame goes on screen at least this long before its first row is read */
    int64_t near;       /* a row written less than this before it is read counts as late */
    unsigned rows;
    bool flip;          /* a frame goes on screen with a flip, not with a copy */
};

struct ahead_frame {
    enum ahead_state state;
    unsigned drawn;     /* rows handed over, from the top */
    unsigned from;      /* with AHEAD_WRITE: the first row to write */
    unsigned shown;     /* rows that went on screen at the decision */
    unsigned caught;    /* rows written too late: the light read the old ones */
    unsigned hit;       /* refreshes, its own first, that read an old row because of that */
    int64_t least;      /* the least any row was ahead of the light when it was written */
    int64_t chase;      /* the same for the rows drawn after the decision */
    int64_t need;       /* top - began would have had to be this much for the rule to hold */
    int64_t last;       /* the call before this one */
    int64_t gap;        /* the longest time between two calls with rows */
    bool late;          /* off because the moment had passed, not for too few rows */
    bool broken;        /* the core took rows back or left the order: only its finished picture counts */
    bool spoiled;       /* that happened when rows were on screen already, or `mixed` */
    bool whole;         /* it went on screen as a finished picture */
    bool mixed;         /* the screen held rows of two pictures when it began */
    bool could;         /* off, though it would have been shown whole had it not waited for the last moment */
};

/* `mixed` is what ahead_end() said of the frame before. */
static inline void ahead_begin(struct ahead_frame *f, bool mixed)
{
    *f = (struct ahead_frame){ .least = INT64_MAX, .chase = INT64_MAX, .mixed = mixed, .spoiled = mixed };
}

/* When the panel reads a row. */
static inline int64_t ahead_read(const struct ahead_plan *p, unsigned row)
{
    return p->top + p->active * (int64_t)row / (int64_t)p->rows;
}

/* How many rows the light has reached at `at`. */
static inline unsigned ahead_reached(const struct ahead_plan *p, int64_t at)
{
    int64_t span = at - p->top;
    if (span <= 0)
        return 0;
    int64_t rows = (span * (int64_t)p->rows + p->active - 1) / p->active;
    return rows > (int64_t)p->rows ? p->rows : (unsigned)rows;
}

/* How many rows must be drawn for the frame to go on screen at `at`: those the
 * light reaches while a stall of `reach` lasts. */
static inline unsigned ahead_must(const struct ahead_plan *p, int64_t at)
{
    return ahead_reached(p, at + p->reach + p->guard);
}

/* What rows from `first` on, ready at `now`, ask of the head start. */
static inline void ahead_note(struct ahead_frame *f, const struct ahead_plan *p, unsigned first, int64_t now)
{
    int64_t after = p->reach + p->guard - p->active * (int64_t)first / (int64_t)p->rows;
    int64_t need = now - p->began + (after < p->edge ? after : p->edge);
    if (need > f->need)
        f->need = need;
}

/* The earliest moment anything of this frame may be written where the panel
 * reads: the refresh before has read its last row. With a flip the frame has a
 * picture of its own until then, so there is nothing to wait for. */
static inline int64_t ahead_free(const struct ahead_plan *p)
{
    return p->flip ? INT64_MIN : p->top - p->blank + p->guard;
}

/* The last moment a frame can still go on screen: a copy must be done before the
 * light is there, a flip must be asked for before the panel takes it. */
static inline int64_t ahead_until(const struct ahead_plan *p)
{
    return p->flip ? p->top - p->edge : p->top - p->guard;
}

/* Rows first to end-1 are on the screen, and it is `now`. To call after every
 * write that AHEAD_SHOW or AHEAD_WRITE asked for, the sooner after a row the
 * truer: all of them count as written at `now`. */
static inline void ahead_wrote(struct ahead_frame *f, const struct ahead_plan *p, unsigned first, unsigned end,
                               int64_t now)
{
    for (unsigned row = first; row < end; row++) {
        int64_t ahead = ahead_read(p, row) - now;
        if (ahead < f->least)
            f->least = ahead;
        if (row >= f->shown && ahead < f->chase)
            f->chase = ahead;
        if (ahead < p->near) {                  /* and a refresh later the light is there again */
            unsigned hit = 1 + (unsigned)((p->near - ahead) / (p->active + p->blank));
            f->caught++;
            if (hit > f->hit)
                f->hit = hit;
        }
    }
}

/* A frame with all its rows in hand has nothing to wait for. One with rows
 * still to come waits for the last moment, or for a lead of `far` on the light,
 * so that a stall before it costs the frame its place and not the picture its
 * wholeness. */
static inline enum ahead_do ahead_decide(struct ahead_frame *f, const struct ahead_plan *p, int64_t now)
{
    int64_t last = p->top - p->edge;
    if (now < ahead_free(p))
        return AHEAD_KEEP;
    if (now <= ahead_until(p) && f->drawn >= ahead_must(p, now > last ? now : last) &&
        (f->drawn == p->rows || now >= last - p->early ||
         (p->far && f->drawn >= ahead_reached(p, now + p->far + p->guard)))) {
        f->state = AHEAD_ON;
        f->shown = f->drawn;
        return AHEAD_SHOW;
    }
    if (now < last) {                           /* there is still time to draw more */
        f->could |= f->drawn >= ahead_must(p, last);
        return AHEAD_KEEP;
    }
    f->state = AHEAD_OFF;
    f->late = now > ahead_until(p);
    return AHEAD_KEEP;
}

/* This frame cannot go on screen after all: its flip was asked for too late for
 * its refresh, or the frame before left it no picture to draw into. */
static inline void ahead_skip(struct ahead_frame *f)
{
    f->state = AHEAD_OFF;
    f->late = true;
    f->could = false;
}

/* For a frame that had its rows in time and stayed off: had it gone on screen
 * then, would the rows from `first` on, ready only now, have been in time? */
static inline void ahead_might(struct ahead_frame *f, const struct ahead_plan *p, unsigned first, int64_t now)
{
    if (f->state == AHEAD_OFF && now > ahead_read(p, first) - p->near)
        f->could = false;
}

/* The core hands over rows first to first+count-1 of the coming picture. */
static inline enum ahead_do ahead_rows(struct ahead_frame *f, const struct ahead_plan *p, unsigned first,
                                       unsigned count, int64_t now)
{
    unsigned end = first + count;
    enum ahead_do what = AHEAD_KEEP;
    if (first != f->drawn || end > p->rows) {   /* not the next rows from the top */
        f->spoiled |= f->state == AHEAD_ON;
        f->broken = true;
        f->could = false;
    }
    if (f->broken)
        return AHEAD_KEEP;
    if (first && now - f->last > f->gap)
        f->gap = now - f->last;
    f->last = now;
    ahead_note(f, p, first, now);
    f->drawn = end;
    switch (f->state) {
    case AHEAD_ON:
        f->from = first;
        return AHEAD_WRITE;
    case AHEAD_OPEN:
        what = ahead_decide(f, p, now);
        break;
    default:
        break;
    }
    ahead_might(f, p, first, now);
    return what;
}

/* The core takes back what it handed over for the coming picture. */
static inline void ahead_void(struct ahead_frame *f)
{
    f->spoiled |= f->state == AHEAD_ON;
    f->broken = true;
    f->could = false;
}

/* A finished picture that was never decided on. It may go on screen as soon as
 * the refresh before has read its last row, and no later than ahead_until(). */
static inline enum ahead_do ahead_whole(struct ahead_frame *f, const struct ahead_plan *p, int64_t now)
{
    if (f->state != AHEAD_OPEN)
        return AHEAD_KEEP;
    if (now < ahead_free(p))
        return AHEAD_WAIT;
    if (now <= ahead_until(p)) {
        f->state = AHEAD_ON;
        f->shown = p->rows;
        f->whole = true;
        return AHEAD_SHOW;
    }
    f->state = AHEAD_OFF;
    f->late = true;
    return AHEAD_KEEP;
}

/* The picture is finished. */
static inline enum ahead_do ahead_picture(struct ahead_frame *f, const struct ahead_plan *p, int64_t now)
{
    if (f->broken) {
        int64_t need = now - p->began + p->edge;
        f->need = need > f->need ? need : f->need;
        if (f->state == AHEAD_OFF)
            return AHEAD_KEEP;
        f->drawn = 0;
        if (f->state == AHEAD_ON) {             /* what is on screen is not this picture: put all of it right */
            f->from = 0;
            f->drawn = p->rows;
            return AHEAD_WRITE;
        }
    }
    if (f->drawn < p->rows) {
        ahead_note(f, p, f->drawn, now);
        ahead_might(f, p, f->drawn, now);
    }
    switch (f->state) {
    case AHEAD_ON:
        if (f->drawn == p->rows)
            return AHEAD_KEEP;
        f->from = f->drawn;                     /* rows the core never handed over */
        f->drawn = p->rows;
        return AHEAD_WRITE;
    case AHEAD_OPEN:
        f->drawn = p->rows;
        return ahead_whole(f, p, now);
    default:
        return AHEAD_KEEP;
    }
}

/* The core's run is over. Rows on screen and no picture after them: the rest
 * comes a refresh later, so the screen holds two pictures until a frame goes on
 * whole. Says whether it does: for the next ahead_begin(). */
static inline bool ahead_end(struct ahead_frame *f, bool picture)
{
    if (f->state != AHEAD_ON)
        return f->mixed;
    if (!picture)
        f->spoiled = true;
    return !picture;
}

/* The slowest of the last 1,024 frames, as bird-pace.h remembers them: 16
 * blocks of 64, about 17 seconds. */
#define AHEAD_BLOCKS 16
#define AHEAD_BLOCK 64

struct ahead_memory {
    int64_t slowest[AHEAD_BLOCKS];
    unsigned block, frames;
};

static inline void ahead_learn(struct ahead_memory *m, int64_t took)
{
    if (m->frames == AHEAD_BLOCK) {
        m->block = (m->block + 1) % AHEAD_BLOCKS;
        m->slowest[m->block] = 0;
        m->frames = 0;
    }
    if (took > m->slowest[m->block])
        m->slowest[m->block] = took;
    m->frames++;
}

static inline int64_t ahead_slowest(const struct ahead_memory *m)
{
    int64_t most = 0;
    for (unsigned i = 0; i < AHEAD_BLOCKS; i++)
        if (m->slowest[i] > most)
            most = m->slowest[i];
    return most;
}

#endif
