/* What the clock remembers, and when it has to ring next (apps/clock/README.md). */
#ifndef CLOCK_DATA_H
#define CLOCK_DATA_H
#include <stdbool.h>
#include <stdint.h>

#define ALARMS 8
#define MISSED 3
#define LATE 600                /* seconds after which ringing helps nobody */
#define SNOOZE 540
#define SNOOZES 3

struct alarm {
    bool on;
    int hour, minute;
    int days;                   /* bit 0 is Sunday; none means once */
    int64_t due;                /* Unix time, fixed when it is set */
};
enum timer_state { TIMER_IDLE, TIMER_RUNS, TIMER_PAUSED };
enum ring { RING_ALARM = 1, RING_TIMER };
struct missed {
    enum ring what;
    int64_t when;
};
struct clock_data {
    char zone[64];
    bool twelve;                /* 1:30 PM */
    bool monday;                /* the calendar's weeks start there */
    int sound;
    struct alarm alarm[ALARMS];
    int alarms;
    enum timer_state timer;
    int length;                 /* seconds, the last one chosen */
    int64_t left;               /* paused: milliseconds */
    char boot[40];              /* running: the start it belongs to... */
    int64_t end_boot, end;      /* ...its end since that start in ms, and in Unix time */
    int64_t snooze;             /* Unix time, 0 none */
    int snoozes;
    struct missed missed[MISSED];
    int misses;
    bool damaged;               /* a part of the file was not understood: save keeps a copy */
};

/* $HOME/clock.tsv. Without one: the defaults. Every line of a damaged one that is
 * whole counts, and the first save leaves the damaged one as clock.tsv.damaged. */
void clock_load(struct clock_data *data);
/* Also writes $HOME/waiting, or removes it when nothing is to ring. */
bool clock_save(const struct clock_data *data);
unsigned long clock_saved_as(void);     /* changes when anyone saves */
bool clock_wakes(void);                 /* false: nothing can switch the handheld on */
void clock_zone(const char *zone);      /* for localtime() and mktime() */

int64_t clock_now(void);                /* Unix time */
int64_t clock_boot_ms(void);            /* since the start, counts sleep */
int64_t clock_alarm_next(const struct alarm *alarm, int64_t now);
void clock_alarms_again(struct clock_data *data); /* the time or the zone changed */
void clock_timer_start(struct clock_data *data, int64_t ms);
int64_t clock_timer_left(const struct clock_data *data);    /* milliseconds */
int64_t clock_next(const struct clock_data *data);  /* ms until it rings, -1 never */
/* Takes what is due off the list and says what it was, with its own time.
 * Too late goes to missed instead. 0: nothing to ring. */
enum ring clock_take(struct clock_data *data, int64_t *when);
void clock_miss(struct clock_data *data, enum ring what, int64_t when);
/* "07:30" or "7:30 AM" */
void clock_text(const struct clock_data *data, char *out, int size, int hour, int minute);

#endif
