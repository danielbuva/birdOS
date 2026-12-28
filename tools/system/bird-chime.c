/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The menu's sounds and background music (docs/MENU.md, Sounds, screensaver and
 * clips). bird-init starts it once applications are ready, and only when the
 * person chose sounds. The menu tells it what happened in one datagram each:
 *
 *   m s b   a move, a select, a step back
 *   v e 1-4 a value changed, an error, a look's extras (bird-look-sounds.h)
 *   h       the menu is on the screen
 *   g       a game or an app takes the screen: be silent at once
 *
 * Silent means no stream at all, so the sound process closes the device and a
 * game finds it as if this program did not exist. It is silent too in standby,
 * and, without music, a few seconds after the last press. Music rests the same
 * way while the volume is 0 or muted, and begins again when it goes up.
 *
 * The tune and the clicks have a stream each. The sound process wakes as often
 * as the most hurried stream asks for (docs/AUDIO_SESSION.md, Menu sounds): the
 * tune is written half a second ahead, and only the clicks ask for short turns,
 * for as long as someone presses.
 *
 * Music is a file of the person's from Bird/music, played by mpv, or else the
 * tune of the look on the screen (bird-look-tune.h), or else ours (bird-tune.h). Sound kept from Listen or the radio (docs/MUSIC.md) takes
 * its place, also while paused.
 *
 * With clicks on, it keeps the mixer as last heard in Bird/state/click-level.
 * With that, bird-click plays the clicks at the next start until the sound
 * process is there; this program then asks it for the socket ('r'). */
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
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "bird-look-sounds.h"
#define MIXER_IOCTL(fd, request, argument) ioctl(fd, request, argument)
#include "bird-mixer.h"

#ifndef ROOT /* tests only */
#define ROOT ""
#endif
#define SETTING ROOT "/storage/bird-data/Bird/state/menu-sound"
#define MUSIC ROOT "/storage/bird-data/Bird/music"
#define LEVEL ROOT "/storage/bird-data/Bird/state/click-level"
#define RUN ROOT "/run/bird"
#define SOUNDS ROOT "/storage/bird-data/Bird/state/menu-sounds"
#define MARKER RUN "/bird-first-frame-ready"
#define STANDBY RUN "/standby.state"
#define KEPT RUN "/music.now" /* there while such sound is kept */
#ifndef PLAYER
#define PLAYER "/usr/bin/mpv"
#endif
#define ATTACH "/usr/bin/bird-scope"
#ifndef PROCESSES
#define PROCESSES "/proc"
#endif
#ifndef MIXER /* the built-in codec's controls */
#define MIXER "/dev/snd/controlC0"
#endif
#ifndef ADDRESS
#define ADDRESS "bird-chime" /* abstract */
#endif
#ifndef IDLE_USEC
#define IDLE_USEC (8 * PA_USEC_PER_SEC) /* no click, or music at volume 0: then let the codec sleep */
#endif

static bool clicks, music;
static bool menu, asleep;       /* the menu is on the screen; standby */
static bool kept;
static bool ready;              /* the context is connected */
static bool quiet;              /* where sound goes now, the volume is 0 or muted */
static bool unheard = true;     /* it has been for a while, or isn't known yet: no music */
static bool asking, changed;    /* a question about it is out; it may be different since */
static pid_t player;
static bool player_failed;
static struct tune tune;
static struct click click;
static pa_mainloop_api *api;
static pa_context *context;
static pa_stream *song, *presses; /* our tune, the clicks */
static bool pausing;            /* the clicks' stream waits for the next press */
static pa_time_event *idle, *again;
static int menu_socket;         /* the menu's datagrams, once ours */
static bool listening, asked;

static struct look_sounds look;
static bool looking;            /* the menu on the screen is the file's look */
static const struct look_tune *theirs; /* and this is its tune, if it has one */
static struct look_song look_song;
static void apply(void);

