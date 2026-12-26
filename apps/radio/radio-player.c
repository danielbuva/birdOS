/* One mpv, kept for the whole visit so a station change is only a new stream.
 * Its sound goes to the one sound process like the music player's does.
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "radio.h"
#include "../../tools/system/bird-music.h"

#include <errno.h>
#include <stdio.h>
#include <fcntl.h>
#include <signal.h>
#include <string.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define STALL_MS 6000     /* no sound this long: open the stream again */
#define RETRY_FIRST_MS 250
#define RETRY_MAX_MS 8000

static long now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_BOOTTIME, &ts);
    return (long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

void radio_player_init(struct radio_player *p, const char *mpv, const char *ipc, const char *lease)
{
    memset(p, 0, sizeof(*p));
    p->fd = p->lease = -1;
    p->mpv = mpv;
    p->ipc = ipc;
    p->lease_path = lease;
}

/* The stay-awake lock of docs/APPS.md: a closed lid only darkens the screen. The
 * kernel drops it if we die, so a crash can't keep the handheld awake. */
static void lease(struct radio_player *p, bool hold)
{
    if (hold == (p->lease >= 0) || !p->lease_path)
        return;
    if (hold) {
        int fd = open(p->lease_path, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
        /* bird-standby looks at the lock by taking it for an instant. */
        int locked = -1;
        for (int i = 0; fd >= 0 && i < 20 && (locked = flock(fd, (p->shared_lease ? LOCK_SH : LOCK_EX) | LOCK_NB)); i++)
            usleep(1000);
        if (fd >= 0 && locked) {
            close(fd);
            fd = -1;
        }
        p->lease = fd;
    } else {
        close(p->lease);
        p->lease = -1;
    }
}

static void send_line(struct radio_player *p, const char *line)
{
    size_t n = strlen(line);
    if (p->fd >= 0 && send(p->fd, line, n, MSG_NOSIGNAL | MSG_DONTWAIT) != (ssize_t)n) {
        /* A stuck player is a lost player. */
        close(p->fd);
        p->fd = -1;
    }
}

void radio_send(struct radio_player *p, const char *line)
{
    send_line(p, line);
}

static void quit_player(struct radio_player *p)
{
    if (p->keeper) { /* the player is the keeper's: only let go of it */
        if (p->fd >= 0)
            close(p->fd);
        p->fd = -1;
        p->used = 0;
        p->overlong = false;
        return;
    }
    if (p->fd >= 0) {
        close(p->fd);
        p->fd = -1;
    }
    if (p->pid > 0) {
        kill(p->pid, SIGTERM);
        int status;
        struct timespec step = { 0, 10000000 };
        int i = 0;
        while (waitpid(p->pid, &status, WNOHANG) == 0) {
            if (++i == 100)
                kill(p->pid, SIGKILL);
            nanosleep(&step, NULL);
        }
        p->pid = 0;
    }
    p->used = 0;
    p->overlong = false;
    if (p->ipc)
        unlink(p->ipc);
}

/* Connects and asks for what the screen follows. */
static bool follow(struct radio_player *p, const struct sockaddr_un *addr)
{
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (fd < 0 || connect(fd, (const struct sockaddr *)addr, sizeof(*addr))) {
        if (fd >= 0)
            close(fd);
        return false;
    }
    fcntl(fd, F_SETFL, O_NONBLOCK);
    p->fd = fd;
    send_line(p, "{\"command\":[\"observe_property\",1,\"core-idle\"]}\n"
                 "{\"command\":[\"observe_property\",2,\"media-title\"]}\n");
    return p->fd >= 0;
}

/* The player that goes on after the app (tools/music). */
static bool join_keeper(struct radio_player *p)
{
    struct sockaddr_un addr = { .sun_family = AF_UNIX };
    if (strlen(p->ipc) >= sizeof(addr.sun_path))
        return false;
    strcpy(addr.sun_path, p->ipc);
    pid_t pid = fork();
    if (!pid) {
        execl(p->keeper, p->keeper, "tell", "up", (char *)NULL);
        _exit(127);
    }
    int status;
    if (pid < 0 || waitpid(pid, &status, 0) != pid || !WIFEXITED(status) || WEXITSTATUS(status))
        return false;
    char word[64];
    snprintf(word, sizeof(word), "attach %d radio", (int)getpid());
    if (!bird_music_tell(word))
        return false;
    return follow(p, &addr);
}

static bool start_player(struct radio_player *p)
{
    if (p->keeper) {
        if (join_keeper(p))
            return true;
        p->keeper = NULL; /* without it, a player of our own as ever */
    }
    char ipc[160];
    struct sockaddr_un addr = { .sun_family = AF_UNIX };
    if (strlen(p->ipc) >= sizeof(addr.sun_path))
        return false;
    strcpy(addr.sun_path, p->ipc);
    snprintf(ipc, sizeof(ipc), "--input-ipc-server=%s", p->ipc);
    unlink(p->ipc);
    /* Audio only: no window, scripts, config or saved positions. A small
     * first buffer starts sound sooner; a larger one then fills up and
     * rides out short gaps with the radio. */
    static const char *const radio[] = {
        "--no-video", "--ao=pipewire,", "--cache=yes", "--cache-pause-initial=no", "--cache-pause-wait=1",
        "--demuxer-max-bytes=2MiB", "--demuxer-max-back-bytes=0", "--demuxer-lavf-analyzeduration=0.1",
        "--network-timeout=8", "--stream-lavf-o=reconnect=1,reconnect_streamed=1,reconnect_delay_max=2",
        "--audio-display=no", "--user-agent=birdOS-radio/1", NULL,
    };
    const char *args[48] = { p->mpv, "--idle=yes", "--no-config", "--no-terminal", "--load-scripts=no",
                             "--ytdl=no", "--input-default-bindings=no" };
    int n = 7;
    for (const char *const *o = p->options ? p->options : radio; *o && n < 46; o++)
        args[n++] = *o;
    args[n++] = ipc;
    p->pid = fork();
    if (!p->pid) {
        execv(p->mpv, (char *const *)args);
        _exit(127);
    }
    if (p->pid < 0) {
        p->pid = 0;
        return false;
    }
    /* mpv makes its socket a moment after it starts. */
    struct timespec step = { 0, 5000000 };
    for (int i = 0; i < 600; i++) {
        if (follow(p, &addr))
            return true;
        int status;
        if (waitpid(p->pid, &status, WNOHANG) == p->pid) {
            p->pid = 0;
            break;
        }
        nanosleep(&step, NULL);
    }
    quit_player(p);
    return false;
}

static long stall(const struct radio_player *p)
{
    /* A slow network gets longer each time, or it would be cut off for ever. */
    long ms = p->stall_ms ? p->stall_ms : STALL_MS;
    return ms + ms * (p->attempt < 3 ? p->attempt : 3) / 2;
}

static bool load(struct radio_player *p)
{
    char cmd[2 * sizeof(p->url) + 64];
    size_t n = (size_t)snprintf(cmd, sizeof(cmd), "{\"command\":[\"loadfile\",\"");
    for (const char *u = p->url; *u; u++) {
        if (*u == '"' || *u == '\\')
            cmd[n++] = '\\';
        cmd[n++] = *u;
    }
    strcpy(cmd + n, "\",\"replace\"]}\n");
    if (p->fd < 0) {
        quit_player(p);
        if (!start_player(p))
            return false;
    }
    if (p->before)
        send_line(p, p->before);
    send_line(p, cmd);
    p->stall_at = now_ms() + stall(p);
    p->retry_at = 0;
    return p->fd >= 0;
}

static void retry_later(struct radio_player *p)
{
    long wait = RETRY_FIRST_MS;
    for (int i = 0; i < p->attempt && wait < RETRY_MAX_MS; i++)
        wait *= 2;
    p->attempt++;
    p->retry_at = now_ms() + (wait < RETRY_MAX_MS ? wait : RETRY_MAX_MS);
    p->stall_at = 0;
    p->state = RADIO_RECONNECTING;
}

bool radio_play(struct radio_player *p, const char *url)
{
    if (strlen(url) >= sizeof(p->url) || (strncmp(url, "http://", 7) && strncmp(url, "https://", 8)))
        return false;
    for (const char *u = url; *u; u++)
        if ((unsigned char)*u <= 0x20)
            return false;
    if (url != p->url)
        strcpy(p->url, url);
    p->title[0] = 0;
    p->attempt = 0;
    p->state = RADIO_CONNECTING;
    lease(p, true);
    if (p->fd >= 0)
        send_line(p, "{\"command\":[\"set_property\",\"pause\",false]}\n");
    if (!load(p))
        retry_later(p);
    return true;
}

void radio_keep(struct radio_player *p)
{
    lease(p, true);
}

void radio_warm(struct radio_player *p)
{
    if (p->fd < 0) {
        quit_player(p);
        (void)start_player(p);
    }
}

void radio_retry_now(struct radio_player *p)
{
    if (p->state == RADIO_RECONNECTING) {
        p->attempt = 0;
        p->retry_at = now_ms();
        p->stall_at = 0;
    }
}

/* A live stream can't be paused and resumed: stop it, and open it again. */
void radio_pause(struct radio_player *p, bool pause)
{
    if (pause && p->state != RADIO_STOPPED && p->state != RADIO_PAUSED) {
        send_line(p, "{\"command\":[\"stop\"]}\n");
        p->state = RADIO_PAUSED;
        p->retry_at = p->stall_at = 0;
        lease(p, false);
    } else if (!pause && p->state == RADIO_PAUSED) {
        radio_play(p, p->url);
    }
}

void radio_sleep_after(struct radio_player *p, int minutes)
{
    p->sleep_at = minutes > 0 ? now_ms() + minutes * 60000L : 0;
}

void radio_stop(struct radio_player *p)
{
    if (p->keeper)
        send_line(p, "{\"command\":[\"stop\"]}\n");
    quit_player(p);
    lease(p, false);
    p->state = RADIO_STOPPED;
    p->retry_at = p->stall_at = p->sleep_at = 0;
}

bool radio_leave(struct radio_player *p, const char *title)
{
    bool going = p->state == RADIO_PLAYING || p->state == RADIO_CONNECTING || p->state == RADIO_RECONNECTING;
    if (!p->keeper || p->fd < 0)
        return false;
    if (going) {
        char word[sizeof(p->url) + 256];
        long left = p->sleep_at ? (p->sleep_at - now_ms() + 59999) / 60000 : 0;
        snprintf(word, sizeof(word), "leave %ld\n%s\n%s", left > 0 ? left : 0, p->url, title);
        if (bird_music_tell(word)) {
            lease(p, false); /* the keeper takes it */
            quit_player(p);
            p->state = RADIO_STOPPED;
            return true;
        }
    }
    bird_music_tell("stop");
    return false;
}

void radio_rejoin(struct radio_player *p, const char *url, const char *now)
{
    FILE *f = fopen(now, "r");
    char state[16], title[256], volume[8], games[16], playing[sizeof(p->url)];
    if (!f)
        return;
    if (fgets(state, sizeof(state), f) && fgets(title, sizeof(title), f) && fgets(volume, sizeof(volume), f) &&
        fgets(games, sizeof(games), f) &&
        fgets(playing, sizeof(playing), f) && !strcmp(state, "playing\n")) {
        playing[strcspn(playing, "\n")] = 0;
        if (*url && !strcmp(playing, url) && strlen(url) < sizeof(p->url)) {
            strcpy(p->url, url);
            p->state = RADIO_PLAYING;
        }
    }
    fclose(f);
}

int radio_player_fd(const struct radio_player *p)
{
    return p->fd;
}

int radio_player_timeout(const struct radio_player *p)
{
    long due = 0, at[] = { p->retry_at, p->stall_at, p->sleep_at };
    for (int i = 0; i < 3; i++)
        if (at[i] && (!due || at[i] < due))
            due = at[i];
    if (!due)
        return -1;
    long left = due - now_ms();
    return left <= 0 ? 0 : left > 3600000 ? 3600000 : (int)left;
}

/* The one string we read out of mpv's JSON. */
static void json_string(const char *s, char *out, size_t size)
{
    size_t n = 0;
    for (; *s && *s != '"' && n + 4 < size; s++) {
        if (*s == '\\' && s[1]) {
            s++;
            if (*s == 'u') { /* control characters only, from mpv */
                for (int i = 0; i < 4 && s[1]; i++)
                    s++;
                out[n++] = ' ';
                continue;
            }
            out[n++] = *s == 'n' || *s == 't' || *s == 'r' ? ' ' : *s;
        } else if ((unsigned char)*s >= 0x20)
            out[n++] = *s;
    }
    out[n] = 0;
}

static void sounding(struct radio_player *p)
{
    if (p->state == RADIO_CONNECTING || p->state == RADIO_RECONNECTING) {
        p->state = RADIO_PLAYING;
        p->attempt = 0;
        p->stall_at = p->retry_at = 0;
    }
}

static void event(struct radio_player *p, const char *line)
{
    if (p->heard)
        p->heard(p, line);
    /* A quick stream swap may leave core-idle looking unchanged, so the
     * end of the load counts too. */
    if (strstr(line, "\"event\":\"playback-restart\"")) {
        sounding(p);
    } else if (strstr(line, "\"name\":\"core-idle\"")) {
        if (strstr(line, "\"data\":false")) {
            sounding(p);
        } else if (p->state == RADIO_PLAYING) {
            /* The buffer ran dry. mpv's own reconnect gets a chance first. */
            p->state = RADIO_RECONNECTING;
            p->stall_at = now_ms() + stall(p);
        }
    } else if (strstr(line, "\"name\":\"media-title\"")) {
        const char *d = strstr(line, "\"data\":\"");
        if (d) {
            char title[sizeof(p->title)];
            json_string(d + 8, title, sizeof(title));
            /* Before the station names a song, mpv offers the address. */
            if (*title && !strstr(p->url, title))
                memcpy(p->title, title, sizeof(title));
        }
    } else if (strstr(line, "\"event\":\"end-file\"")) {
        /* A radio stream only ends when something went wrong. Our own
         * stop and replace say so and are not that. */
        if (p->ends && strstr(line, "\"reason\":\"eof\"")) {
            p->state = RADIO_STOPPED;
            p->stall_at = p->retry_at = 0;
            lease(p, false);
        } else if ((strstr(line, "\"reason\":\"error\"") || strstr(line, "\"reason\":\"eof\"")) &&
            p->state != RADIO_PAUSED && p->state != RADIO_STOPPED)
            retry_later(p);
    }
}

bool radio_player_step(struct radio_player *p)
{
    enum radio_state before = p->state;
    char title[sizeof(p->title)];
    memcpy(title, p->title, sizeof(title));
    while (p->fd >= 0) {
        char buf[1024];
        ssize_t n = recv(p->fd, buf, sizeof(buf), MSG_DONTWAIT);
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK))
            break;
        if (n <= 0) {
            quit_player(p);
            if (p->state != RADIO_PAUSED && p->state != RADIO_STOPPED)
                retry_later(p);
            break;
        }
        for (ssize_t i = 0; i < n; i++) {
            if (buf[i] == '\n') {
                p->line[p->used] = 0;
                if (!p->overlong)
                    event(p, p->line);
                p->used = 0;
                p->overlong = false;
            } else if (p->used + 1 < sizeof(p->line))
                p->line[p->used++] = buf[i];
            else
                p->overlong = true;
        }
    }
    long t = now_ms();
    if (p->sleep_at && t >= p->sleep_at)
        radio_stop(p);
    else if (p->retry_at && t >= p->retry_at) {
        if (!load(p))
            retry_later(p);
    } else if (p->stall_at && t >= p->stall_at)
        retry_later(p);
    return p->state != before || strcmp(title, p->title);
}
