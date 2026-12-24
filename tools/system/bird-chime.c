/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The menu's sounds and background music (docs/MENU.md, Sounds, screensaver and
 * clips). bird-init starts it once applications are ready, and only when the
 * person chose sounds. The menu tells it what happened in one datagram each:
 *
 *   m s b   a move, a select, a step back
 *   h       the menu is on the screen
 *   g       a game or an app takes the screen: be silent at once
 *
 * Silent means no stream at all, so the sound process closes the device and a
 * game finds it as if this program did not exist. It is silent too in standby,
 * and, without music, a few seconds after the last press.
 *
 * Music is a file of the person's from Bird/music, played by mpv, or else the
 * tune in bird-tune.h. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <pulse/pulseaudio.h>
#include <signal.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/inotify.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "bird-tune.h"

#ifndef ROOT /* tests only */
#define ROOT ""
#endif
#define SETTING ROOT "/storage/bird-data/Bird/state/menu-sound"
#define MUSIC ROOT "/storage/bird-data/Bird/music"
#define RUN ROOT "/run/bird"
#define STANDBY RUN "/standby.state"
#ifndef PLAYER
#define PLAYER "/usr/bin/mpv"
#endif
#ifndef PROCESSES
#define PROCESSES "/proc"
#endif
#ifndef ADDRESS
#define ADDRESS "bird-chime" /* abstract */
#endif
#define IDLE_USEC (8 * PA_USEC_PER_SEC) /* clicks only: then let the codec sleep */

static bool clicks, music;
static bool menu, asleep;       /* the menu is on the screen; standby */
static bool ready;              /* the context is connected */
static pid_t player;
static bool player_failed;
static struct tune tune;
static struct click click;
static pa_mainloop_api *api;
static pa_context *context;
static pa_stream *stream;
static pa_time_event *idle, *again;

static void apply(void);

static bool own_music(void)
{
    static const char *const ends[] = { ".mp3", ".ogg", ".flac", ".wav", ".m4a", ".opus" };
    DIR *d = opendir(MUSIC);
    bool found = false;
    for (struct dirent *e; d && !found && (e = readdir(d));) {
        const char *dot = strrchr(e->d_name, '.');
        for (unsigned i = 0; dot && e->d_name[0] != '.' && i < sizeof(ends) / sizeof(*ends); i++)
            found = found || !strcasecmp(dot, ends[i]);
    }
    if (d)
        closedir(d);
    return found;
}

static void stop_player(void)
{
    if (!player)
        return;
    kill(player, SIGKILL); /* nothing of it is worth keeping, and a game waits for no one */
    waitpid(player, NULL, 0);
    player = 0;
}

static void start_player(void)
{
    pid_t pid = fork();
    if (!pid) {
        sigset_t none;
        sigemptyset(&none);
        sigprocmask(SIG_SETMASK, &none, NULL);
        prctl(PR_SET_PDEATHSIG, SIGKILL);
        execl(PLAYER, "mpv", "--no-config", "--no-video", "--no-terminal", "--ao=pulse", "--volume=55",
              "--shuffle", "--loop-playlist=inf", "--", MUSIC, (char *)NULL);
        _exit(127);
    }
    player = pid > 0 ? pid : 0;
}

/* ---- our own samples ---- */

static void close_stream(void)
{
    if (!stream)
        return;
    pa_stream_set_write_callback(stream, NULL, NULL);
    pa_stream_disconnect(stream);
    pa_stream_unref(stream);
    stream = NULL;
}

static void on_room(pa_stream *s, size_t bytes, void *unused)
{
    int16_t block[2 * 480];
    (void)unused;
    while (bytes >= 4) {
        size_t frames = bytes / 4 < 480 ? bytes / 4 : 480;
        for (size_t i = 0; i < frames; i++) {
            int v = click_sample(&click);
            if (music && !player)
                v += tune_sample(&tune);
            block[2 * i] = block[2 * i + 1] = (int16_t)v;
        }
        if (pa_stream_write(s, block, frames * 4, NULL, 0, PA_SEEK_RELATIVE))
            return;
        bytes -= frames * 4;
    }
}

static void open_stream(void)
{
    static const pa_sample_spec spec = { PA_SAMPLE_S16LE, TUNE_RATE, 2 };
    /* 40 ms of its own, started after 10: a click is heard with its press. Not
     * from nothing, as what is written after an underrun would be dropped. */
    const pa_buffer_attr buffer = { .maxlength = (uint32_t)-1, .tlength = TUNE_RATE * 4 / 25,
                                    .prebuf = TUNE_RATE * 4 / 100, .minreq = TUNE_RATE * 4 / 100, .fragsize = (uint32_t)-1 };
    if (stream || !ready)
        return;
    stream = pa_stream_new(context, "menu", &spec, NULL);
    if (!stream)
        return;
    pa_stream_set_write_callback(stream, on_room, NULL);
    if (pa_stream_connect_playback(stream, NULL, &buffer, PA_STREAM_ADJUST_LATENCY, NULL, NULL))
        close_stream();
}

static void on_idle(pa_mainloop_api *a, pa_time_event *e, const struct timeval *tv, void *unused)
{
    (void)a, (void)e, (void)tv, (void)unused;
    if (!music)
        close_stream();
}

static void rest_later(void)
{
    struct timeval tv;
    pa_timeval_add(pa_gettimeofday(&tv), IDLE_USEC);
    if (idle)
        api->time_restart(idle, &tv);
    else
        idle = api->time_new(api, &tv, on_idle, NULL);
}