/* The menu names itself in its marker once it is drawn. */
static void note_look(void)
{
    char marker[32];
    int fd = open(MARKER, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? 0 : read(fd, marker, sizeof(marker)), bytes;
    if (fd >= 0)
        close(fd);
    looking = false;
    theirs = NULL;
    click.at = click.length = 0;
    if (n < 2)
        return;
    fd = open(SOUNDS, O_RDONLY | O_CLOEXEC);
    bytes = fd < 0 ? -1 : read(fd, &look, sizeof(look));
    if (fd >= 0)
        close(fd);
    looking = look_sounds_good(&look, bytes, marker, n);
    theirs = looking ? look_sounds_tune(&look, bytes) : NULL;
    static char was[sizeof(look.name)]; /* another look's tune starts at its beginning */
    if (theirs && memcmp(was, look.name, sizeof(was))) {
        memcpy(was, look.name, sizeof(was));
        memset(&look_song, 0, sizeof(look_song));
    }
}

/* ---- the level for the next start ---- */

/* `sink` is where sound goes now. Only the built-in speaker or headphone jack
 * is worth keeping: a TV or a headset may not be there at the next start. */
static void keep_level(const char *sink)
{
    static struct mixer_file file, old;
    long bytes = 0;
    bool built_in = sink && !strncmp(sink, "alsa_output", 11) && !strstr(sink, "hdmi");
    int card = built_in ? open(MIXER, O_RDWR | O_CLOEXEC) : -1;
    if (card >= 0) {
        bytes = mixer_save(card, &file);
        close(card);
    }
    /* Standby mutes the codec after it has written its file. */
    if (!access(STANDBY, F_OK))
        return;
    if (!clicks || !bytes) {
        unlink(LEVEL);
        return;
    }
    int fd = open(LEVEL, O_RDONLY | O_CLOEXEC);
    bool same = fd >= 0 && read(fd, &old, sizeof(old)) == bytes && !memcmp(&old, &file, (size_t)bytes);
    if (fd >= 0)
        close(fd);
    if (same)
        return;
    fd = open(LEVEL ".new", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return;
    bool written = write(fd, &file, (size_t)bytes) == bytes;
    if (close(fd) || !written || rename(LEVEL ".new", LEVEL))
        unlink(LEVEL ".new");
}

static void on_server(pa_context *c, const pa_server_info *info, void *unused)
{
    (void)c, (void)unused;
    if (info)
        keep_level(info->default_sink_name);
}

/* At the moments the volume has had its chance to change: the menu going, and
 * going quiet. */
static void note_level(void)
{
    pa_operation *o;
    if (ready && (o = pa_context_get_server_info(context, on_server, NULL)))
        pa_operation_unref(o);
}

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
        /* A build split into parts keeps the player in one (bird-part.h). */
        struct stat program;
        if (!lstat(PLAYER, &program) && S_ISLNK(program.st_mode)) {
            pid_t attach = fork();
            if (!attach) {
                execl(ATTACH, "bird-scope", "part", "mpv", (char *)NULL);
                _exit(127);
            }
            if (attach > 0)
                waitpid(attach, NULL, 0);
        }
        execl(PLAYER, "mpv", "--no-config", "--no-video", "--no-terminal", "--ao=pulse", "--volume=55",
              "--shuffle", "--loop-playlist=inf", "--", MUSIC, (char *)NULL);
        _exit(127);
    }
    player = pid > 0 ? pid : 0;
}

/* ---- our own samples ---- */

static void on_made(pa_stream *s, void *unused)
{
    (void)unused;
    if (pa_stream_get_state(s) == PA_STREAM_READY)
        pa_stream_disconnect(s);
}

/* A stream that the sound process is still making can't be ended yet, and would stay there
 * silent until we end. The press that starts a game is such a moment: ended once it is made. */
static void close_stream(pa_stream **which)
{
    pa_stream *s = *which;
    if (!s)
        return;
    *which = NULL;
    pa_stream_set_write_callback(s, NULL, NULL);
    pa_stream_set_state_callback(s, NULL, NULL);
    if (pa_stream_disconnect(s))
        pa_stream_set_state_callback(s, on_made, NULL);
    pa_stream_unref(s);
}

