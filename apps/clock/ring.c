#define _GNU_SOURCE
#include "ring.h"
#include "../kit/bird-kit.h"
#include "../../launcher/bird-device-contract.h"
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/un.h>
#include <math.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define RATE 48000
#define PAD BIRD_DEVICE_INPUT_NODE     /* internal pad also has the motor */
#define VOLUME "/dev/input/event2"      /* gpio-keys-volume */
#define PULSE "unix:/run/0-runtime-dir/pulse/native"

static const char *or(const char *name, const char *fallback)
{
    const char *value = getenv(name);
    return value && *value ? value : fallback;
}

/* ---- The sound ---- */

/* libpulse-simple, loaded only by the process that rings: the clock itself opens
 * without it. Its stable interface, as in pulse/simple.h (LGPL-2.1-or-later). */
struct sample_spec { int format; uint32_t rate; uint8_t channels; };
struct buffer_attr { uint32_t maxlength, tlength, prebuf, minreq, fragsize; };
enum { S16LE = 3, PLAYBACK = 1 };
typedef void *open_stream(const char *server, const char *name, int direction, const char *device,
                          const char *stream, const struct sample_spec *, const void *map,
                          const struct buffer_attr *, int *error);
typedef int write_stream(void *stream, const void *data, size_t bytes, int *error);

/* One second. A bell is a few falling partials, a beep is a soft square. */
static void second(int16_t *out, int sound, bool timer, double loud)
{
    static const double bell[] = { 1, 2.76, 5.4 }, weight[] = { 0.6, 0.28, 0.12 };
    int strikes = sound == SOUND_BELL ? 2 : timer ? 4 : 2;
    int step = RATE / (sound == SOUND_BELL ? 2 : 6);
    for (int i = 0; i < RATE; i++) {
        double value = 0;
        int strike = i / step, at = i % step;
        if (strike < strikes) {
            double t = (double)at / RATE, edge = at < 96 ? at / 96.0 : 1;
            if (sound == SOUND_BELL) {
                double pitch = strike || timer ? 1174.7 : 880;
                for (int k = 0; k < 3; k++)
                    value += weight[k] * sin(2 * M_PI * pitch * bell[k] * t) * exp(-t * (5 + 4 * k));
                double out_edge = step - at < 480 ? (step - at) / 480.0 : 1;
                value *= edge * out_edge;
            } else if (at < step / 2) {
                double out_edge = step / 2 - at < 96 ? (step / 2 - at) / 96.0 : 1;
                value = tanh(3 * sin(2 * M_PI * 1000 * t)) * 0.6 * edge * out_edge;
            }
        }
        out[i] = (int16_t)(value * loud * 30000);
    }
}

static void rumble(int pad, int id)
{
    struct input_event play = { .type = EV_FF, .code = (uint16_t)id, .value = 1 };
    if (id >= 0)
        (void)!write(pad, &play, sizeof(play));
}

pid_t sound_start(int sound, bool timer)
{
    pid_t parent = getpid(), pid = fork();
    if (pid)
        return pid;
    prctl(PR_SET_PDEATHSIG, SIGKILL);
    signal(SIGTERM, SIG_DFL);
    if (getppid() != parent)
        _exit(0);
    /* The motor stops by itself when this process and its file are gone. */
    int pad = open(or("CLOCK_MOTOR", PAD), O_RDWR | O_CLOEXEC);
    struct ff_effect effect = { .type = FF_RUMBLE, .id = -1, .replay = { .length = 350 },
                                .u.rumble = { 0xc000, 0x6000 } };
    if (pad < 0 || ioctl(pad, EVIOCSFF, &effect) < 0)
        effect.id = -1;

    static int16_t pcm[RATE];
    const char *file = getenv("CLOCK_SOUND_FILE");      /* tests listen here */
    int out = file ? open(file, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600) : -1;
    void *stream = NULL;
    write_stream *play = NULL;
    if (sound != SOUND_NONE && !file) {
        setenv("PULSE_SERVER", PULSE, 0);
        struct sample_spec spec = { S16LE, RATE, 1 };
        struct buffer_attr buffer = { -1, RATE / 5 * 2, -1, -1, -1 };
        void *library = dlopen("libpulse-simple.so.0", RTLD_NOW);
        open_stream *open_it = library ? (open_stream *)dlsym(library, "pa_simple_new") : NULL;
        play = library ? (write_stream *)dlsym(library, "pa_simple_write") : NULL;
        if (open_it && play)
            stream = open_it(NULL, "Clock", PLAYBACK, NULL, timer ? "Timer" : "Alarm", &spec, NULL,
                             &buffer, NULL);
        if (!stream)
            fputs("clock: no sound, only vibration\n", stderr);
    }
    /* Starts gently, at its loudest after 12 seconds. */
    for (int n = 0;; n++) {
        double loud = n >= 12 ? 1 : 0.2 + 0.8 * n / 12;
        rumble(pad, effect.id);
        if (sound != SOUND_NONE)
            second(pcm, sound, timer, loud);
        if (out >= 0)
            (void)!write(out, pcm, sizeof(pcm));
        if (!stream || play(stream, pcm, sizeof(pcm), NULL) < 0)
            sleep(1);
    }
}

