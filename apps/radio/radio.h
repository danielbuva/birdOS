/* Internet radio for birdOS: station data and player. SPDX-License-Identifier: GPL-2.0-or-later
 * No drawing here: a screen calls these and waits on radio_player_fd(). */
#ifndef BIRD_RADIO_H
#define BIRD_RADIO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <sys/types.h>

struct station {
    char uuid[40];
    char name[96];
    char url[768];
    char country[4];
    char tags[64];
    char codec[8];
    int bitrate;
};

/* A country or a style: what to show and what to ask for. */
struct choice {
    char name[64];
    char key[64];
    int stations;
};

enum radio_query { RADIO_COUNTRIES, RADIO_STYLES, RADIO_BY_COUNTRY, RADIO_BY_STYLE, RADIO_BY_NAME };

/* Path and query of a directory request, without a server. */
bool radio_query_path(enum radio_query q, const char *arg, char *out, size_t size);
/* Both read the directory's CSV and return how many rows fit. */
int radio_parse_stations(const char *csv, size_t len, struct station *out, int max);
int radio_parse_choices(enum radio_query q, const char *csv, size_t len, struct choice *out, int max);

/* A station file is a one-entry M3U playlist, so any player and the menu's
 * Listen list can open it. */
bool radio_file_name(const char *station, char *out, size_t size);
bool radio_station_write(const char *path, const struct station *s);
bool radio_station_read(const char *path, struct station *s);
/* A favorite is its station file in dir. Returns false if nothing changed. */
bool radio_favorite(const char *dir, const struct station *s, bool keep);
bool radio_is_favorite(const char *dir, const struct station *s);

/* Downloads url into path (temporary name, then rename) with curl.
 * radio_fetch_start returns the child; reap it with radio_fetch_done. */
pid_t radio_fetch_start(const char *curl, const char *url, const char *path);
bool radio_fetch_done(pid_t pid, const char *path, bool block, bool *finished);
/* Directory servers from DNS, in random order, then the fixed fallbacks. */
int radio_servers(char out[][64], int max);

enum radio_state { RADIO_STOPPED, RADIO_CONNECTING, RADIO_PLAYING, RADIO_RECONNECTING, RADIO_PAUSED };

struct radio_player {
    enum radio_state state;
    char title[160];          /* what the station says is playing */
    char url[2048];           /* a TV list's addresses carry long tokens */
    pid_t pid;
    int fd;                   /* mpv's JSON IPC */
    int lease;                /* held while sound should outlast a closed lid */
    int attempt;              /* reconnects since sound was last heard */
    long retry_at, stall_at, sleep_at; /* CLOCK_MONOTONIC ms, 0 is unset */
    const char *mpv, *ipc, *lease_path;
    char line[4096];
    size_t used;
    bool overlong;
    /* For another player on this one (apps/tv). All unset for the radio. */
    const char *const *options; /* mpv's options instead of the radio's, NULL-ended */
    const char *before;         /* IPC lines sent ahead of each load */
    long stall_ms;              /* no picture or sound this long: open again. 0 is 6 s */
    bool shared_lease;          /* the lock is shared: stay on, but a lid still sleeps */
    int untrusted;              /* refused for its certificate: 0 no, 1 not valid, 2 out of date */
    bool ends;                  /* this one has an end (a film): don't open it again */
    void (*heard)(struct radio_player *, const char *line); /* every line from mpv */
    const char *keeper;         /* bird-music, when sound may go on after the app */
};

/* A line of mpv's JSON IPC, ended by a newline. */
void radio_send(struct radio_player *p, const char *line);
void radio_player_init(struct radio_player *p, const char *mpv, const char *ipc, const char *lease);
/* Starts mpv on the first call, then only swaps the stream. */
bool radio_play(struct radio_player *p, const char *url);
/* Starts mpv ahead of the first station, so A has nothing left to start. */
void radio_warm(struct radio_player *p);
/* After radio_rejoin and radio_warm: the lock is the app's again. */
void radio_keep(struct radio_player *p);
/* The network just came up: don't sit out the wait. */
void radio_retry_now(struct radio_player *p);
void radio_pause(struct radio_player *p, bool pause);
void radio_sleep_after(struct radio_player *p, int minutes);
void radio_stop(struct radio_player *p);
/* The app ends and the sound goes on, if it is playing. False: it didn't, and
 * the caller stops as ever. */
bool radio_leave(struct radio_player *p, const char *title);
/* The keeper already plays this address: show it as playing. now: its status file. */
void radio_rejoin(struct radio_player *p, const char *url, const char *now);
int radio_player_fd(const struct radio_player *p);
/* How long a poll may wait before radio_player_step is due, -1 for ever. */
int radio_player_timeout(const struct radio_player *p);
/* Call after the fd is readable or the timeout ran out. True if state or title changed. */
bool radio_player_step(struct radio_player *p);

#endif
