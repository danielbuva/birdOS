// SPDX-License-Identifier: GPL-2.0-or-later
#define _GNU_SOURCE
#include "voice.h"
#include <dlfcn.h>
#include <fcntl.h>
#include <math.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define LETTER_MS 45
#define COMMA_MS 140
#define STOP_MS 260
#define PEAK 7000.0f            /* the menu's own sounds stay under 8192 */
#define ROOM (VOICE_RATE * 6)

/* ---- When each letter comes ---- */

/* The next letter as a plain capital: accents go, anything else is as it is. */
static unsigned next(const char **at)
{
    const unsigned char *s = (const unsigned char *)*at;
    unsigned c = *s++;
    if (c >= 0x80) {
        c &= c >= 0xf0 ? 0x07 : c >= 0xe0 ? 0x0f : 0x1f;
        while ((*s & 0xc0) == 0x80)
            c = c << 6 | (*s++ & 0x3f);
    }
    *at = (const char *)s;
    if (c >= 0xe0 && c <= 0xfe)
        c -= 32;
    if (c >= 0xc0 && c <= 0xdd) {
        static const char plain[] = "AAAAAAACEEEEIIIIDNOOOOOXOUUUUY";
        c = plain[c - 0xc0];
    }
    return c >= 'a' && c <= 'z' ? c - 32 : c;
}

static int rest(unsigned c)
{
    return c == '.' || c == '!' || c == '?' ? STOP_MS : c == ',' || c == ':' || c == '\n' ? COMMA_MS : 0;
}

int voice_time(const char *text, int n)
{
    int ms = 0;
    while (*text && n > 0) {
        unsigned c = next(&text);
        ms += rest(c);
        if (c != '\n') {
            ms += LETTER_MS;
            n--;
        }
    }
    return ms;
}

/* ---- The chirps ---- */

static const struct {
    float pitch, ms, bend, second, third, wobble, wobbles, attack;
} voices[VOICE_COUNT] = {
    { 1250, 42, 1.35f, 0.18f, 0, 0, 0, 4 },          /* 1, chirp: high and quick */
    { 760, 60, 1.12f, 0.06f, 0, 0, 0, 12 },          /* 2, peep: round and soft */
    { 470, 72, 0.86f, 0.35f, 0.15f, 0.04f, 32, 8 },  /* 3, coo: low, with a warble */
};

/* Vowels sit where they do in a mouth, the other letters around them. */
static int semitones(unsigned c)
{
    switch (c) {
    case 'A': return 0;
    case 'E': return 3;
    case 'I': return 6;
    case 'O': return -3;
    case 'U': return -5;
    default: return (int)(c * 5 % 9) - 4;
    }
}

