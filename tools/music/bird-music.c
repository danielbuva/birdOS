/* The one player that goes on after its app is left (docs/MUSIC.md).
 *
 *   bird-music tell WORDS...   say something to the keeper; "up" and "take"
 *                              start it first, anything else needs it running
 *   bird-music keep [WORDS]    the keeper: a service of bird-init, one mpv
 *   bird-music back SECONDS PAUSED PATH
 *                              what B does on music in the Listen player: the
 *                              song goes on here, and that player is told to quit
 *
 * Nothing of it runs unless something plays. It ends by itself when the music
 * ends, is stopped, or has been paused for half an hour. SIGTERM, which a power
 * off sends, lets mpv save its place first.
 *
 * Messages, one datagram each:
 *   up                        be there, so an app can connect to the player
 *   attach PID APP            APP drives the player; its death ends the sound
 *   leave SLEEP\nURL\nTITLE   that app left and the sound goes on, SLEEP minutes
 *                             at most when it isn't 0
 *   take SECONDS\nPATH        a file the Listen player left, from there on
 *   toggle | next | prev | stop | up-volume | down-volume | games
 *   content game|listen|watch|app ID|off   what the card now shows. An app that
 *                             makes sound takes over, unless it is the one
 *                             whose sound this is
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/pidfd.h>
#include <sys/signalfd.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>

#include "bird-music.h"

#ifndef BIRD_MUSIC_MPV
#define BIRD_MUSIC_MPV "/usr/bin/mpv"
#endif
#ifndef BIRD_MUSIC_PHONE
#define BIRD_MUSIC_PHONE "/usr/bin/bird-phone"
#endif
#ifndef BIRD_MUSIC_SELF
#define BIRD_MUSIC_SELF "/usr/bin/bird-music"
#endif
#ifndef BIRD_MUSIC_SPAWN
#define BIRD_MUSIC_SPAWN "/usr/bin/systemd-run"
#endif
#ifndef BIRD_MUSIC_GAMES
#define BIRD_MUSIC_GAMES "/storage/bird-data/Bird/state/music-in-games"
#endif
#ifndef BIRD_MUSIC_POSITIONS
#define BIRD_MUSIC_POSITIONS "--bird-positions" /* our mpv keeps a book's or a show's place */
#endif
/* KEEP PLAYING (Settings > Screen & sound): the menu writes "off" or removes it. */
#ifndef BIRD_MUSIC_SETTING
#define BIRD_MUSIC_SETTING "/storage/bird-data/Bird/state/keep-playing"
#endif
#ifndef BIRD_MUSIC_LISTEN
#define BIRD_MUSIC_LISTEN "/storage/media/LISTEN/"
#endif
#ifndef BIRD_MUSIC_SCREEN /* the Listen player's socket */
#define BIRD_MUSIC_SCREEN "/tmp/mpvsocket"
#endif
/* LID AUDIO (Settings > Screen & sound): the menu writes "off" or removes it. */
#ifndef BIRD_MUSIC_LID_SETTING
#define BIRD_MUSIC_LID_SETTING "/storage/bird-data/Bird/state/lid-sound"
#endif
#ifndef BIRD_MUSIC_LID /* bird-standby's note that the lid is shut */
#define BIRD_MUSIC_LID "/run/lid-closed.flag"
#endif
#define PAUSED_EXIT_MS (30 * 60000L)
#define STALL_MS 12000L
#define RETRY_MAX_MS 16000L
#define QUIETER 35 /* percent of the music's volume while a game plays */

extern char **environ;

enum games { GAMES_QUIETER, GAMES_KEEP, GAMES_PAUSE };
static const char *const games_name[] = { "quieter", "keep", "pause" };

