/* Radio's screen, on the app kit (apps/radio/README.md).
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "../kit/bird-kit-layout.h"
#include "bird-read.h"
#include "../../tools/phone/bird-wifi-ask.h"
#include "radio.h"
#include "player-start.h"
#include "../../tools/system/bird-music.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/timerfd.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define MAX_STATIONS 200
#define MAX_CHOICES 300
#define FRESH_SECONDS 86400

enum { W_PLAYER, W_TIMER, W_FETCH, W_WIFI, W_CLICK, WATCHED };
enum net { NET_JOINING, NET_UP, NET_NONE_SAVED, NET_FAILED, NET_NO_WIFI, NET_OFF, NET_LOST };

static struct radio_player player;
static bool player_failed;
static struct pollfd watched[WATCHED];
static enum net net = NET_JOINING;
static bool covered;              /* a finished screen of the kit is up */
static const char *note;          /* one line until the next button */

static char home[512], favorites[600], curl[256];

/* The one download in flight. */
static struct {
    pid_t pid;
    char path[700], query[512];
    int server, servers;
    char host[8][64];
    bool failed;
} fetch;

static struct {
    pid_t pid;
    int in, out;
    char line[128];
    size_t size;
} wifi = { .in = -1, .out = -1 };

static pid_t lookup;

static pid_t click;
static char click_path[600];

static struct station stations[MAX_STATIONS];
static struct choice choices[MAX_CHOICES];
static int count;
static struct station current;    /* what was played last */

static int minutes;               /* the sleep timer, 0 is off */

/* ---- Status ---- */

static void status(void)
{
    char line[320];
    const char *what = current.name;
    if (note)
        snprintf(line, sizeof(line), "%s", note);
    else if (player.state == RADIO_STOPPED)
        snprintf(line, sizeof(line), "%s",
                 net == NET_JOINING ? "Joining Wi-Fi..." :
                 net == NET_NONE_SAVED ? "Set up Wi-Fi in Settings > Network > Wi-Fi" :
                 net == NET_FAILED ? "Couldn't join Wi-Fi" :
                 net == NET_LOST ? "NO WI-FI" :
                 net == NET_NO_WIFI ? "This system has no Wi-Fi" : net == NET_OFF ? "Wi-Fi is off" :
                 player_failed ? "Couldn't open it." : "");
    else if (player.state == RADIO_PLAYING)
        snprintf(line, sizeof(line), "%s%s%s", what, *player.title ? " - " : "", player.title);
    else if (player.state != RADIO_PAUSED && player.untrusted)
        snprintf(line, sizeof(line), "%s: %s", what,
                 player.untrusted == 2 ? "certificate out of date, check the date" : "certificate isn't valid");
    else
        snprintf(line, sizeof(line), "%s: %s", what,
                 player.state == RADIO_PAUSED ? "stopped, X to play" :
                 net == NET_JOINING ? "joining Wi-Fi..." :
                 player.state == RADIO_CONNECTING ? "connecting..." : "reconnecting...");
#if KIT_NARROW
    kit_status_margin(line, 12);
#else
    kit_status(line);
#endif
}

static void rearm(void)
{
    int left = radio_player_timeout(&player);
    struct itimerspec t = { 0 };
    if (left >= 0) {
        if (!left)
            left = 1;
        t.it_value.tv_sec = left / 1000;
        t.it_value.tv_nsec = (long)(left % 1000) * 1000000;
    }
    timerfd_settime(watched[W_TIMER].fd, 0, &t, NULL);
    watched[W_PLAYER].fd = radio_player_fd(&player);
}

/* ---- Downloads ---- */

/* A name lookup can take seconds on a poor network, so the screen never does
 * one: it uses the servers found last time, and a child finds them anew. */
static void servers(void)
{
    static const char *const fixed[] = { "de1.api.radio-browser.info", "fi1.api.radio-browser.info" };
    char path[600], line[64];
    snprintf(path, sizeof(path), "%s/servers", home);
    FILE *f = bird_read(path);
    fetch.servers = 0;
    while (f && fetch.servers < 6 && fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\n")] = 0;
        if (*line && !strchr(line, '/'))
            snprintf(fetch.host[fetch.servers++], sizeof(fetch.host[0]), "%s", line);
    }
    if (f)
        fclose(f);
    for (int i = 0; i < 2; i++)
        snprintf(fetch.host[fetch.servers++], sizeof(fetch.host[0]), "%s", fixed[i]);
    if (!lookup && !getenv("BIRD_RADIO_CURL") && !(lookup = fork())) {
        char found[8][64];
        int n = radio_servers(found, 8);
        f = fopen(path, "we");
        for (int i = 0; f && i < n; i++)
            fprintf(f, "%s\n", found[i]);
        _exit(f && !fclose(f) ? 0 : 1);
    }
}

