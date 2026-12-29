/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Playtime over a damaged journal, damaged totals and a card that fails
 * (docs/PLAYTIME.md). Every start and every total whose own lines are still
 * whole must count, the same on every later look, and once. */
#include "card.h"
#define main playtime_main
#include "../../../apps/playtime/playtime.c"
#undef main

#define LOG STATE "/play-log"
#define TOTALS HOME_DIR "/playtime-totals"
#define NOON 1797940800LL       /* 2026-12-22 12:00 UTC */
#define SAID "/tmp/said"
#define BOOTS 200
#define OLD 40

static char boots[BOOTS][9];
static const char *longer = "";  /* a long name makes a long journal with few starts */

static int report_main(void *verb)
{
    static char *args[4] = { "bird-playtime" };
    int n = 1;
    for (char *word = strtok(verb, " "); word && n < 3; word = strtok(NULL, " "))
        args[n++] = word;
    setenv("BIRD_PLAYTIME_BOOT", "ffffffff", 1);
    setenv("BIRD_PLAYTIME_UPTIME", "50", 1);
    setenv("BIRD_PLAYTIME_EPOCH", "1797941000", 1);
    return playtime_main(n, args);
}

static char *look(const char *verb, int *status)
{
    char words[64];
    snprintf(words, sizeof(words), "%s", verb);
    child_says = SAID;
    *status = in_child(report_main, words);
    child_says = NULL;
    return card_get(SAID, NULL);
}

/* What the report says of a game or a day; -1: nothing. */
static long said(const char *report, const char *game, int *starts)
{
    for (const char *line = report; line && *line; line = strchr(line, '\n'), line = line ? line + 1 : NULL) {
        long total, count;
        int at = 0;
        size_t length = strcspn(line, "\n"), name = strlen(game);
        if (sscanf(line, "game\t%ld\t%*d\t%*d\t%ld%n", &total, &count, &at) == 2 && length > name &&
            line[length - name - 1] == '\t' && !strncmp(line + length - name, game, name)) {
            if (starts)
                *starts = (int)count;
            return total;
        }
    }
    return -1;
}

static long said_day(const char *report, int day)
{
    char want[32];
    long screen;
    snprintf(want, sizeof(want), "day\t%d\t", day);
    const char *at = strstr(report, want);
    return at && sscanf(at + strlen(want), "%ld", &screen) == 1 ? screen : -1;
}

/* Is this line whole in the bytes? */
static bool has_line(const uint8_t *bytes, size_t n, const char *line)
{
    size_t length = strlen(line);
    for (const uint8_t *at = bytes; (at = memmem(at, n - (size_t)(at - bytes), line, length)); at++)
        if ((at == bytes || at[-1] == '\n') && at + length < bytes + n && at[length] == '\n')
            return true;
    return false;
}

static void start_line(char *out, int i) { sprintf(out, "g %s %d %lld " ROMS "GBA/%sGame %d.gba", boots[i], 5 + i % 9, NOON + i * 40LL, longer, i); }
static void end_line(char *out, int i) { sprintf(out, "e %s %d %lld 0", boots[i], 15 + i % 9 + i, NOON + i * 41LL + 10); }

static size_t journal(char *out, int count, bool more)
{
    size_t n = 0;
    char a[500], b[500];
    for (int i = 0; i < count; i++) {
        start_line(a, i), end_line(b, i);
        n += (size_t)sprintf(out + n, "\n%s\n", a);
        if (more && i % 3 == 0)
            n += (size_t)sprintf(out + n, "\na %s %d %lld\n", boots[i], 7 + i % 9, NOON + i * 40LL + 2);
        n += (size_t)sprintf(out + n, "\n%s\n", b);
    }
    n += (size_t)sprintf(out + n, "\ng ffffffff 20 %lld " ROMS "PSX/Now.chd\n", NOON + 170);
    return n;
}

static size_t old_totals(char *out)
{
    size_t n = (size_t)sprintf(out, "bird-playtime 1\n");
    for (int i = 0; i < OLD; i++)
        n += (size_t)sprintf(out + n, "b %08x\n", 0xc0000000u + (unsigned)i * 7919);
    for (int i = 0; i < OLD; i++)
        n += (size_t)sprintf(out + n, "d %d %d %d\n", 20260301 + i % 28 + i / 28 * 100, 1000 + i, 500 + i);
    for (int i = 0; i < OLD; i++)
        n += (size_t)sprintf(out + n, "t %d %d %lld " ROMS "SNES/Old %d.sfc\nf %lld " ROMS "SNES/Old %d.sfc\n", 5000 + i,
                             i + 1, NOON - 9000000 + i, i, NOON - 9900000 + i, i);
    for (int i = 0; i < OLD; i++)
        n += (size_t)sprintf(out + n, "p %d %d " ROMS "SNES/Old %d.sfc\n", 20260301 + i % 28, 500 + i, i);
    return n;
}

static bool with_nul(const uint8_t *bytes, size_t n) { return memchr(bytes, 0, n) != NULL; }