/* The sound process takes turns of tlength less two minreq. All in bytes. */
static void open_stream(pa_stream **which, const char *name, uint32_t turn, uint32_t ahead, uint32_t begin,
                        pa_stream_request_cb_t on_room, pa_stream_notify_cb_t on_state)
{
    static const pa_sample_spec spec = { PA_SAMPLE_S16LE, TUNE_RATE, 2 };
    const pa_buffer_attr buffer = { .maxlength = (uint32_t)-1, .tlength = 2 * ahead + turn, .prebuf = begin,
                                    .minreq = ahead, .fragsize = (uint32_t)-1 };
    if (*which || !ready || !(*which = pa_stream_new(context, name, &spec, NULL)))
        return;
    pa_stream_set_write_callback(*which, on_room, NULL);
    pa_stream_set_state_callback(*which, on_state, NULL);
    if (pa_stream_connect_playback(*which, NULL, &buffer, 0, NULL, NULL))
        close_stream(which);
}

static void on_song_room(pa_stream *s, size_t bytes, void *unused)
{
    (void)unused;
    while (bytes >= 4) {
        void *block;
        size_t some = bytes;
        if (pa_stream_begin_write(s, &block, &some) || some < 4 || some > bytes)
            return;
        some &= ~(size_t)3;
        if (theirs)
            look_tune_play(&look_song, theirs, block, (uint32_t)(some / 4));
        else
            tune_play(&tune, block, (uint32_t)(some / 4));
        if (pa_stream_write(s, block, some, NULL, 0, PA_SEEK_RELATIVE))
            return;
        bytes -= some;
    }
}

/* Turns of 21 ms beside clicks, so that the first one after a rest is as soon as the others were in one
 * stream; without clicks 43 ms, the longest the sound process has. */
static void open_song(void)
{
    uint32_t turn = clicks ? 1024 * 4 : 2048 * 4;
    open_stream(&song, "menu music", turn, TUNE_RATE * 4 / 2, turn, on_song_room, NULL);
}

/* From where the sound process reads now, over the rest of an earlier one. It plays whole turns only, so
 * silence comes after: the longest turn there is. All in one piece, or a turn could fall in between. */
static void play_click(void)
{
    size_t left = (click.length - click.at + 2048U) * 4;
    pa_seek_mode_t where = PA_SEEK_RELATIVE_ON_READ;
    if (!presses || click.at >= click.length || pa_stream_get_state(presses) != PA_STREAM_READY)
        return;
    while (left) {
        void *block;
        size_t some = left;
        if (pa_stream_begin_write(presses, &block, &some) || some < 4 || some > left)
            return;
        some &= ~(size_t)3;
        for (int16_t *out = block, *end = out + some / 2; out < end; out += 2)
            out[0] = out[1] = (int16_t)click_sample(&click);
        if (pa_stream_write(presses, block, some, NULL, 0, where))
            return;
        left -= some;
        where = PA_SEEK_RELATIVE;
    }
}

static void on_presses(pa_stream *s, void *unused)
{
    (void)s, (void)unused;
    play_click();
}

static void pause_presses(bool now)
{
    pa_operation *o;
    if (!presses || pausing == now)
        return;
    pausing = now;
    if ((o = pa_stream_cork(presses, now, NULL, NULL)))
        pa_operation_unref(o);
}

/* Turns of 5 ms: heard with the press. */
static void open_presses(void)
{
    if (!presses)
        pausing = false;
    open_stream(&presses, "menu", 256 * 4, TUNE_RATE * 4, 4, NULL, on_presses);
}

static void close_streams(void)
{
    close_stream(&song);
    close_stream(&presses);
}

static bool may_play(void) { return music && !kept && !unheard; }

