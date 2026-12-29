// SPDX-License-Identifier: GPL-2.0-or-later
// Play silence through SDL2. Report the frames the client took each 100 ms.
#include <SDL2/SDL.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdatomic.h>
#include <string.h>
#include <time.h>

static atomic_uint frames;
static void feed(void *cookie, Uint8 *b, int len)
{
    (void)cookie;
    memset(b, 0, len);
    atomic_fetch_add_explicit(&frames, len / 4, memory_order_relaxed);
}

static unsigned ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (unsigned)(t.tv_sec * 1000 + t.tv_nsec / 1000000);
}

static unsigned char blank[8192];

int main(int argc, char **argv)
{
    if (argc != 5)
        return 2;
    bool queue = !strcmp(argv[1], "queue");
    int rate = atoi(argv[2]), period = atoi(argv[3]), duration = atoi(argv[4]);
    if ((!queue && strcmp(argv[1], "callback")) || rate < 8000 || rate > 96000 ||
        period < 128 || period > 2048 || duration < 600 || duration > 60000)
        return 2;

    unsigned start = ms();
    setbuf(stdout, NULL);
    if (SDL_Init(SDL_INIT_AUDIO) != 0)
        goto failed;
    printf("init %s %u\n", SDL_GetCurrentAudioDriver(), ms() - start);
    SDL_AudioSpec want = { .freq = rate, .format = AUDIO_S16SYS, .channels = 2,
                           .samples = period, .callback = queue ? NULL : feed };
    SDL_AudioSpec got;
    SDL_AudioDeviceID audio = SDL_OpenAudioDevice(NULL, 0, &want, &got, 0);
    if (!audio)
        goto failed;
    int bytes = got.samples * 4;
    if (got.format != AUDIO_S16SYS || got.channels != 2 || got.freq != rate ||
        bytes <= 0 || (size_t)bytes > sizeof(blank))
        return 3;
    printf("open %d %u %u\n", got.freq, got.samples, ms() - start);
    unsigned sent = 0, previous = 0;
    unsigned origin = ms(), mark = 100;
    bool paused = true;
    for (;;) {
        unsigned n;
        if (queue) {
            unsigned waiting = SDL_GetQueuedAudioSize(audio);
            if (waiting > sent || waiting % 4)
                return 4;
            n = (sent - waiting) / 4;
            while (waiting < 3u * bytes) {
                if (SDL_QueueAudio(audio, blank, bytes))
                    goto failed;
                sent += bytes;
                waiting += bytes;
            }
        } else
            n = atomic_load_explicit(&frames, memory_order_relaxed);
        if (paused) {
            paused = false;
            SDL_PauseAudioDevice(audio, 0);
        }
        unsigned now = ms() - origin;
        if (now >= mark) {
            printf("at %u %u %u\n", now, n, n - previous);
            previous = n;
            mark += 100;
        }
        if (now >= (unsigned)duration)
            break;
        SDL_Delay(2);
    }
    SDL_CloseAudioDevice(audio);
    SDL_Quit();
    printf("done %u\n", ms() - start);
    return 0;
failed:
    fprintf(stderr, "SDL2 %s\n", SDL_GetError());
    return 1;
}
