/* The radio without a screen, for tests on a computer and in the emulator.
 *   bird-radio play STATION.m3u|URL [seconds]
 *   bird-radio query countries|styles|country|style|name [ARG]
 *   bird-radio parse stations|countries|styles FILE
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "radio.h"

#include <poll.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static const char *env(const char *name, const char *fallback)
{
    const char *v = getenv(name);
    return v ? v : fallback;
}

static double seconds(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}

static int play(const char *what, double limit)
{
    static const char *const names[] = { "stopped", "connecting", "playing", "reconnecting", "paused" };
    struct station s = { 0 };
    struct radio_player p;
    if (!strncmp(what, "http", 4))
        snprintf(s.url, sizeof(s.url), "%s", what);
    else if (!radio_station_read(what, &s))
        return 1;
    radio_player_init(&p, env("BIRD_RADIO_MPV", "/usr/bin/mpv"),
                      env("BIRD_RADIO_IPC", "/run/bird/radio.ipc"),
                      env("BIRD_RADIO_LEASE", "/run/bird/stay-awake"));
    double start = seconds();
    if (!radio_play(&p, s.url))
        return 1;
    printf("0.00 %s\n", names[p.state]);
    fflush(stdout);
    while (p.state != RADIO_STOPPED && seconds() - start < limit) {
        struct pollfd w = { radio_player_fd(&p), POLLIN, 0 };
        int due = radio_player_timeout(&p);
        int left = (int)((limit - (seconds() - start)) * 1000) + 1;
        poll(&w, 1, due < 0 || due > left ? left : due);
        if (radio_player_step(&p)) {
            printf("%.2f %s %s\n", seconds() - start, names[p.state], p.title);
            fflush(stdout);
        }
    }
    radio_stop(&p);
    return 0;
}

static bool query_kind(const char *word, enum radio_query *q)
{
    static const char *const words[] = { "countries", "styles", "country", "style", "name" };
    for (int i = 0; i < 5; i++)
        if (!strcmp(word, words[i])) {
            *q = (enum radio_query)i;
            return true;
        }
    return false;
}

int main(int argc, char **argv)
{
    enum radio_query q;
    if (argc >= 3 && !strcmp(argv[1], "play"))
        return play(argv[2], argc > 3 ? atof(argv[3]) : 1e9);
    if (argc >= 3 && !strcmp(argv[1], "query") && query_kind(argv[2], &q)) {
        char path[512];
        if (!radio_query_path(q, argc > 3 ? argv[3] : NULL, path, sizeof(path)))
            return 1;
        puts(path);
        return 0;
    }
    if (argc == 4 && !strcmp(argv[1], "parse")) {
        static char csv[4000000];
        static struct station stations[200];
        static struct choice choices[300];
        FILE *f = fopen(argv[3], "re");
        if (!f)
            return 1;
        size_t len = fread(csv, 1, sizeof(csv), f);
        fclose(f);
        if (!strcmp(argv[2], "stations")) {
            int n = radio_parse_stations(csv, len, stations, 200);
            for (int i = 0; i < n; i++)
                printf("%s|%s|%s|%s|%s|%d\n", stations[i].name, stations[i].url, stations[i].country,
                       stations[i].tags, stations[i].codec, stations[i].bitrate);
        } else {
            q = !strcmp(argv[2], "countries") ? RADIO_COUNTRIES : RADIO_STYLES;
            int n = radio_parse_choices(q, csv, len, choices, 300);
            for (int i = 0; i < n; i++)
                printf("%s|%s|%d\n", choices[i].name, choices[i].key, choices[i].stations);
        }
        return 0;
    }
    if (argc == 4 && (!strcmp(argv[1], "favorite") || !strcmp(argv[1], "unfavorite"))) {
        struct station s;
        if (!radio_station_read(argv[3], &s))
            return 1;
        return !radio_favorite(argv[2], &s, argv[1][0] == 'f');
    }
    fprintf(stderr, "usage: bird-radio play|query|parse|favorite|unfavorite ...\n");
    return 2;
}