static void fetch_stop(void)
{
    if (fetch.pid > 0) {
        bool finished;
        kill(fetch.pid, SIGKILL);
        radio_fetch_done(fetch.pid, fetch.path, true, &finished);
        fetch.pid = 0;
    }
    if (watched[W_FETCH].fd >= 0)
        close(watched[W_FETCH].fd);
    watched[W_FETCH].fd = -1;
}

static void fetch_try(void)
{
    char url[700];
    snprintf(url, sizeof(url), "https://%s%s", fetch.host[fetch.server], fetch.query);
    fetch.pid = radio_fetch_start(curl, url, fetch.path);
    watched[W_FETCH].fd = fetch.pid > 0 ? player_pidfd(fetch.pid) : -1;
    fetch.failed = watched[W_FETCH].fd < 0;
    if (fetch.failed) {
        /* No one can tell the list that the download ended. */
        fetch_stop();
        kit_post();
    }
}

static void fetch_begin(const char *query, const char *path)
{
    static bool prepared;
    fetch_stop();
    if (!prepared) {
        char cache[600];
        snprintf(cache, sizeof(cache), "%s/cache", home);
        if (mkdir(cache, 0700) && errno != EEXIST) {
            fetch.failed = true;
            return;
        }
        prepared = true;
    }
    snprintf(fetch.query, sizeof(fetch.query), "%s", query);
    snprintf(fetch.path, sizeof(fetch.path), "%s", path);
    fetch.server = 0;
    fetch.failed = false;
    /* Names are looked up only once the network is there. */
    if (net != NET_JOINING) {
        if (!fetch.servers)
            servers();
        fetch_try();
    }
}

static void fetch_ready(void)
{
    bool finished;
    if (fetch.pid <= 0)
        return;
    bool ok = radio_fetch_done(fetch.pid, fetch.path, false, &finished);
    if (!finished)
        return;
    fetch.pid = 0;
    close(watched[W_FETCH].fd);
    watched[W_FETCH].fd = -1;
    if (!ok && ++fetch.server < fetch.servers && fetch.server < 3) {
        fetch_try();
        return;
    }
    fetch.failed = !ok;
    kit_post();
}

static void click_end(bool stop)
{
    if (click > 0) {
        bool finished;
        if (stop)
            kill(click, SIGKILL);
        radio_fetch_done(click, click_path, true, &finished);
        click = 0;
    }
    if (watched[W_CLICK].fd >= 0)
        close(watched[W_CLICK].fd);
    watched[W_CLICK].fd = -1;
}

/* The directory counts plays to rank stations. It gets the station's id. */
static void count_click(const struct station *s)
{
    if (!*s->uuid || click > 0 || !fetch.servers || strchr(s->uuid, '/') || strchr(s->uuid, '?'))
        return;
    char url[700];
    snprintf(url, sizeof(url), "https://%s/csv/url/%s", fetch.host[fetch.server < fetch.servers ? fetch.server : 0],
             s->uuid);
    click = radio_fetch_start(curl, url, click_path);
    watched[W_CLICK].fd = click > 0 ? player_pidfd(click) : -1;
    if (watched[W_CLICK].fd < 0)
        click_end(true);
}

/* ---- Wi-Fi: bird-phone holds it on while its input stays open ---- */

static bool wifi_begin(void)
{
    int in[2], out[2];
    if (pipe2(in, O_CLOEXEC))
        return false;
    if (pipe2(out, O_CLOEXEC)) {
        close(in[0]);
        close(in[1]);
        return false;
    }
    wifi.pid = fork();
    if (!wifi.pid) {
        dup2(in[0], 0);
        dup2(out[1], 1);
        execlp("bird-phone", "bird-phone", "online", (char *)NULL);
        _exit(127);
    }
    close(in[0]);
    close(out[1]);
    if (wifi.pid < 0) {
        close(in[1]);
        close(out[0]);
        return false;
    }
    wifi.in = in[1];
    wifi.out = out[0];
    watched[W_WIFI].fd = wifi.out;
    return true;
}