static struct {
    int sock, mpv, awake, app, phone_in;
    pid_t player, phone;
    enum games games;
    char url[2048], title[200], said[2400], owner[32];
    int volume;          /* the music's own, 0 to 100 */
    bool paused;         /* by the person */
    bool held;           /* by what is on the card: a game, a film */
    bool quiet;          /* turned down for a game */
    bool in_game;
    bool resting;        /* the handheld sleeps */
    bool was_held;       /* and what "held" was before it did */
    bool alone;          /* sounding behind a dark screen */
    bool idle;           /* mpv has nothing loaded */
    bool live;           /* a stream: reopen it when it drops */
    bool ended;          /* mpv has closed a file since it last played one */
    long seek_to;        /* where a taken file goes on from */
    long sleep_at, paused_at, stall_at, retry_at, wait;
    char line[4096];
    size_t used;
} k = { .sock = -1, .mpv = -1, .awake = -1, .app = -1, .phone_in = -1, .volume = 100, .idle = true };

static bool ending;
/* The stop signals are blocked and read from a descriptor, so none is missed
 * before a poll. Children start with none blocked. */
static posix_spawnattr_t child;

static long now_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1000L + t.tv_nsec / 1000000;
}

static bool is_url(const char *s) { return !strncmp(s, "http://", 7) || !strncmp(s, "https://", 8); }

static void send_mpv(const char *text)
{
    size_t n = strlen(text);
    if (k.mpv >= 0 && send(k.mpv, text, n, MSG_NOSIGNAL | MSG_DONTWAIT) != (ssize_t)n)
        ending = 1; /* a stuck player is a lost player */
}

/* A JSON string: what mpv's protocol needs escaped and nothing else. */
static void quote(char *out, size_t size, const char *s)
{
    size_t n = 0;
    for (; *s && n + 8 < size; s++) {
        if (*s == '"' || *s == '\\')
            out[n++] = '\\';
        if ((unsigned char)*s < 0x20)
            n += (size_t)snprintf(out + n, size - n, "\\u%04x", *s);
        else
            out[n++] = *s;
    }
    out[n] = 0;
}

static void set_volume(void)
{
    char cmd[96];
    snprintf(cmd, sizeof(cmd), "{\"command\":[\"set_property\",\"volume\",%d]}\n",
             k.quiet ? k.volume * QUIETER / 100 : k.volume);
    send_mpv(cmd);
}

static bool sounding(void) { return !k.paused && !k.held && !k.idle; }

static bool set_off(const char *path)
{
    char text[8] = "";
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return false;
    ssize_t n = read(fd, text, sizeof(text) - 1);
    close(fd);
    return n >= 3 && !strncmp(text, "off", 3);
}

/* The lock that says: play on behind a closed lid. While an app drives the
 * player the app says that for itself. */
