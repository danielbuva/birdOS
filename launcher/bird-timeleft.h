/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * How long the battery has left, learned from this person's own use. The chip
 * can't measure what is drawn, only how full it is, so this times each percent
 * that goes by while awake and off the cable. Integers only; bird-powerstate
 * calls it at the moments it already wakes for.
 */
#ifndef BIRD_TIMELEFT_H
#define BIRD_TIMELEFT_H

#define LEFT_STEPS 5           /* whole percents timed before a number is shown */
#define LEFT_MEMORY 16         /* about how many recent percents the rate follows */
#define LEFT_FASTEST 60        /* seconds a percent: a hundred minutes of play */
#define LEFT_SLOWEST 3600

struct bird_left {
    int percent;               /* at the last mark, -1: none */
    int whole;                 /* the mark was a percent going by, so the next step is whole */
    long long at;              /* seconds awake at the mark */
    unsigned seconds, steps;   /* the learned rate, and how much it stands on */
};

/* The next step is timed from here on: the cable, or a sleep, came between. */
static inline void bird_left_forget(struct bird_left *s)
{
    s->percent = -1;
    s->whole = 0;
}

/* One look at the gauge. `at` counts awake seconds only. True when the rate
 * changed. */
static inline int bird_left_look(struct bird_left *s, int percent, int discharging, long long at)
{
    int learned = 0;
    if (discharging != 1 || percent < 0 || percent > 100) {
        bird_left_forget(s);
        return 0;
    }
    if (percent == s->percent)
        return 0;
    int drop = s->percent - percent;
    /* A gauge that jumps more than a few percent is correcting itself. */
    if (s->percent >= 0 && s->whole && drop > 0 && drop <= 3) {
        long long each = (at - s->at) / drop;
        unsigned value = each < LEFT_FASTEST ? LEFT_FASTEST : each > LEFT_SLOWEST ? LEFT_SLOWEST : (unsigned)each;
        unsigned held = s->steps < LEFT_MEMORY - 1 ? s->steps : LEFT_MEMORY - 1;
        s->seconds = (s->seconds * held + value) / (held + 1);
        if (s->steps < 1000)
            s->steps++;
        learned = 1;
    }
    s->whole = s->percent >= 0 && drop > 0;
    s->percent = percent;
    s->at = at;
    return learned;
}

/* Minutes left, to the nearest ten. -1: not learned yet, or no number. */
static inline int bird_left_minutes(const struct bird_left *s, int percent)
{
    if (s->steps < LEFT_STEPS || percent < 0 || percent > 100)
        return -1;
    int minutes = (int)((unsigned long)percent * s->seconds / 60);
    return (minutes + 5) / 10 * 10;
}

#endif