static void on_idle(pa_mainloop_api *a, pa_time_event *e, const struct timeval *tv, void *unused)
{
    (void)a, (void)e, (void)tv, (void)unused;
    unheard = unheard || quiet;
    click.at = click.length = 0; /* one that still waits for the sound process comes too late */
    if (may_play()) {
        pause_presses(true); /* the sound device stays open anyway */
    } else {
        stop_player();
        close_streams();
    }
    note_level();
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

/* ---- can the music be heard? ---- */

static void level_is(bool nothing)
{
    bool was = quiet;
    quiet = nothing;
    if (quiet == unheard)
        return;
    if (!quiet || !menu || asleep) {
        unheard = quiet;
        apply();
    } else if (!was) {
        rest_later(); /* someone may only be passing 0 */
    }
}

static void ask_level(void);

/* Everything the person sees as 0 % counts as 0, as in bird-gain.c. */
static void on_sink(pa_context *c, const pa_sink_info *info, int end, void *unused)
{
    (void)c, (void)unused;
    if (!end && info) {
        level_is(info->mute || (uint64_t)pa_cvolume_max(&info->volume) * 200 < PA_VOLUME_NORM);
        return;
    }
    asking = false;
    if (end < 0)
        level_is(false); /* no answer: rather play for nobody than stay silent */
    if (changed && menu && !asleep)
        ask_level();
}

static void ask_level(void)
{
    pa_operation *o;
    if (!ready || asking)
        return;
    changed = false;
    if (!(o = pa_context_get_sink_info_by_name(context, "@DEFAULT_SINK@", on_sink, NULL)))
        return;
    asking = true;
    pa_operation_unref(o);
}

/* A volume, a mute, a headphone or a headset. While a game has the screen it
 * is only noted, and asked when the menu is back. */
static void on_sound_changed(pa_context *c, pa_subscription_event_type_t type, uint32_t index, void *unused)
{
    (void)c, (void)type, (void)index, (void)unused;
    changed = true;
    if (menu && !asleep)
        ask_level();
}

static void watch_level(void)
{
    pa_operation *o;
    asking = false;
    pa_context_set_subscribe_callback(context, on_sound_changed, NULL);
    if ((o = pa_context_subscribe(context, PA_SUBSCRIPTION_MASK_SINK | PA_SUBSCRIPTION_MASK_SERVER, NULL, NULL)))
        pa_operation_unref(o);
    ask_level();
}

static void apply(void)
{
    if (!menu || asleep) {
        stop_player();
        close_streams();
        click.at = click.length = 0;
        return;
    }
    if (changed)
        ask_level();
    bool ours = may_play();
    if (kept) {
        stop_player();
        if (presses)
            rest_later();
    }
    if (ours && !player && !player_failed && !access(PLAYER, X_OK) && own_music())
        start_player();
    if (ours && !player)
        open_song();
    else
        close_stream(&song);
}

static void heard(char what)
{
    if (what == 'g') {
        menu = false;
        player_failed = false;
        apply();
        note_level();
        return;
    }
    if (what == 'h') {
        menu = true;
        note_look();
        apply();
        return;
    }
    if (look_slot(what) < 0)
        return;
    menu = true; /* only the menu says these */
    apply();
    if (clicks && !asleep) {
        press_start(&click, what, looking ? &look : NULL);
        open_presses();
        play_click();
        pause_presses(false);
        rest_later();
    }
}

/* ---- the menu, standby, the sound process ---- */

static void on_datagram(pa_mainloop_api *a, pa_io_event *e, int fd, pa_io_event_flags_t f, void *unused)
{
    char what;
    (void)a, (void)e, (void)f, (void)unused;
    /* A press right at the wake can be read before the folder's change. */
    if (asleep && access(STANDBY, F_OK))
        asleep = false;
    while (recv(fd, &what, 1, MSG_DONTWAIT) == 1)
        heard(what);
}

static void on_run_changed(pa_mainloop_api *a, pa_io_event *e, int fd, pa_io_event_flags_t f, void *unused)
{
    char events[1024] __attribute__((aligned(8)));
    bool now, other;
    (void)a, (void)e, (void)f, (void)unused;
    while (read(fd, events, sizeof(events)) > 0)
        ;
    now = !access(STANDBY, F_OK);
    other = !access(KEPT, F_OK);
    if (now != asleep || other != kept) {
        asleep = now;
        kept = other;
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
        if (music)
            watch_level();
        apply();
        if (listening)
            note_level();
        if (clicks && click.at < click.length)
            open_presses();
    } else if (state == PA_CONTEXT_FAILED || state == PA_CONTEXT_TERMINATED) {
        ready = false;
        close_streams();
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
        /* After a game a theme runs its own program, bin/menu. */
        found = read(fd, name, sizeof(name) - 1) > 0 && (!strcmp(name, "bird-launcher\n") || !strcmp(name, "menu\n"));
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
    if (n <= 0) {
        unlink(LEVEL);
        return false;
    }
    bool both = !strcmp(text, "both");
    clicks = both || !strcmp(text, "clicks");
    music = both || !strcmp(text, "music");
    if (!clicks)
        unlink(LEVEL);
    return clicks || music;
}

static struct sockaddr_un address = { .sun_family = AF_UNIX };
#define ADDRESS_BYTES ((socklen_t)(offsetof(struct sockaddr_un, sun_path) + sizeof(ADDRESS)))

/* bird-click has the name until the sound process is there to take over. Once
 * it is, ask for it, and look again until it is free. */
static void take_socket(void);

static void on_look(pa_mainloop_api *a, pa_time_event *e, const struct timeval *tv, void *unused)
{
    (void)tv, (void)unused;
    a->time_free(e);
    take_socket();
}

static void on_datagram(pa_mainloop_api *a, pa_io_event *e, int fd, pa_io_event_flags_t f, void *unused);

/* A menu on its way out may have said 'g' before the socket was ours. It is
 * gone within milliseconds, so a second later it no longer runs. */
static void on_second_look(pa_mainloop_api *a, pa_time_event *e, const struct timeval *tv, void *unused)
{
    (void)tv, (void)unused;
    a->time_free(e);
    if (menu && !menu_runs())
        heard('g');
}

static void take_socket(void)
{
    struct timeval tv;
    if (listening)
        return;
    if (!bind(menu_socket, (struct sockaddr *)&address, ADDRESS_BYTES)) {
        listening = true;
        api->io_new(api, menu_socket, PA_IO_EVENT_INPUT, on_datagram, NULL);
        menu = menu_runs();
        if (menu) {
            note_look();
            pa_timeval_add(pa_gettimeofday(&tv), PA_USEC_PER_SEC);
            api->time_new(api, &tv, on_second_look, NULL);
        }
        apply();
        note_level();
        return;
    }
    if (errno != EADDRINUSE)
        exit(1);
    if (ready && !asked)
        asked = sendto(menu_socket, "r", 1, MSG_DONTWAIT, (struct sockaddr *)&address, ADDRESS_BYTES) == 1;
    pa_timeval_add(pa_gettimeofday(&tv), PA_USEC_PER_MSEC * 100);
    api->time_new(api, &tv, on_look, NULL);
}

int main(void)
{
    if (!chosen())
        return 0;
    menu_socket = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    memcpy(address.sun_path + 1, ADDRESS, sizeof(ADDRESS) - 1);
    if (menu_socket < 0)
        return 1;
    pa_mainloop *loop = pa_mainloop_new();
    if (!loop)
        return 1;
    api = pa_mainloop_get_api(loop);
    signal(SIGPIPE, SIG_IGN);
    if (pa_signal_init(api) || !pa_signal_new(SIGCHLD, on_child, NULL))
        return 1;
    int watch = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    if (watch >= 0 && inotify_add_watch(watch, RUN, IN_CREATE | IN_DELETE | IN_MOVED_TO | IN_MOVED_FROM) >= 0)
        api->io_new(api, watch, PA_IO_EVENT_INPUT, on_run_changed, NULL);
    asleep = !access(STANDBY, F_OK);
    kept = !access(KEPT, F_OK);
    connect_sound();
    take_socket();
    int result = 0;
    pa_mainloop_run(loop, &result);
    stop_player();
    return result;
}