static void apply(void)
{
    if (!menu || asleep) {
        stop_player();
        close_stream();
        click.at = click.length = 0;
        return;
    }
    if (music && !player && !player_failed && !access(PLAYER, X_OK) && own_music())
        start_player();
    if (music && !player)
        open_stream();
    else if (music && !clicks)
        close_stream();
}

static void heard(char what)
{
    if (what == 'g') {
        menu = false;
        player_failed = false;
        apply();
        return;
    }
    if (what == 'h') {
        menu = true;
        apply();
        return;
    }
    if (what != 'm' && what != 's' && what != 'b')
        return;
    menu = true; /* only the menu says these */
    apply();
    if (clicks && !asleep) {
        click_start(&click, what);
        open_stream();
        rest_later();
    }
}

/* ---- the menu, standby, the sound process ---- */

static void on_datagram(pa_mainloop_api *a, pa_io_event *e, int fd, pa_io_event_flags_t f, void *unused)
{
    char what;
    (void)a, (void)e, (void)f, (void)unused;
    while (recv(fd, &what, 1, MSG_DONTWAIT) == 1)
        heard(what);
}

static void on_run_changed(pa_mainloop_api *a, pa_io_event *e, int fd, pa_io_event_flags_t f, void *unused)
{
    char events[1024] __attribute__((aligned(8)));
    bool now;
    (void)a, (void)e, (void)f, (void)unused;
    while (read(fd, events, sizeof(events)) > 0)
        ;
    now = !access(STANDBY, F_OK);
    if (now != asleep) {
        asleep = now;
        apply();
    }
}

static void on_child(pa_mainloop_api *a, pa_signal_event *e, int signal_number, void *unused)
{
    int status;
    (void)a, (void)e, (void)signal_number, (void)unused;
    if (player && waitpid(player, &status, WNOHANG) == player) {
        player = 0;
        player_failed = true; /* files it can't play: our tune instead */
        apply();
    }
}

static void connect_sound(void);

static void on_again(pa_mainloop_api *a, pa_time_event *e, const struct timeval *tv, void *unused)
{
    (void)tv, (void)unused;
    a->time_free(e);
    again = NULL;
    connect_sound();
}

static void on_context(pa_context *c, void *unused)
{
    pa_context_state_t state = pa_context_get_state(c);
    (void)unused;
    if (state == PA_CONTEXT_READY) {
        ready = true;
        apply();
        if (clicks && click.at < click.length)
            open_stream();
    } else if (state == PA_CONTEXT_FAILED || state == PA_CONTEXT_TERMINATED) {
        ready = false;
        close_stream();
        if (!again) {
            struct timeval tv;
            pa_timeval_add(pa_gettimeofday(&tv), PA_USEC_PER_SEC);
            again = api->time_new(api, &tv, on_again, NULL);
        }
    }
}

static void connect_sound(void)
{
    if (context) {
        pa_context_set_state_callback(context, NULL, NULL);
        pa_context_disconnect(context);
        pa_context_unref(context);
    }
    context = pa_context_new(api, "bird-chime");
    if (!context)
        exit(1);
    pa_context_set_state_callback(context, on_context, NULL);
    if (pa_context_connect(context, NULL, PA_CONTEXT_NOAUTOSPAWN, NULL))
        on_context(context, NULL);
}

/* The menu may have been up long before applications were ready. */
static bool menu_runs(void)
{
    DIR *d = opendir(PROCESSES);
    bool found = false;
    for (struct dirent *e; d && !found && (e = readdir(d));) {
        char path[512], name[32] = "";
        if (e->d_name[0] < '1' || e->d_name[0] > '9')
            continue;
        snprintf(path, sizeof(path), PROCESSES "/%s/comm", e->d_name);
        int fd = open(path, O_RDONLY | O_CLOEXEC);
        if (fd < 0)
            continue;
        found = read(fd, name, sizeof(name) - 1) > 0 && !strcmp(name, "bird-launcher\n");
        close(fd);
    }
    if (d)
        closedir(d);
    return found;
}

static bool chosen(void)
{
    char text[8] = "";
    int fd = open(SETTING, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, text, sizeof(text) - 1);
    if (fd >= 0)
        close(fd);
    if (n <= 0)
        return false;
    bool both = !strcmp(text, "both");
    clicks = both || !strcmp(text, "clicks");
    music = both || !strcmp(text, "music");
    return clicks || music;
}

int main(void)
{
    struct sockaddr_un address = { .sun_family = AF_UNIX };
    if (!chosen())
        return 0;
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    memcpy(address.sun_path + 1, ADDRESS, sizeof(ADDRESS) - 1);
    if (fd < 0 || bind(fd, (struct sockaddr *)&address,
                       (socklen_t)(offsetof(struct sockaddr_un, sun_path) + sizeof(ADDRESS)))) {
        perror("bird-chime: socket");
        return 1;
    }
    pa_mainloop *loop = pa_mainloop_new();
    if (!loop)
        return 1;
    api = pa_mainloop_get_api(loop);
    signal(SIGPIPE, SIG_IGN);
    if (pa_signal_init(api) || !pa_signal_new(SIGCHLD, on_child, NULL))
        return 1;
    api->io_new(api, fd, PA_IO_EVENT_INPUT, on_datagram, NULL);
    int watch = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    if (watch >= 0 && inotify_add_watch(watch, RUN, IN_CREATE | IN_DELETE | IN_MOVED_TO | IN_MOVED_FROM) >= 0)
        api->io_new(api, watch, PA_IO_EVENT_INPUT, on_run_changed, NULL);
    asleep = !access(STANDBY, F_OK);
    menu = menu_runs();
    connect_sound();
    int result = 0;
    pa_mainloop_run(loop, &result);
    stop_player();
    return result;
}