static void network_is(enum net now)
{
    net = now;
    if (net == NET_UP) {
        radio_retry_now(&player);
        if (*fetch.query && fetch.pid <= 0) {
            if (!fetch.servers)
                servers();
            fetch.server = 0;
            fetch_try();
        }
    } else if (*fetch.query && fetch.pid <= 0) {
        fetch.failed = true;
        kit_post();
    }
}

static void wifi_ready(void)
{
    char reply[128];
    ssize_t n = read(wifi.out, reply, sizeof(reply));
    if (n > 0) {
        /* bird-phone already tells us when its address goes away, then
         * sends ready again. Keep complete lines even if reads split them. */
        for (ssize_t i = 0; i < n; i++) {
            if (reply[i] != '\n') {
                if (wifi.size < sizeof(wifi.line))
                    wifi.line[wifi.size++] = reply[i];
                continue;
            }
            if (wifi.size >= 6 && !memcmp(wifi.line, "ready ", 6))
                network_is(NET_UP);
            else if (wifi.size == 4 && !memcmp(wifi.line, "lost", 4))
                network_is(NET_LOST);
            wifi.size = 0;
        }
        return;
    }
    /* It left. A birdOS without bird-phone may still be on a network. */
    int code = 0, st;
    if (waitpid(wifi.pid, &st, 0) == wifi.pid && WIFEXITED(st))
        code = WEXITSTATUS(st);
    wifi.pid = 0;
    watched[W_WIFI].fd = -1;
    close(wifi.out);
    wifi.out = -1;
    network_is(code == 69 ? NET_NO_WIFI : code == 77 ? NET_OFF : code == 75 ? NET_FAILED : code == 78 ? NET_NONE_SAVED : NET_UP);
}

/* ---- The kit's one wait serves all of these ---- */

static void ready(void *data)
{
    (void)data;
    enum net network_was = net;
    enum radio_state state_was = player.state;
    if (watched[W_TIMER].revents) {
        uint64_t ticks;
        (void)!read(watched[W_TIMER].fd, &ticks, sizeof(ticks));
    }
    if (watched[W_WIFI].revents)
        wifi_ready();
    if (watched[W_FETCH].revents)
        fetch_ready();
    if (watched[W_CLICK].revents)
        click_end(false);
    bool changed = radio_player_step(&player);
    rearm();
    /* A command acknowledgment or a download can wake us without changing
     * the status line. A new list still draws its own line. */
    if (!covered && (changed || network_was != net || state_was != player.state))
        status();
}

/* ---- Playing ---- */

static void last_path(char *out, size_t size)
{
    snprintf(out, size, "%s/last.m3u", home);
}

static void play(const struct station *s)
{
    char path[600];
    if (s != &current)
        current = *s;
    note = NULL;
    player_failed = false;
    if (!radio_play(&player, current.url))
        note = "This station isn't working";
    else {
        radio_sleep_after(&player, minutes);
        if (net == NET_UP)
            count_click(&current);
        last_path(path, sizeof(path));
        radio_station_write(path, &current);
    }
    rearm();
    status();
}

static void stop_or_resume(void)
{
    if (player.state == RADIO_STOPPED) {
        if (*current.url)
            play(&current);
    } else
        radio_pause(&player, player.state != RADIO_PAUSED);
    rearm();
    status();
}

/* ---- Stations ---- */

static const char *station_label(void *data, int row)
{
    (void)data;
    return stations[row].name;
}

static const char *station_value(void *data, int row)
{
    (void)data;
    return radio_is_favorite(favorites, &stations[row]) ? "*" : NULL;
}

static size_t slurp(const char *path, char *buf, size_t size)
{
    FILE *f = bird_read(path);
    if (!f)
        return 0;
    size_t n = fread(buf, 1, size, f);
    fclose(f);
    return n;
}

static int by_name(const void *a, const void *b)
{
    return strcasecmp(((const struct station *)a)->name, ((const struct station *)b)->name);
}