static bool sounds(unsigned c)
{
    return (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9');
}

int voice_render(int voice, enum voice_mood mood, const char *text, int16_t *out, int room)
{
    int which = voice >= 1 && voice <= VOICE_COUNT ? voice - 1 : 0;
    const char *at = text;
    int ms = 0, end = 0;
    memset(out, 0, (size_t)room * sizeof(*out));
    while (*at) {
        unsigned c = next(&at);
        ms += rest(c);
        if (c == '\n')
            continue;
        if (sounds(c)) {
            /* The last letter before a "!" or "?" goes up. */
            const char *after = at;
            unsigned follows = *after ? next(&after) : 0;
            bool up = follows == '!' || follows == '?';
            float pitch = voices[which].pitch * powf(2, (float)(semitones(c) + (mood == VOICE_GLAD ? 3 : 0) + (up ? 4 : 0)) / 12);
            float bend = voices[which].bend * (mood == VOICE_GLAD ? 1.08f : 1) * (up ? 1.2f : 1);
            int from = ms * (VOICE_RATE / 1000), length = (int)(voices[which].ms * (VOICE_RATE / 1000));
            int attack = (int)(voices[which].attack * (VOICE_RATE / 1000));
            float phase = 0;
            for (int i = 0; i < length && from + i < room; i++) {
                float along = (float)i / (float)length;
                float wobble = 1 + voices[which].wobble * sinf(6.2831853f * voices[which].wobbles * (float)i / VOICE_RATE);
                phase += 6.2831853f * pitch * (1 + (bend - 1) * along) * wobble / VOICE_RATE;
                float loud = i < attack ? (float)i / (float)attack
                                        : 0.5f + 0.5f * cosf(3.1415927f * (float)(i - attack) / (float)(length - attack));
                float wave = (sinf(phase) + voices[which].second * sinf(2 * phase) + voices[which].third * sinf(3 * phase)) /
                             (1 + voices[which].second + voices[which].third);
                int sum = out[from + i] + (int)(PEAK * loud * wave);
                out[from + i] = (int16_t)(sum > PEAK ? PEAK : sum < -PEAK ? -PEAK : sum);
                if (from + i >= end)
                    end = from + i + 1;
            }
        }
        ms += LETTER_MS;
    }
    return end;
}

/* ---- Playing, on a thread of its own ---- */

struct sample_spec { int format; uint32_t rate; uint8_t channels; };
struct buffer_attr { uint32_t maxlength, tlength, prebuf, minreq, fragsize; };
typedef void *open_stream(const char *, const char *, int, const char *, const char *, const struct sample_spec *,
                          const void *, const struct buffer_attr *, int *);
typedef int write_stream(void *, const void *, size_t, int *);
typedef int flush_stream(void *, int *);

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t wake = PTHREAD_COND_INITIALIZER;
static int16_t *said;
static int length;
static unsigned turn;           /* one more for every say and hush */
static int64_t began;

static int64_t now_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void *player(void *unused)
{
    void *library = dlopen("libpulse-simple.so.0", RTLD_NOW), *stream = NULL;
    open_stream *open_it = library ? (open_stream *)dlsym(library, "pa_simple_new") : NULL;
    write_stream *write_it = library ? (write_stream *)dlsym(library, "pa_simple_write") : NULL;
    flush_stream *flush = library ? (flush_stream *)dlsym(library, "pa_simple_flush") : NULL;
    unsigned done = 0;
    (void)unused;
    if (!open_it || !write_it || !flush)
        return NULL;
    for (;;) {
        pthread_mutex_lock(&lock);
        while (turn == done)
            pthread_cond_wait(&wake, &lock);
        done = turn;
        pthread_mutex_unlock(&lock);
        if (stream)
            flush(stream, NULL);
        for (;;) {
            int16_t part[VOICE_RATE / 100];
            if (!stream) {
                struct sample_spec spec = { 3 /* S16LE */, VOICE_RATE, 1 };
                struct buffer_attr buffer = { -1, VOICE_RATE / 1000 * 2 * 60, -1, -1, -1 };
                stream = open_it(NULL, "Welcome", 1 /* playback */, NULL, "Voice", &spec, NULL, &buffer, NULL);
            }
            pthread_mutex_lock(&lock);
            /* Where the text is by now, so a late stream joins in instead of starting over. */
            static int from;
            static unsigned of;
            if (of != done) {
                of = done;
                from = (int)(now_ms() - began) * (VOICE_RATE / 1000);
            }
            int count = turn != done || from >= length ? 0 : length - from;
            if (count > VOICE_RATE / 100)
                count = VOICE_RATE / 100;
            if (count && stream) {
                memcpy(part, said + from, (size_t)count * sizeof(*part));
                from += count;
            }
            pthread_mutex_unlock(&lock);
            if (!count)
                break;
            if (!stream) {          /* not up yet: ask again while there is something to say */
                usleep(100000);
                pthread_mutex_lock(&lock);
                from = (int)(now_ms() - began) * (VOICE_RATE / 1000);
                pthread_mutex_unlock(&lock);
            } else if (write_it(stream, part, (size_t)count * sizeof(*part), NULL) < 0)
                break;
        }
    }
}

void voice_say(int voice, enum voice_mood mood, const char *text)
{
    static bool started;
    const char *file = getenv("WELCOME_SOUND_FILE");    /* tests listen here */
    if (!said && !(said = malloc(ROOM * sizeof(*said))))
        return;
    pthread_mutex_lock(&lock);
    length = voice_render(voice, mood, text, said, ROOM);
    began = now_ms();
    turn++;
    pthread_cond_signal(&wake);
    pthread_mutex_unlock(&lock);
    if (file) {
        int fd = open(file, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
        if (fd >= 0) {
            (void)!write(fd, said, (size_t)length * sizeof(*said));
            close(fd);
        }
    } else if (!started) {
        pthread_t thread;
        setenv("PULSE_SERVER", "unix:/run/0-runtime-dir/pulse/native", 0);
        started = !pthread_create(&thread, NULL, player, NULL);
    }
}

void voice_hush(void)
{
    pthread_mutex_lock(&lock);
    turn++;
    length = 0;
    pthread_cond_signal(&wake);
    pthread_mutex_unlock(&lock);
}