void sound_stop(pid_t sound)
{
    if (sound <= 0)
        return;
    kill(sound, SIGKILL);
    while (waitpid(sound, NULL, 0) < 0 && errno == EINTR) {}
}

/* ---- Over a game, in the menu or asleep ---- */

static volatile sig_atomic_t ended;

static void end(int signal)
{
    (void)signal;
    ended = 1;
}

static bool asleep(void)
{
    char path[256];
    snprintf(path, sizeof(path), "%s/standby.state", or("KIT_RUN", "/run/bird"));
    return !access(path, F_OK);
}

/* Standby mutes the speaker and unmutes it when the lid opens. */
static void quiet(bool on)
{
    setenv("PULSE_SERVER", PULSE, 0);
    pid_t pid = fork();
    if (!pid) {
        const char *pactl = or("CLOCK_PACTL", "pactl");
        execlp(pactl, pactl, "set-sink-mute", "@DEFAULT_SINK@", on ? "1" : "0", (char *)NULL);
        _exit(127);
    }
    for (int i = 0; pid > 0 && i < 150; i++) {
        if (waitpid(pid, NULL, WNOHANG))
            return;
        usleep(20000);
    }
    if (pid > 0) {
        kill(pid, SIGKILL);
        waitpid(pid, NULL, 0);
    }
}

/* One line over the game, the way the volume keys show theirs (bird-fixed-controls.c). */
static void say(const char *text)
{
    char path[256], target[12] = "", message[128];
    snprintf(path, sizeof(path), "%s/osd-target", or("KIT_RUN", "/run/bird"));
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return;
    (void)!read(fd, target, sizeof(target) - 1);
    close(fd);
    if (!strcmp(target, "retroarch\n")) {
        struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons(55355),
                                  .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
        int n = snprintf(message, sizeof(message), "SHOW_MSG %s", text);
        if ((fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0)) >= 0) {
            /* The small player (apps/player) has the speaker to itself, and gives it up for
             * the next five seconds. RetroArch doesn't know the word and needn't. */
            (void)!sendto(fd, "BIRD_SOUND_AWAY", 15, MSG_DONTWAIT, (struct sockaddr *)&to, sizeof(to));
            (void)!sendto(fd, message, n, MSG_DONTWAIT, (struct sockaddr *)&to, sizeof(to));
        }
    } else if (!strcmp(target, "kiosk\n")) {
        static const char name[] = "bird-kiosk-osd";
        struct sockaddr_un to = { .sun_family = AF_UNIX };
        memcpy(to.sun_path + 1, name, sizeof(name) - 1);
        int n = snprintf(message, sizeof(message), "%s\n", text);
        if ((fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0)) >= 0)
            (void)!sendto(fd, message, n, MSG_DONTWAIT, (struct sockaddr *)&to,
                          (socklen_t)(offsetof(struct sockaddr_un, sun_path) + 1 + sizeof(name) - 1));
    }
    if (fd >= 0)
        close(fd);
}

enum answer { UNANSWERED, STOP, LATER };