/* Every whole line counts. */
static void check_whole(const char *report, const uint8_t *log, size_t log_size, const uint8_t *old, size_t old_size,
                        int count, bool once)
{
    char a[500], b[500];
    for (int i = 0; i < count; i++) {
        int starts = 0;
        start_line(a, i), end_line(b, i);
        if (!has_line(log, log_size, a) || !has_line(log, log_size, b))
            continue;
        snprintf(b, sizeof(b), ROMS "GBA/%sGame %d.gba", longer, i);
        long total = said(report, b, &starts);
        if (total < 10 + i || starts < 1 || (once && (total != 10 + i || starts != 1)))
            bad("game %d: %ld s in %d starts, not %d in 1", i, total, starts, 10 + i);
    }
    for (int i = 0; old && i < OLD; i++) {
        snprintf(a, sizeof(a), "t %d %d %lld " ROMS "SNES/Old %d.sfc", 5000 + i, i + 1, NOON - 9000000 + i, i);
        snprintf(b, sizeof(b), ROMS "SNES/Old %d.sfc", i);
        if (has_line(old, old_size, a) && said(report, b, NULL) < 5000 + i)
            bad("old game %d: %ld s, not %d", i, said(report, b, NULL), 5000 + i);
        int day = 20260301 + i % 28 + i / 28 * 100;
        snprintf(a, sizeof(a), "d %d %d %d", day, 1000 + i, 500 + i);
        if (has_line(old, old_size, a) && said_day(report, day) < 1000 + i)
            bad("day %d: %ld s of screen, not %d", day, said_day(report, day), 1000 + i);
    }
}

/* A clock that was once ahead leaves days out of order for good. That may not make
 * every later start slow, and a day that is there twice still counts once. */
static void ahead_case(void)
{
    enum { DAYS = 1000, GAMES = 60 };
    static char text[8000000];
    int status;
    size_t n = (size_t)sprintf(text, "bird-playtime 1\n");
    for (int i = 0; i < GAMES; i++)
        n += (size_t)sprintf(text + n, "t 1000 10 %lld " ROMS "SNES/Old %d.sfc\n", NOON, i);
    n += (size_t)sprintf(text + n, "p 20990101 9 " ROMS "SNES/Old 1.sfc\n");
    for (int i = 0; i < DAYS; i++)
        for (int k = 0; k < GAMES; k++)
            n += (size_t)sprintf(text + n, "p %d 1 " ROMS "SNES/Old %d.sfc\n",
                                 20260101 + i / 336 * 10000 + i % 336 / 28 * 100 + i % 28, k);
    card_put_folder(HOME_DIR);
    int twice = (int)chance(2);
    if (twice)
        n += (size_t)sprintf(text + n, "p 20260101 5000 " ROMS "SNES/Old 7.sfc\n");
    card_put(TOTALS, text, n);
    doing("a clock that was ahead%s", twice ? ", a day twice" : "");
    char *report = look("year 2026", &status);
    if (status || !report || strncmp(report, "year\t2026\t20160\t", 16))
        bad("exit %d: %.300s", status, report ? report : "");
    free(report);
}

