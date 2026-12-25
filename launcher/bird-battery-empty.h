/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * When the battery is as good as empty (docs/LOW_BATTERY.md). bird-powerstate
 * calls empty_look() at the moments it already wakes for, only when built with
 * BIRD_BATTERY_EMPTY 1. No build is: check B32 has to give the levels first.
 */
#ifndef BIRD_BATTERY_EMPTY_H
#define BIRD_BATTERY_EMPTY_H

#ifndef BIRD_BATTERY_EMPTY
#define BIRD_BATTERY_EMPTY 0   /* 1 turns it on */
#endif

/* The levels, all guesses until B32 (tools/a53/battery_end.py prints them). */
#define EMPTY_PERCENT 5      /* P */
#define EMPTY_LOW_MV 3300    /* V-low: empty whatever the percent says */
#define EMPTY_HIGH_MV 3700   /* V-high: above it a low percent is not believed */

#define EMPTY_WARN_PERCENT (EMPTY_PERCENT + 5 < 10 ? 10 : EMPTY_PERCENT + 5)
#define EMPTY_VOLTAGE_FROM 20  /* the voltage is only read at this percent and below */
#define EMPTY_READINGS 3       /* in a row, to switch off */
#define EMPTY_WARN_READINGS 2
#define EMPTY_APART 20         /* seconds between two readings that both count */
#define EMPTY_ASK_AGAIN 300    /* seconds; still on by then, it is said again */

enum empty_say { EMPTY_NOTHING, EMPTY_WARN, EMPTY_NOW };

struct battery_empty {
    unsigned char hits, low, warned, sent;
    unsigned char again;       /* it was called empty: one reading is enough now */
    long long at;              /* seconds since the start at the last counted reading */
    long long asked;           /* and when it was last called empty */
};

/* Whether this one reading says empty. With a cable that does not keep up,
 * only the voltage counts. */
static inline int empty_reading(int discharging, int cable, int percent, int millivolts) {
    return discharging == 1 && percent >= 0 && millivolts > 0 &&
        (millivolts <= EMPTY_LOW_MV ||
         (cable == 0 && percent <= EMPTY_PERCENT && millivolts <= EMPTY_HIGH_MV));
}

/* discharging: 1 the status says Discharging, 0 it says something else, -1
 * unread. cable: USB online, 1, 0 or -1. percent and millivolts: -1 unread.
 * Says each thing once for each time on battery. A cable that comes and goes
 * eats into what is left, so after the first call one reading is enough. */
static inline enum empty_say empty_look(struct battery_empty *e, int discharging, int cable,
                                        int percent, int millivolts, long long now) {
    /* Nobody may have heard it, or what did was killed. */
    if (e->sent && now - e->asked >= EMPTY_ASK_AGAIN)
        e->sent = 0;
    if (percent > EMPTY_WARN_PERCENT && (millivolts <= 0 || millivolts > EMPTY_LOW_MV))
        e->again = 0;
    if (discharging == 0) {
        *e = (struct battery_empty){.again = e->again};
        return EMPTY_NOTHING;
    }
    if (discharging != 1 || percent < 0 || millivolts <= 0) {
        e->hits = e->low = 0;
        return EMPTY_NOTHING;
    }
    int empty = empty_reading(discharging, cable, percent, millivolts);
    int low = empty || percent <= EMPTY_WARN_PERCENT;
    if (!empty) e->hits = 0;
    if (!low) e->low = 0;
    if (!low || ((e->hits || e->low) && now - e->at < EMPTY_APART))
        return EMPTY_NOTHING;
    e->at = now;
    if (empty && e->hits < EMPTY_READINGS) e->hits++;
    if (e->low < EMPTY_WARN_READINGS) e->low++;
    if (empty && e->hits >= (e->again ? 1 : EMPTY_READINGS) && !e->sent) {
        e->sent = e->warned = e->again = 1;
        e->asked = now;
        return EMPTY_NOW;
    }
    if (e->low >= EMPTY_WARN_READINGS && !e->warned) {
        e->warned = 1;
        return EMPTY_WARN;
    }
    return EMPTY_NOTHING;
}

/* bird-standby did not switch off (a cable, mostly): say it again when due. */
static inline void empty_cancelled(struct battery_empty *e) {
    e->sent = e->hits = e->low = 0;
}

/* A reading is waiting to be confirmed: look again after EMPTY_APART. */
static inline int empty_soon(const struct battery_empty *e) {
    return !e->sent && (e->hits || (e->low && !e->warned));
}

#endif