static void keep_awake(void)
{
    bool want = k.app < 0 && sounding() && !set_off(BIRD_MUSIC_LID_SETTING);
    if (!want && k.awake >= 0) {
        close(k.awake);
        k.awake = -1;
    } else if (want && k.awake < 0) {
        int fd = open(BIRD_MUSIC_AWAKE, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
        /* bird-standby looks at the lock by taking it for an instant. */
        for (int i = 0; fd >= 0 && i < 20; i++) {
            if (!flock(fd, LOCK_EX | LOCK_NB)) {
                k.awake = fd;
                return;
            }
            usleep(1000);
        }
        if (fd >= 0)
            close(fd);
    }
}

/* Wi-Fi stays on while a stream plays, and only then: bird-phone holds it while
 * its input is open. */
static void wifi(bool want)
{
    if (!want) {
        if (k.phone_in >= 0)
            close(k.phone_in);
        k.phone_in = -1;
        return;
    }
    if (k.phone_in >= 0 || access(BIRD_MUSIC_PHONE, X_OK))
        return;
    int to[2];
    if (pipe2(to, O_CLOEXEC))
        return;
    posix_spawn_file_actions_t a;
    posix_spawn_file_actions_init(&a);
    posix_spawn_file_actions_adddup2(&a, to[0], 0);
    posix_spawn_file_actions_addopen(&a, 1, "/dev/null", O_WRONLY, 0);
    char *const argv[] = { (char *)BIRD_MUSIC_PHONE, (char *)"online", NULL };
    if (!posix_spawn(&k.phone, argv[0], &a, &child, argv, environ))
        k.phone_in = to[1];
    else
        close(to[1]);
    posix_spawn_file_actions_destroy(&a);
    close(to[0]);
}

/* What the menu and the in-game menu read, written only when it changes: state,
 * name, volume, what happens in games, address or path. */
static void say(void)
{
    char text[sizeof(k.said)];
    if (!k.url[0])
        text[0] = 0;
    else
        /* The name second: the menu reads no further. */
        snprintf(text, sizeof(text), "%s\n%s\n%d\n%s\n%s\n", k.paused || k.held ? "paused" : "playing",
                 k.title, k.volume, games_name[k.games], k.url);
    if (!strcmp(text, k.said))
        return;
    strcpy(k.said, text);
    if (!*text) {
        unlink(BIRD_MUSIC_NOW);
        return;
    }
    int fd = open(BIRD_MUSIC_NOW ".new", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return;
    if (write(fd, text, strlen(text)) == (ssize_t)strlen(text))
        rename(BIRD_MUSIC_NOW ".new", BIRD_MUSIC_NOW);
    close(fd);
}

/* Everything that follows from the state. */
static void settle(void)
{
    keep_awake();
    wifi(k.app < 0 && is_url(k.url) && !k.paused && !k.held);
    if (k.paused || k.held) {
        k.stall_at = k.retry_at = 0;
        if (k.resting)
            k.paused_at = 0; /* a sleep is not a pause */
        else if (!k.paused_at)
            k.paused_at = now_ms();
    } else {
        k.paused_at = 0;
    }
    say();
}

/* A file that goes on from the middle is loaded held, moved there, then let go:
 * not with mpv's "start", which would stop it keeping the file's place. */
static void load(const char *what, long start)
{
    char quoted[2 * sizeof(k.url)], cmd[sizeof(quoted) + 128];
    k.seek_to = start;
    if (start > 0)
        send_mpv("{\"command\":[\"set_property\",\"pause\",true]}\n");
    quote(quoted, sizeof(quoted), what);
    snprintf(cmd, sizeof(cmd), "{\"command\":[\"loadfile\",\"%s\",\"replace\"]}\n", quoted);
    send_mpv(cmd);
    k.idle = false;
}

static int by_name(const void *a, const void *b) { return strcmp(*(char *const *)a, *(char *const *)b); }

static bool is_audio(const char *name)
{
    static const char *const ends[] = { ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".m4b", ".aac", ".wav", ".wma" };
    const char *dot = strrchr(name, '.');
    for (size_t i = 0; dot && i < sizeof(ends) / sizeof(*ends); i++)
        if (!strcasecmp(dot, ends[i]))
            return true;
    return false;
}

/* The songs after this one in its folder, so Next has somewhere to go. */
static void append_folder(const char *path)
{
    char folder[1024], quoted[2200], cmd[2300], *names[512];
    const char *slash = strrchr(path, '/');
    if (!slash || (size_t)(slash - path) >= sizeof(folder))
        return;
    snprintf(folder, sizeof(folder), "%.*s", (int)(slash - path), path);
    DIR *d = opendir(folder);
    if (!d)
        return;
    size_t n = 0;
    struct dirent *e;
    while (n < 512 && (e = readdir(d)))
        if (e->d_name[0] != '.' && is_audio(e->d_name) && (names[n] = strdup(e->d_name)))
            n++;
    closedir(d);
    qsort(names, n, sizeof(*names), by_name);
    for (size_t i = 0; i < n; i++) {
        if (strcmp(names[i], slash + 1) > 0) {
            char full[1600];
            snprintf(full, sizeof(full), "%s/%s", folder, names[i]);
            quote(quoted, sizeof(quoted), full);
            snprintf(cmd, sizeof(cmd), "{\"command\":[\"loadfile\",\"%s\",\"append\"]}\n", quoted);
            send_mpv(cmd);
        }
        free(names[i]);
    }
}

static void games_read(void)
{
    char text[16] = "";
    int fd = open(BIRD_MUSIC_GAMES, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        ssize_t n = read(fd, text, sizeof(text) - 1);
        text[n > 0 ? n : 0] = 0;
        close(fd);
    }
    text[strcspn(text, "\n")] = 0;
    k.games = !strcmp(text, "keep") ? GAMES_KEEP : !strcmp(text, "pause") ? GAMES_PAUSE : GAMES_QUIETER;
}

static void games_write(void)
{
    int fd = open(BIRD_MUSIC_GAMES, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return;
    if (write(fd, games_name[k.games], strlen(games_name[k.games])) < 0)
        perror("bird-music");
    close(fd);
}

static void hold(bool held)
{
    k.held = held;
    if (k.live && is_url(k.url)) { /* a live stream can't be paused: stop it, open it again */
        if (held) {
            send_mpv("{\"command\":[\"stop\"]}\n");
            k.idle = true;
        } else if (!k.paused && k.idle) {
            load(k.url, 0);
        }
    } else {
        send_mpv(held || k.paused ? "{\"command\":[\"set_property\",\"pause\",true]}\n" :
                                    "{\"command\":[\"set_property\",\"pause\",false]}\n");
    }
}

static void content(char *what)
{
    char *app = strchr(what, ' ');
    if (app)
        *app++ = 0;
    if (app && !strcmp(app, k.owner))
        return;
    k.in_game = !strcmp(what, "game");
    k.quiet = k.in_game && k.games == GAMES_QUIETER;
    if (!strcmp(what, "listen")) { /* a new song takes the old one's place */
        ending = k.app < 0;
        return;
    }
    hold((k.in_game && k.games == GAMES_PAUSE) || !strcmp(what, "watch") || !strcmp(what, "app"));
    set_volume();
}

static void message(char *text)
{
    char *rest = strchr(text, '\n');
    if (rest)
        *rest++ = 0;
    char *arg = strchr(text, ' ');
    if (arg)
        *arg++ = 0;
    if (!strcmp(text, "up")) {
        return;
    } else if (!strcmp(text, "stop")) {
        ending = 1;
    } else if (!strcmp(text, "toggle")) {
        /* The rows say PLAY while a game holds it too: then it plays now. */
        k.paused = !k.paused && !k.held;
        if (k.paused && k.live && is_url(k.url)) {
            send_mpv("{\"command\":[\"stop\"]}\n");
            k.idle = true;
        }
        hold(false);
    } else if (!strcmp(text, "next")) {
        send_mpv("{\"command\":[\"playlist-next\"]}\n");
    } else if (!strcmp(text, "prev")) {
        send_mpv("{\"command\":[\"playlist-prev\"]}\n");
    } else if (!strcmp(text, "up-volume") || !strcmp(text, "down-volume")) {
        k.volume += text[0] == 'u' ? 10 : -10;
        k.volume = k.volume < 0 ? 0 : k.volume > 100 ? 100 : k.volume;
        set_volume();
    } else if (!strcmp(text, "games")) {
        k.games = (k.games + 1) % 3;
        games_write();
        k.quiet = k.in_game && k.games == GAMES_QUIETER;
        hold(k.in_game && k.games == GAMES_PAUSE);
        set_volume();
    } else if (!strcmp(text, "alone")) { /* the lid is shut and the game stands still */
        k.alone = true;
        k.quiet = false;
        set_volume();
    } else if (!strcmp(text, "rest")) {
        if (!k.resting) {
            k.resting = true;
            k.was_held = k.held;
            hold(true);
        }
    } else if (!strcmp(text, "wake")) {
        k.alone = false;
        k.quiet = k.in_game && k.games == GAMES_QUIETER;
        set_volume();
        if (k.resting) {
            k.resting = false;
            hold(k.was_held);
        }
    } else if (!strcmp(text, "unplugged")) {
        /* Behind a closed lid nobody would hear that it plays into a bag. */
        if (!k.paused && (k.alone || !access(BIRD_MUSIC_LID, F_OK))) {
            k.paused = true;
            if (k.live && is_url(k.url)) {
                send_mpv("{\"command\":[\"stop\"]}\n");
                k.idle = true;
            }
            hold(k.held);
        }
    } else if (!strcmp(text, "content") && arg) {
        content(arg);
    } else if (!strcmp(text, "attach") && arg) {
        if (k.app >= 0)
            close(k.app);
        k.app = pidfd_open(atoi(arg), 0);
        const char *id = strchr(arg, ' ');
        snprintf(k.owner, sizeof(k.owner), "%s", id ? id + 1 : "");
        k.url[0] = k.title[0] = 0;
        k.paused = k.held = k.live = false;
        k.sleep_at = k.stall_at = k.retry_at = 0;
        k.volume = 100;
        set_volume(); /* the player too, not only the number shown */
    } else if (!strcmp(text, "leave") && arg && rest) {
        char *title = strchr(rest, '\n');
        if (title)
            *title++ = 0;
        if (k.app >= 0)
            close(k.app);
        k.app = -1;
        snprintf(k.url, sizeof(k.url), "%s", rest);
        snprintf(k.title, sizeof(k.title), "%s", title ? title : "");
        k.title[strcspn(k.title, "\n")] = 0;
        k.live = is_url(k.url);
        k.idle = false;
        k.paused = false;
        long minutes = atol(arg);
        k.sleep_at = minutes > 0 ? now_ms() + minutes * 60000L : 0;
        k.wait = 0;
    } else if (!strcmp(text, "take") && arg && rest && *rest == '/') {
        rest[strcspn(rest, "\n")] = 0;
        k.owner[0] = 0;
        snprintf(k.url, sizeof(k.url), "%s", rest);
        const char *slash = strrchr(rest, '/');
        snprintf(k.title, sizeof(k.title), "%s", slash + 1);
        char *dot = strrchr(k.title, '.');
        if (dot && dot != k.title)
            *dot = 0;
        k.paused = k.live = false;
        load(rest, atol(arg));
        append_folder(rest);
    }
}

/* One line from mpv. Only the few things we asked about. */
static void event(const char *line)
{
    if (strstr(line, "\"name\":\"media-title\"")) {
        const char *d = strstr(line, "\"data\":\"");
        if (!d || k.app >= 0)
            return;
        char title[sizeof(k.title)];
        size_t n = 0;
        for (d += 8; *d && *d != '"' && n + 1 < sizeof(title); d++) {
            if (*d == '\\' && d[1])
                d++;
            if ((unsigned char)*d >= 0x20)
                title[n++] = *d;
        }
        title[n] = 0;
        /* Before a station names a song, mpv offers the address. */
        if (n && !(k.live && strstr(k.url, title))) {
            char *dot = strrchr(title, '.');
            if (dot && is_audio(title))
                *dot = 0;
            strcpy(k.title, title);
        }
    } else if (strstr(line, "\"event\":\"playback-restart\"") ||
               (strstr(line, "\"name\":\"core-idle\"") && strstr(line, "\"data\":false"))) {
        k.stall_at = k.retry_at = k.wait = 0;
        k.idle = k.ended = false;
        if (k.seek_to > 0 && strstr(line, "playback-restart")) {
            char cmd[96];
            snprintf(cmd, sizeof(cmd), "{\"command\":[\"seek\",%ld,\"absolute\"]}\n"
                     "%s", k.seek_to, k.paused || k.held ? "" :
                     "{\"command\":[\"set_property\",\"pause\",false]}\n");
            k.seek_to = 0;
            send_mpv(cmd);
        }
    } else if (strstr(line, "\"name\":\"core-idle\"")) {
        if (k.live && sounding())
            k.stall_at = now_ms() + STALL_MS;
    } else if (strstr(line, "\"name\":\"idle-active\"") && strstr(line, "\"data\":true")) {
        k.idle = true;
        /* Not the word mpv says as it starts: only after a file. */
        if (k.ended && k.app < 0 && !k.live && k.url[0] && !k.paused && !k.held)
            ending = 1; /* the last song is over */
    } else if (strstr(line, "\"event\":\"end-file\"")) {
        k.ended = true;
        if (!k.live || k.app >= 0 || k.paused || k.held ||
            !(strstr(line, "\"reason\":\"error\"") || strstr(line, "\"reason\":\"eof\"")))
            return;
        k.wait = k.wait ? k.wait * 2 : 500;
        k.wait = k.wait > RETRY_MAX_MS ? RETRY_MAX_MS : k.wait;
        k.retry_at = now_ms() + k.wait;
        k.stall_at = 0;
    }
}

static void read_player(void)
{
    char buf[1024];
    ssize_t n = recv(k.mpv, buf, sizeof(buf), MSG_DONTWAIT);
    if (n < 0 && (errno == EAGAIN || errno == EINTR))
        return;
    if (n <= 0) {
        ending = 1;
        return;
    }
    for (ssize_t i = 0; i < n; i++) {
        if (buf[i] == '\n') {
            k.line[k.used] = 0;
            event(k.line);
            k.used = 0;
        } else if (k.used + 1 < sizeof(k.line)) {
            k.line[k.used++] = buf[i];
        }
    }
}

static bool start_player(void)
{
    struct sockaddr_un a = { .sun_family = AF_UNIX };
    strncpy(a.sun_path, BIRD_MUSIC_PLAYER, sizeof(a.sun_path) - 1);
    unlink(BIRD_MUSIC_PLAYER);
    /* Sound only: no window, no settings of anyone's. */
    const char *args[24] = {
        BIRD_MUSIC_MPV, "--idle=yes", "--no-config", "--no-terminal", "--load-scripts=no", "--ytdl=no",
        "--input-default-bindings=no", "--no-video", "--audio-display=no", "--ao=pipewire,", "--cache=yes",
        "--cache-pause-initial=no", "--cache-pause-wait=1", "--demuxer-max-bytes=2MiB",
        "--demuxer-max-back-bytes=0", "--network-timeout=8", "--user-agent=birdOS-radio/1",
        "--stream-lavf-o=reconnect=1,reconnect_streamed=1,reconnect_delay_max=2",
        "--input-ipc-server=" BIRD_MUSIC_PLAYER,
    };
    args[19] = BIRD_MUSIC_POSITIONS;
    args[20] = NULL;
    if (posix_spawn(&k.player, BIRD_MUSIC_MPV, NULL, &child, (char *const *)args, environ))
        return false;
    for (int i = 0; i < 600; i++) {
        int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
        if (fd >= 0 && !connect(fd, (struct sockaddr *)&a, sizeof(a))) {
            fcntl(fd, F_SETFL, O_NONBLOCK);
            k.mpv = fd;
            send_mpv("{\"command\":[\"observe_property\",1,\"core-idle\"]}\n"
                     "{\"command\":[\"observe_property\",2,\"media-title\"]}\n"
                     "{\"command\":[\"observe_property\",3,\"idle-active\"]}\n");
            return true;
        }
        if (fd >= 0)
            close(fd);
        int status;
        if (waitpid(k.player, &status, WNOHANG) == k.player)
            break;
        usleep(5000);
    }
    return false;
}

/* The menu's own music stays silent while music.now exists (bird-chime). A keeper
 * that crashes or is killed can't remove it, so a small child waits for the
 * keeper's end of a pipe to close, however that happens, and removes it. */
static void watch_over(int sock, int stopped)
{
    int end[2];
    if (pipe2(end, O_CLOEXEC))
        return;
    pid_t pid = fork();
    if (pid) {
        close(end[0]);
        if (pid < 0)
            close(end[1]);
        return; /* end[1] stays open for as long as the keeper lives */
    }
    close(end[1]);
    close(sock);
    close(stopped);
    char byte;
    while (read(end[0], &byte, 1) < 0 && errno == EINTR)
        ;
    unlink(BIRD_MUSIC_NOW ".new");
    unlink(BIRD_MUSIC_NOW);
    _exit(0);
}

static int keep(const char *first)
{
    struct sockaddr_un a = { .sun_family = AF_UNIX };
    strncpy(a.sun_path, BIRD_MUSIC_SOCKET, sizeof(a.sun_path) - 1);
    k.sock = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    unlink(BIRD_MUSIC_SOCKET);
    if (k.sock < 0 || bind(k.sock, (struct sockaddr *)&a, sizeof(a)))
        return 1;
    chmod(BIRD_MUSIC_SOCKET, 0600);
    sigset_t stop, none;
    sigemptyset(&none);
    sigemptyset(&stop);
    sigaddset(&stop, SIGTERM);
    sigaddset(&stop, SIGINT);
    sigprocmask(SIG_BLOCK, &stop, NULL);
    int stopped = signalfd(-1, &stop, SFD_CLOEXEC);
    watch_over(k.sock, stopped);
    posix_spawnattr_init(&child);
    posix_spawnattr_setsigmask(&child, &none);
    posix_spawnattr_setflags(&child, POSIX_SPAWN_SETSIGMASK);
    signal(SIGPIPE, SIG_IGN);
    games_read();
    if (!start_player())
        ending = 1;
    static char text[4096];
    if (first) {
        snprintf(text, sizeof(text), "%s", first);
        message(text);
    }
    long empty_at = now_ms() + 10000; /* asked for, and nothing came */
    while (!ending) {
        settle();
        long due = 0, now = now_ms();
        long at[] = { k.sleep_at, k.stall_at, k.retry_at, k.paused_at ? k.paused_at + PAUSED_EXIT_MS : 0,
                      k.app < 0 && !k.url[0] ? empty_at : 0 };
        for (size_t i = 0; i < sizeof(at) / sizeof(*at); i++)
            if (at[i] && (!due || at[i] < due))
                due = at[i];
        struct pollfd p[] = { { k.sock, POLLIN, 0 }, { k.mpv, POLLIN, 0 }, { k.app, POLLIN, 0 },
                              { stopped, POLLIN, 0 } };
        if (poll(p, 4, !due ? -1 : due <= now ? 0 : (int)(due - now)) < 0 && errno != EINTR)
            break;
        if (p[3].revents)
            break;
        /* The app's last word comes before its death is looked at. */
        if (p[0].revents) {
            ssize_t n = recv(k.sock, text, sizeof(text) - 1, MSG_DONTWAIT);
            if (n > 0) {
                text[n] = 0;
                message(text);
            }
            continue;
        }
        if (p[1].revents)
            read_player();
        if (p[2].revents)
            break; /* ended by force, without a word: the sound ends with it */
        now = now_ms();
        if ((k.sleep_at && now >= k.sleep_at) || (k.paused_at && now >= k.paused_at + PAUSED_EXIT_MS) ||
            (k.app < 0 && !k.url[0] && now >= empty_at))
            break;
        if ((k.retry_at && now >= k.retry_at) || (k.stall_at && now >= k.stall_at)) {
            k.retry_at = k.stall_at = 0;
            load(k.url, 0);
            k.stall_at = now + STALL_MS;
        }
        /* A number that was collected may be another program's by now. */
        for (pid_t gone; (gone = waitpid(-1, NULL, WNOHANG)) > 0;)
            if (gone == k.player)
                k.player = 0;
    }
    unlink(BIRD_MUSIC_SOCKET); /* nothing more is told to a keeper on its way out */
    if (k.player > 0) {
        /* mpv saves a file's place when it is asked to quit, not when it is
         * killed. A stream, or nothing at all, has no place: end it at once,
         * so a power off never waits for it. */
        struct pollfd gone = { pidfd_open(k.player, 0), POLLIN, 0 };
        bool place = k.url[0] && !k.live && !k.idle;
        if (place)
            send_mpv("{\"command\":[\"quit\"]}\n");
        if (!place || poll(&gone, 1, 1000) <= 0)
            kill(k.player, SIGKILL);
        waitpid(k.player, NULL, 0);
        if (gone.fd >= 0)
            close(gone.fd);
    }
    wifi(false);
    unlink(BIRD_MUSIC_NOW);
    unlink(BIRD_MUSIC_PLAYER);
    return 0;
}

static int tell(const char *text)
{
    if (bird_music_tell(text))
        return 0;
    if (strcmp(text, "up") && strncmp(text, "take ", 5))
        return 1;
    pid_t pid;
    char *const argv[] = { (char *)BIRD_MUSIC_SPAWN, (char *)"--quiet", (char *)"--collect", (char *)"--no-block",
        (char *)"--unit=bird-music", (char *)"--setenv=XDG_RUNTIME_DIR=/var/run/0-runtime-dir",
        (char *)"--setenv=HOME=/storage", (char *)BIRD_MUSIC_SELF, (char *)"keep", (char *)text, NULL };
    bool started = false;
    for (int i = 0; i < 400; i++) {
        /* A keeper on its way out still holds the name for a moment. */
        if (!started && !(i % 40)) {
            int status;
            started = !posix_spawn(&pid, argv[0], NULL, NULL, argv, environ) &&
                      waitpid(pid, &status, 0) == pid && !status;
        }
        /* "take" rides on the command line. "up" waits for the player. */
        if (started && (strcmp(text, "up") || (!access(BIRD_MUSIC_PLAYER, F_OK) && bird_music_tell("up"))))
            return 0;
        usleep(5000);
    }
    return 1;
}

static bool wanted(void)
{
    char text[8] = "";
    int fd = open(BIRD_MUSIC_SETTING, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        ssize_t n = read(fd, text, sizeof(text) - 1);
        text[n > 0 ? n : 0] = 0;
        close(fd);
    }
    return strncmp(text, "off", 3) != 0;
}

/* The player hears "quit" only once the song is here, so nothing ends this
 * halfway: its scope closes when it does. */
static int back(const char *seconds, const char *paused, const char *path)
{
    static char text[4096];
    if (!strcmp(paused, "no") && !strncmp(path, BIRD_MUSIC_LISTEN, strlen(BIRD_MUSIC_LISTEN)) && wanted()) {
        snprintf(text, sizeof(text), "take %ld\n%s", atol(seconds), path);
        if (tell(text))
            perror("bird-music: take");
    }
    struct sockaddr_un a = { .sun_family = AF_UNIX };
    strncpy(a.sun_path, BIRD_MUSIC_SCREEN, sizeof(a.sun_path) - 1);
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    static const char quit[] = "{\"command\":[\"quit\"]}\n";
    if (fd < 0 || connect(fd, (struct sockaddr *)&a, sizeof(a)) ||
        send(fd, quit, sizeof(quit) - 1, MSG_NOSIGNAL) != (ssize_t)sizeof(quit) - 1)
        return 1;
    close(fd);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 5 && !strcmp(argv[1], "back"))
        return back(argv[2], argv[3], argv[4]);
    static char text[4096];
    size_t n = 0;
    for (int i = 2; i < argc && n + 1 < sizeof(text); i++)
        n += (size_t)snprintf(text + n, sizeof(text) - n, "%s%s", i > 2 ? " " : "", argv[i]);
    if (argc >= 2 && !strcmp(argv[1], "keep"))
        return keep(argc > 2 ? text : NULL);
    if (argc >= 3 && !strcmp(argv[1], "tell"))
        return tell(text);
    fprintf(stderr, "usage: bird-music tell WORDS... | keep\n");
    return 2;
}