static void one_case(void)
{
    static char log[400000], old[20000];
    int status, count = 1 + (int)chance(60);
    enum { LOG_DAMAGED, TOTALS_DAMAGED, FOLDED_TOTALS_DAMAGED, CARD_FAILS, IN_THE_WAY, AHEAD, KINDS } kind = kind_of(KINDS);
    enum damage how = chance(DAMAGES);
    if (kind == AHEAD) {
        ahead_case();
        return;
    }
    longer = "";
    if (!chance(kind == CARD_FAILS ? 2 : 5)) {
        longer = "A name so long that a hundred starts of it are more than the journal may hold before it is cut "
                 "down to the starts of the running handheld, which is what this one is here to try, again and again, "
                 "because that is when lines go/";
        count = 100 + (int)chance(40);
    }
    for (int i = 0; i < count; i++)
        snprintf(boots[i], sizeof(boots[i]), "%08x", (chance(1u << 31) | 1) ^ (unsigned)i << 8);
    size_t log_size = journal(log, count, chance(2)), old_size = old_totals(old);
    card_put_folder(HOME_DIR);
    if (kind == CARD_FAILS || kind == IN_THE_WAY) {
        card_put(LOG, log, log_size);
        card_put(TOTALS, old, old_size);
        if (kind == CARD_FAILS) {
            static const char *const only[] = { NULL, NULL, "/play-log", "/playtime-totals" };
            card.fault = chance(2) ? POWER_CUT : READ_FAILS + chance(POWER_CUT);
            card.at = 1 + (int)chance(card.fault == POWER_CUT ? 14 : 20);
            card.only = card.fault == POWER_CUT ? NULL : only[chance(4)];
            card.on = chance(2);
            doing("fault %d at call %d%s%s, %d starts", card.fault, card.at, card.on ? " and on" : "",
                  card.only ? card.only : "", count);
        } else {
            doing("folder in place of the %s", chance(2) ? "journal" : "totals");
            const char *path = strstr(card_now->what, "journal") ? LOG : TOTALS;
            card_put_folder("/storage/keep");
            __real_rename(card_path(path), card_path("/storage/keep/it"));
            card_put_folder(path);
        }
        char *first = look("report", &status);
        /* A child changes its own copy of `card` only. */
        card.fault = NO_FAULT;
        if (kind == IN_THE_WAY) {
            const char *path = strstr(card_now->what, "journal") ? LOG : TOTALS;
            const char *other = path == LOG ? TOTALS : LOG;
            if (!card_is(other, path == LOG ? old : log, path == LOG ? old_size : log_size))
                bad("the other file changed");
            if (rmdir(card_path(path)))
                bad("the folder is gone");
            __real_rename(card_path("/storage/keep/it"), card_path(path));
        }
        free(first);
        for (int again = 0; again < 2; again++) {
            char *report = look("report", &status);
            if (status || !report) {
                bad("exit %d after the fault", status);
                free(report);
                return;
            }
            check_whole(report, (void *)log, log_size, (void *)old, old_size, count, true);
            for (int i = 0; i < OLD; i += 7) {
                char name[500];
                snprintf(name, sizeof(name), ROMS "SNES/Old %d.sfc", i);
                if (said(report, name, NULL) != 5000 + i)
                    bad("old game %d is %ld s", i, said(report, name, NULL));
            }
            free(report);
        }
        return;
    }

    size_t size;
    uint8_t *bytes;
    if (kind == LOG_DAMAGED) {
        bytes = damaged(log, log_size, how, &size);
        card_put(LOG, bytes, size);
        if (chance(3))
            card_put(TOTALS, old, old_size);
    } else {
        card_put(LOG, log, log_size);
        card_put(TOTALS, old, old_size);
        if (kind == FOLDED_TOTALS_DAMAGED) {
            free(look("report", &status));
            size_t now = 0;
            char *folded_now = card_get(TOTALS, &now);
            bytes = damaged(folded_now, now, how, &size);
            free(folded_now);
        } else
            bytes = damaged(old, old_size, how, &size);
        card_put(TOTALS, bytes, size);
    }
    doing("%s: %s, %d starts", kind == LOG_DAMAGED ? "journal" : kind == TOTALS_DAMAGED ? "totals" : "folded totals",
          damage_names[how], count);
    bool had_old = !access(card_path(TOTALS), F_OK);
    char *first = look("report", &status), *later;
    if (status < 0)
        goto out;
    if (status) {
        /* Refused, for the totals of a later birdOS: nothing may have changed. */
        if (kind == LOG_DAMAGED || !card_is(TOTALS, bytes, size) || strncmp((char *)bytes, "bird-playtime ", 14))
            bad("exit %d", status);
        goto out;
    }
    if (kind == FOLDED_TOTALS_DAMAGED) {
        /* What was counted already is not counted again. */
        for (int i = 0; i < count && (how < ONE_BIT || how == BYTES_OUT || (how >= LONG_LINE && how <= BAD_UTF8)); i++) {
            char name[500];
            snprintf(name, sizeof(name), ROMS "GBA/%sGame %d.gba", longer, i);
            if (said(first, name, NULL) > 10 + i)
                bad("game %d counted twice: %ld s", i, said(first, name, NULL));
        }
        check_whole(first, NULL, 0, bytes, size, 0, false);
    } else
        check_whole(first, kind == LOG_DAMAGED ? bytes : (void *)log, kind == LOG_DAMAGED ? size : log_size,
                    kind == LOG_DAMAGED ? had_old ? (void *)old : NULL : bytes,
                    kind == LOG_DAMAGED ? old_size : size, count, false);
    const char *file = kind == LOG_DAMAGED ? LOG : TOTALS;
    if (with_nul(bytes, size) && !card_is(file, bytes, size) &&
        !card_is(kind == LOG_DAMAGED ? LOG ".damaged" : TOTALS ".damaged", bytes, size))
        bad("the damaged file was replaced and no copy kept");
    /* A limit and the time allowed on top, as damaged. */
    static const char limit[] = "daily=60\nbedtime=2230\nmorning=0700\nsleep=1\ncode=ABCD\n", extra[] = "20261222 900 1797941900\n";
    size_t small;
    uint8_t *other = damaged(limit, sizeof(limit) - 1, chance(3) ? INTACT : chance(DAMAGES), &small);
    card_put(STATE "/play-limit", other, small);
    free(other);
    other = damaged(extra, sizeof(extra) - 1, chance(DAMAGES), &small);
    card_put(STATE "/play-extra", other, small);
    free(other);
    static const char *const verbs[] = { "report", "history day", "history week", "history month", "year 2026", "left" };
    later = look(verbs[chance(2) ? 5 : chance(5)], &status);
    if (status != 0 && status != TIME_UP)
        bad("exit %d later", status);
    free(later);
    later = look("report", &status);
    if (status || !later || strcmp(first, later))
        bad("a later report is another one");
    free(later);
out:
    free(first);
    free(bytes);
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
