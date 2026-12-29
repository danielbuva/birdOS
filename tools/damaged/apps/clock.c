/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The clock's file with the alarms, damaged or on a card that fails
 * (apps/clock/clock-data.c), and the small one that wakes it (clock-wait.c). */
#include "card.h"
#include <poll.h>

/* The same moment in every run: 2026-12-22 12:00 UTC, an hour after a start. */
static int fixed_time(clockid_t clock, struct timespec *t)
{
    *t = (struct timespec){ clock == CLOCK_REALTIME ? 1797940800 : 3600, 0 };
    return 0;
}
enum { ARMED = 42 };
static int no_poll(struct pollfd *files, nfds_t count, int wait)
{
    _exit(count && files[0].fd >= 0 && (files[0].events & POLLIN) && wait < 0 ? ARMED : 1);
}
#define clock_gettime fixed_time
#define poll no_poll
#include "../../../apps/clock/clock-data.c"
#define main wait_main
#define now wait_now
#include "../../../apps/clock/clock-wait.c"
#undef main
#undef now

#define SAVED "/storage/home/clock.tsv"
#define WAITING "/storage/home/waiting"

static struct clock_data *seen;         /* shared with the child */

static int load(void *data)
{
    clock_load(seen);
    int64_t when = 0;
    struct clock_data copy = *seen;
    clock_next(&copy);
    clock_take(&copy, &when);
    return 0;
}

static int save(void *data)
{
    struct clock_data mine;
    clock_load(&mine);
    mine.twelve = !mine.twelve;
    if (data)
        clock_alarms_again(&mine);
    return clock_save(&mine) ? 0 : 3;
}

static int waiting(void *data) { return wait_main(0, NULL); }

static int first_alarm(void *data)
{
    struct clock_data mine;
    clock_load(&mine);
    mine.alarm[mine.alarms++] = (struct alarm){ true, 13, 0, 0, clock_now() + 3600 };
    return clock_save(&mine) ? 0 : 3;
}

static bool has_line(const uint8_t *bytes, size_t n, const char *line)
{
    size_t length = strlen(line);
    for (const uint8_t *at = bytes; (at = memmem(at, n - (size_t)(at - bytes), line, length)); at++)
        if (at == bytes || at[-1] == '\n')
            return true;
    return false;
}

static int saved_alarms(const struct clock_data *data, int hour, int minute)
{
    int n = 0;
    for (int i = 0; i < data->alarms; i++)
        n += data->alarm[i].on && data->alarm[i].hour == hour && data->alarm[i].minute == minute && data->alarm[i].due > 0;
    return n;
}

static void one_case(void)
{
    char good[1500], line[ALARMS][80];
    int alarms = 1 + (int)chance(ALARMS), hour[ALARMS], minute[ALARMS];
    int n = sprintf(good, "bird-clock 1\nzone\tEurope/Berlin\nhours\t24\nsound\t2\nlength\t600\nweek\t1\n");
    for (int i = 0; i < alarms; i++) {
        hour[i] = i * 3, minute[i] = 7 * i;
        sprintf(line[i], "alarm\t1\t%d\t%d\t%d\t%lld\n", hour[i], minute[i], (int)chance(128), 1797940800LL + 5000 * (i + 1));
        n += sprintf(good + n, "%s", line[i]);
    }
    n += sprintf(good + n, chance(2) ? "timer\t11111111-2222-3333-4444-555555555555\t4000000\t1797942000\n" : "paused\t30000\n");
    n += sprintf(good + n, "snooze\t1797941100\t2\nmissed\t1\t1797900000\nmissed\t2\t1797900001\n");
    setenv("HOME", "/storage/home", 1);
    enum { DAMAGED, CARD_FAILS, WAITING_DAMAGED, FIRST_ALARM, KINDS } kind = kind_of(KINDS);
    enum damage how = chance(DAMAGES);
    size_t size = (size_t)n;
    int status;

    if (kind == FIRST_ALARM) {
        card_put_text(SAVED, "bird-clock 1\nzone\tEurope/Berlin\n");
        card.fault = (enum fault)(WRITE_FAILS + card_now->number % 3);
        card.at = 1 + (int)(card_now->number / 3 % 20);
        doing("first alarm, fault %d at call %d", card.fault, card.at);
        status = in_child(first_alarm, NULL);
        card.fault = NO_FAULT;
        if (in_child(load, NULL) || strcmp(seen->zone, "Europe/Berlin"))
            bad("the settings are gone");
        else if (seen->alarms && access(WAITING, F_OK))
            bad("the alarm is saved but nothing starts the waiter");
        else if (!status && !seen->alarms)
            bad("the alarm was not saved");
        return;
    }

    if (kind == WAITING_DAMAGED) {
        static const char text[] = "bird-wait 1\nreal 1797941800\nboot 11111111-2222-3333-4444-555555555555 4000000 1797942000\n";
        uint8_t *bytes = damaged(text, sizeof(text) - 1, how, &size);
        doing("waiting: %s", damage_names[how]);
        card_put(SAVED, good, (size_t)n);
        card_put(WAITING, bytes, size);
        card_put_folder("/run/bird");
        if ((status = in_child(waiting, NULL)) != ARMED)
            bad("no timer for the saved alarm, exit %d", status);
        free(bytes);
        return;
    }
    if (kind == CARD_FAILS) {
        card_put(SAVED, good, size);
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(card.fault < WRITE_FAILS ? 2 : 10);
        card.on = card.fault != POWER_CUT && chance(2);
        doing("fault %d at call %d%s", card.fault, card.at, card.on ? " and on" : "");
        status = in_child(save, NULL);
        bool reading = card.fault < WRITE_FAILS;
        card.fault = NO_FAULT;
        if (reading && status == 1 && !card_is(SAVED, good, size))
            bad("could not be read and was replaced");
        if (in_child(load, NULL))
            bad("does not load after the fault");
        for (int i = 0; i < alarms; i++)
            if (!saved_alarms(seen, hour[i], minute[i]))
                bad("alarm %d is gone", i);
        if (strcmp(seen->zone, "Europe/Berlin") || seen->misses != 2)
            bad("a setting is gone");
        return;
    }
    uint8_t *bytes = damaged(good, size, how, &size);
    card_put(SAVED, bytes, size);
    doing("%s", damage_names[how]);
    for (int look = 0; look < 2; look++) {
        if ((status = in_child(load, NULL))) {
            if (status > 0)
                bad("exit %d", status);
            break;
        }
        for (int i = 0; i < alarms; i++)
            if (has_line(bytes, size, line[i]) && how != TWICE && !saved_alarms(seen, hour[i], minute[i]))
                bad("%s: alarm %02d:%02d is gone", look ? "after a change" : "at the first look", hour[i], minute[i]);
        if (look)
            break;
        if (in_child(save, chance(2) ? "again" : NULL) > 0)
            bad("not saved");
        else if (memchr(bytes, 0, size) && !card_is(SAVED ".damaged", bytes, size))
            bad("no copy of the damaged file");
    }
    free(bytes);
}

int main(int argc, char **argv)
{
    seen = mmap(NULL, sizeof(*seen), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    return run_cases(argc, argv);
}