static int read_favorites(void)
{
    DIR *d = opendir(favorites);
    int n = 0;
    struct dirent *e;
    while (d && n < MAX_STATIONS && (e = readdir(d))) {
        size_t len = strlen(e->d_name);
        char path[900];
        if (e->d_name[0] == '.' || len < 5 || strcasecmp(e->d_name + len - 4, ".m3u"))
            continue;
        snprintf(path, sizeof(path), "%s/%s", favorites, e->d_name);
        if (radio_station_read(path, &stations[n]))
            n++;
    }
    if (d)
        closedir(d);
    qsort(stations, (size_t)n, sizeof(*stations), by_name);
    return n;
}

/* A list from the card at once, and from the directory when it is old or
 * missing. parse fills stations or choices from csv. */
struct source {
    enum radio_query q;
    const char *arg;
    char path[700];
};

static int parse(const struct source *src)
{
    /* A refresh replaces the file by name. The rows keep their own text, so
     * the original is needed only until the last field has been copied. */
    int fd = open(src->path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return 0;
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0) {
        close(fd);
        return 0;
    }
    size_t len = st.st_size > 4000000 ? 4000000 : (size_t)st.st_size;
    void *csv = mmap(NULL, len, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (csv == MAP_FAILED)
        return 0;
    int rows = src->q <= RADIO_STYLES ? radio_parse_choices(src->q, csv, len, choices, MAX_CHOICES)
                                      : radio_parse_stations(csv, len, stations, MAX_STATIONS);
    munmap(csv, len);
    return rows;
}

static void source(struct source *src, enum radio_query q, const char *arg)
{
    static const char *const names[] = { "countries", "styles", "country", "style", "search" };
    char safe[80] = "";
    src->q = q;
    src->arg = arg;
    if (arg && q != RADIO_BY_NAME && !radio_file_name(arg, safe, sizeof(safe)))
        snprintf(safe, sizeof(safe), "other.m3u");
    if (*safe)
        safe[strlen(safe) - 4] = 0; /* a file-safe name, without its ".m3u" */
    snprintf(src->path, sizeof(src->path), "%s/cache/%s-%s.csv", home, names[q], safe);
}

static int load(const struct source *src)
{
    char query[512];
    struct stat st;
    bool have = !stat(src->path, &st) && src->q != RADIO_BY_NAME;
    int n = have ? parse(src) : 0;
    fetch.query[0] = 0;
    fetch_stop();
    if ((!n || time(NULL) - st.st_mtime > FRESH_SECONDS) && radio_query_path(src->q, src->arg, query, sizeof(query))) {
        if (!have)
            unlink(src->path);
        fetch_begin(query, src->path);
    }
    return n;
}

static void left_list(void)
{
    fetch.query[0] = 0;
    fetch_stop();
}

static const char *empty_text(void)
{
    if (net == NET_NONE_SAVED)
        return "Set up Wi-Fi in Settings > Network > Wi-Fi";
    if (net == NET_NO_WIFI)
        return "This system has no Wi-Fi";
    if (net == NET_OFF)
        return "Wi-Fi is off";
    if (net == NET_FAILED)
        return "Couldn't join Wi-Fi";
    if (net == NET_LOST)
        return "NO WI-FI";
    return fetch.failed ? "Couldn't load. Press A to try again" : "Loading...";
}

/* A failed join or Wi-Fi turned off needs its own explanation, not a
 * directory error. Both lines are existing translated kit texts. */
static void empty_draw(void)
{
    if (net == NET_FAILED || net == NET_OFF || net == NET_LOST) {
        kit_text_center(208, 2, KIT_QUIET, empty_text());
        kit_text_center(234, 2, KIT_QUIET, "Set up Wi-Fi in Settings > Network > Wi-Fi");
    } else
        kit_text_center(220, 2, KIT_QUIET, empty_text());
}

static void station_footer(void)
{
    status();
    kit_help("A PLAY   X STOP   Y FAVORITE   L1 R1 NEXT   B BACK");
}

/* One station list. src is NULL for the favorites. */
static bool station_list(const char *title, const struct source *src)
{
    struct kit_list list = { .label = station_label, .value = station_value };
    count = src ? load(src) : read_favorites();
    bool redraw = true;
    for (;;) {
        if (redraw) {
            kit_page(title);
            list.count = count;
            if (list.selected >= count)
                list.selected = count ? count - 1 : 0;
            if (count)
                kit_list_draw(&list);
            else if (src)
                empty_draw();
            else
                kit_text_center(220, 2, KIT_QUIET, "Press Y on a station to add it to Favorites");
            station_footer();
            redraw = false;
        }
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            return false;
        if (e.type == KIT_POSTED) {
            /* New rows arrived. Keep the highlight on its station. */
            char url[sizeof(current.url)] = "";
            if (count)
                snprintf(url, sizeof(url), "%s", stations[list.selected].url);
            if (src && !fetch.failed) {
                count = parse(src);
                for (int i = 0; i < count; i++)
                    if (!strcmp(stations[i].url, url))
                        list.selected = i;
                if (!count) {
                    kit_message(title, "No stations found");
                    break;
                }
            }
            redraw = true;
            continue;
        }
        if (e.type == KIT_PRESS && e.code == KIT_B)
            break;
        note = NULL;
        if (kit_list_event(&list, e))
            continue;
        if (e.type != KIT_PRESS)
            continue;
        if (!count) {
            if (e.code == KIT_A && src && fetch.failed) {
                load(src);
                redraw = true;
            }
            continue;
        }
        if (e.code == KIT_A)
            play(&stations[list.selected]);
        else if (e.code == KIT_X)
            stop_or_resume();
        else if (e.code == KIT_Y) {
            bool keep = !radio_is_favorite(favorites, &stations[list.selected]);
            if (!radio_favorite(favorites, &stations[list.selected], keep))
                note = "Couldn't save the favorite";
            kit_list_row(&list, list.selected);
            status();
        } else if (e.code == KIT_L1 || e.code == KIT_R1) {
            int old = list.selected;
            list.selected = (list.selected + (e.code == KIT_R1 ? 1 : count - 1)) % count;
            kit_list_row(&list, old);
            kit_list_draw(&list);
            play(&stations[list.selected]);
        }
    }
    left_list();
    return true;
}

static const char *choice_label(void *data, int row)
{
    (void)data;
    return choices[row].name;
}

static void choice_picture(const char *title, struct kit_list *list)
{
    kit_page(title);
    list->count = count;
    if (count)
        kit_list_draw(list);
    else
        empty_draw();
    status();
    kit_help("A OPEN   L1 R1 NEXT LETTER   X STOP   B BACK");
}

static bool choice_list(const char *title, enum radio_query q, const char *last_file)
{
    struct source src;
    struct kit_list list = { .label = choice_label };
    char last[64] = "", path[600];
    snprintf(path, sizeof(path), "%s/%s", home, last_file);
    size_t n = slurp(path, last, sizeof(last) - 1);
    last[n] = 0;
    source(&src, q, NULL);
    count = load(&src);
    bool redraw = true, placed = false;
    for (;;) {
        if (redraw) {
            /* Where you were last time is where you start. */
            for (int i = 0; !placed && i < count; i++)
                if (!strcmp(choices[i].key, last)) {
                    list.selected = i;
                    placed = true;
                }
            choice_picture(title, &list);
            redraw = false;
        }
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            return false;
        if (e.type == KIT_POSTED) {
            if (!fetch.failed) {
                count = parse(&src);
                if (!count)
                    fetch.failed = true;
            }
            redraw = true;
            continue;
        }
        if (e.type == KIT_PRESS && e.code == KIT_B)
            break;
        note = NULL;
        if (kit_list_event(&list, e) || e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_X)
            stop_or_resume();
        else if ((e.code == KIT_L1 || e.code == KIT_R1) && count) {
            /* 234 countries, ordered by size: jump to the next by first letter. */
            char letter = choices[list.selected].name[0];
            int step = e.code == KIT_R1 ? 1 : count - 1, i = list.selected;
            char next = 0;
            for (int l = 1; l <= 26 && !next; l++) {
                char want = (char)('A' + (letter - 'A' + (e.code == KIT_R1 ? l : 26 - l) + 26) % 26);
                for (i = (list.selected + step) % count; i != list.selected; i = (i + 1) % count)
                    if (choices[i].name[0] == want) {
                        next = want;
                        break;
                    }
            }
            if (next) {
                list.selected = i;
                kit_list_draw(&list);
            }
        } else if (e.code == KIT_A && count) {
            struct choice chosen = choices[list.selected];
            struct source in;
            FILE *f = fopen(path, "we");
            if (f) {
                fputs(chosen.key, f);
                fclose(f);
            }
            snprintf(last, sizeof(last), "%s", chosen.key);
            left_list();
            source(&in, q == RADIO_COUNTRIES ? RADIO_BY_COUNTRY : RADIO_BY_STYLE, chosen.key);
            char heading[80];
            snprintf(heading, sizeof(heading), "RADIO / %s", chosen.name);
            if (!station_list(heading, &in))
                return false;
            count = load(&src);
            redraw = true;
        } else if (e.code == KIT_A && fetch.failed) {
            count = load(&src);
            redraw = true;
        }
    }
    left_list();
    return true;
}

/* ---- Home ---- */

enum row { R_LAST, R_FAVORITES, R_COUNTRY, R_STYLE, R_SEARCH, R_SLEEP };

static int first_row(void)
{
    return *current.url ? R_LAST : R_FAVORITES;
}

static const char *home_label(void *data, int row)
{
    static const char *const names[] = { NULL, "FAVORITES", "COUNTRY", "GENRE", "SEARCH BY NAME", "SLEEP TIMER" };
    (void)data;
    row += first_row();
    return row == R_LAST ? current.name : names[row];
}

static const char *home_value(void *data, int row)
{
    static char text[16];
    (void)data;
    row += first_row();
    if (row == R_SLEEP) {
        if (!minutes)
            return "OFF";
        snprintf(text, sizeof(text), kit_word("%d MIN"), minutes);
        return text;
    }
    return row == R_LAST ? "LAST" : NULL;
}

/* Settings > Screen & sound > KEEP PLAYING, off: the radio is as it was without it. */
/* LID AUDIO off: the station pauses with the lid like anything else. */
static bool lid_off(void)
{
    const char *path = getenv("BIRD_RADIO_LID_SETTING");
    FILE *f = bird_read(path ? path : "/storage/bird-data/Bird/state/lid-sound");
    char text[8] = "";
    if (!f)
        return false;
    if (!fgets(text, sizeof(text), f))
        text[0] = 0;
    fclose(f);
    return !strncmp(text, "off", 3);
}

static bool keep_off(void)
{
    const char *path = getenv("BIRD_RADIO_SETTING");
    FILE *f = bird_read(path ? path : "/storage/bird-data/Bird/state/keep-playing");
    char word[8] = "";
    if (!f)
        return false;
    bool off = fgets(word, sizeof(word), f) && !strncmp(word, "off", 3);
    fclose(f);
    return off;
}

static void home_picture(struct kit_list *list)
{
    kit_page("LISTEN / RADIO");
    list->count = R_SLEEP + 1 - first_row();
    kit_list_draw(list);
    status();
    kit_help(player.keeper ? "A OPEN   X STOP   B EXIT, KEEPS PLAYING" : "A OPEN   X STOP   B EXIT");
}

int main(int argc, char **argv)
{
    const char *h = getenv("BIRD_HOME");
    char path[600];
    snprintf(home, sizeof(home), "%s", h ? h : ".");
    const char *keeper = getenv("BIRD_RADIO_KEEPER");
    keeper = keeper ? keeper : "/usr/bin/bird-music";
    if (access(keeper, X_OK) || keep_off())
        keeper = NULL;
    /* A station file opened from the menu arrives as a full path (docs/APPS.md, "opens"). */
    bool requested = argc > 1 && argv[1][0] == '/';
    bool autoplay = requested && radio_station_read(argv[1], &current);
    if (!autoplay) {
        if (requested)
            note = "This station isn't working";
        last_path(path, sizeof(path));
        if (!radio_station_read(path, &current))
            memset(&current, 0, sizeof(current));
    }

    if (!kit_open(0))
        return 1;
    wifi_ask_on("LISTEN / RADIO");

    struct kit_list list = { .label = home_label, .value = home_value };
    player.keeper = keeper;
    home_picture(&list);
    /* Only the last station and the exit hint are needed for this picture. */
    kit_show();
    for (int i = 0; i < WATCHED; i++)
        watched[i] = (struct pollfd){ .fd = -1, .events = POLLIN };
    watched[W_TIMER].fd = timerfd_create(CLOCK_BOOTTIME, TFD_NONBLOCK | TFD_CLOEXEC);
    if (watched[W_TIMER].fd < 0) {
        kit_message("LISTEN / RADIO", "Couldn't open it.");
        kit_close();
        return 1;
    }
    kit_watch(watched, WATCHED, ready, NULL);
    if (!wifi_begin()) {
        net = NET_FAILED;
        status();
    }
    static char ipc[300], lease[300];
    const char *media = getenv("BIRD_MEDIA"), *run = getenv("BIRD_RADIO_RUN");
    if (!run)
        run = "/run/bird";
    snprintf(favorites, sizeof(favorites), "%s/LISTEN/Radio", media ? media : "/storage/media");
    snprintf(curl, sizeof(curl), "%s", getenv("BIRD_RADIO_CURL") ? getenv("BIRD_RADIO_CURL") : "/usr/bin/curl");
    snprintf(click_path, sizeof(click_path), "%s/cache/click", home);
    snprintf(ipc, sizeof(ipc), "%s/radio.ipc", run);
    snprintf(lease, sizeof(lease), "%s/stay-awake", run);
    radio_player_init(&player, getenv("BIRD_RADIO_MPV") ? getenv("BIRD_RADIO_MPV") : "/usr/bin/mpv", ipc,
                      lid_off() ? NULL : lease);
    player.keeper = keeper;
    if (player.keeper && !autoplay)
        radio_rejoin(&player, current.url, BIRD_MUSIC_NOW);
    enum radio_state found = player.state;
    radio_warm(&player);
    if (keeper && !player.keeper)
        kit_help("A OPEN   X STOP   B EXIT");
    player_failed = radio_player_fd(&player) < 0;
    if (player_failed)
        status();
    if (found == RADIO_PLAYING) {
        /* radio_play would open the stream again: it never stopped. */
        radio_keep(&player);
    }
    rearm();
    if (autoplay)
        play(&current);

    bool goes_on = false;
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        /* B leaves it playing. Select + Start, or a power off, ends it. */
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B)) {
            goes_on = e.type == KIT_PRESS;
            break;
        }
        if (e.type == KIT_POSTED)
            continue;
        note = NULL;
        if (kit_list_event(&list, e) || e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_X) {
            stop_or_resume();
            continue;
        }
        if (e.code != KIT_A)
            continue;
        bool stay = true;
        int above = first_row();
        switch (list.selected + first_row()) {
        case R_LAST:
            play(&current);
            continue;
        case R_FAVORITES:
            stay = station_list("RADIO / FAVORITES", NULL);
            break;
        case R_COUNTRY:
            stay = choice_list("RADIO / COUNTRY", RADIO_COUNTRIES, "country");
            break;
        case R_STYLE:
            stay = choice_list("RADIO / GENRE", RADIO_STYLES, "style");
            break;
        case R_SEARCH: {
            static char name[64];
            covered = true;
            bool typed = kit_ask("SEARCH BY NAME", "Part of the station's name", name, sizeof(name), 0);
            covered = false;
            if (typed && *name) {
                struct source src;
                source(&src, RADIO_BY_NAME, name);
                stay = station_list("RADIO / SEARCH", &src);
            }
            break;
        }
        case R_SLEEP: {
            static const int steps[] = { 0, 15, 30, 60, 90 };
            int i = 0;
            while (i < 4 && steps[i] != minutes)
                i++;
            minutes = steps[(i + 1) % 5];
            radio_sleep_after(&player, player.state == RADIO_STOPPED ? 0 : minutes);
            rearm();
            kit_list_row(&list, list.selected);
            continue;
        }
        }
        if (!stay)
            break;
        /* The first station adds a row above: keep the highlight on its row. */
        list.selected += above - first_row();
        home_picture(&list);
    }
    fetch.query[0] = 0;
    fetch_stop();
    if (!goes_on || !radio_leave(&player, current.name)) {
        if (player.keeper)
            bird_music_tell("stop");
        radio_stop(&player);
    }
    click_end(true);
    if (lookup > 0) {
        kill(lookup, SIGKILL);
        waitpid(lookup, NULL, 0);
    }
    /* Closing its input is how bird-phone is told to turn Wi-Fi off. */
    if (wifi.in >= 0)
        close(wifi.in);
    if (wifi.pid > 0)
        waitpid(wifi.pid, NULL, 0);
    kit_close();
    return 0;
}