static enum answer ring(const struct clock_data *data, enum ring what, int64_t when)
{
    char text[96], at[16];
    time_t t = when;
    struct tm tm;
    localtime_r(&t, &tm);
    clock_text(data, at, sizeof(at), tm.tm_hour, tm.tm_min);
    if (what == RING_TIMER)
        snprintf(text, sizeof(text), "%s", kit_word("TIMER DONE. PRESS A VOLUME KEY TO STOP"));
    else
        snprintf(text, sizeof(text), kit_word("ALARM %s. VOL DOWN: STOP, VOL UP: SNOOZE"), at);

    bool was_asleep = asleep();
    int keys = open(or("CLOCK_KEYS", VOLUME), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (keys >= 0)
        ioctl(keys, EVIOCGRAB, 1);
    if (was_asleep)
        quiet(false);
    if (!was_asleep) {
        say(text);
        usleep(30000);          /* until a player that holds the speaker has let go */
    }
    pid_t sound = sound_start(data->sound, what == RING_TIMER);
    enum answer answer = UNANSWERED;
    int64_t end_ms = clock_boot_ms() + (what == RING_TIMER ? 120000 : 300000);
    const char *limit = getenv("CLOCK_RING_MS");
    if (limit)
        end_ms = clock_boot_ms() + atoi(limit);
    int code = 0;
    for (int64_t next = clock_boot_ms() + 3000; !answer && !ended;) {
        int64_t now = clock_boot_ms();
        /* Opening the lid, or closing it, is an answer too. */
        if (now >= end_ms)
            break;
        if (asleep() != was_asleep) {
            answer = STOP;
            break;
        }
        if (!was_asleep && now >= next) {
            say(text);
            next = now + 3000;
        }
        struct pollfd file = { keys, POLLIN, 0 };
        if (poll(&file, 1, 250) <= 0)
            continue;
        struct input_event event;
        ssize_t n;
        while ((n = read(keys, &event, sizeof(event))) == sizeof(event))
            if (!answer && event.type == EV_KEY && event.value == 1 &&
                (event.code == KEY_VOLUMEDOWN || event.code == KEY_VOLUMEUP)) {
                code = event.code;
                answer = what == RING_ALARM && code == KEY_VOLUMEUP ? LATER : STOP;
            }
        if (!n || (n < 0 && errno != EAGAIN)) {
            close(keys);
            keys = -1;
        }
    }
    sound_stop(sound);
    if (was_asleep && asleep()) {
        quiet(true);
        if (!asleep())          /* the lid opened in between */
            quiet(false);
    }
    /* Keep the key until it is up, or its repeats would change the volume. */
    for (int64_t until = clock_boot_ms() + 1000; code && keys >= 0 && clock_boot_ms() < until;) {
        struct pollfd file = { keys, POLLIN, 0 };
        struct input_event event;
        if (poll(&file, 1, 100) > 0)
            while (code && read(keys, &event, sizeof(event)) == sizeof(event))
                if (event.type == EV_KEY && event.code == code && !event.value)
                    code = 0;
    }
    if (keys >= 0)
        close(keys);
    if (answer == LATER)
        say("SNOOZED FOR 9 MINUTES");
    return ended ? STOP : answer;
}

int ring_away(const char *lock)
{
    struct sigaction action = { .sa_handler = end };
    sigaction(SIGTERM, &action, NULL);
    struct clock_data data;
    clock_load(&data);
    int64_t when = 0;
    enum ring what = clock_take(&data, &when);
    bool saved = clock_save(&data);     /* take it off the list before ringing */
    if (what) {
        enum answer answer = ring(&data, what, when);
        if (what == RING_ALARM && answer != STOP && (answer == LATER || data.snoozes < SNOOZES)) {
            data.snoozes = answer == LATER ? 0 : data.snoozes + 1;
            data.snooze = clock_now() + SNOOZE;
        } else {
            data.snoozes = 0;
            if (!answer)
                clock_miss(&data, what, when);
        }
        saved = clock_save(&data);
    }
    if (ended || clock_next(&data) < 0)
        return 0;
    /* A failed folder sync can still leave the next time on the card.
     * Don't start the same alarm over and over if it's the old one. */
    if (!saved) {
        clock_load(&data);
        if (clock_next(&data) <= 0)
            return 1;
    }
    char path[512];
    snprintf(path, sizeof(path), "%s/bin/clock-wait", or("BIRD_APP", "."));
    execl(path, path, lock, (char *)NULL);
    return 1;
}
