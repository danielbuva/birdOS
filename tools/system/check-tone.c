/* Is a tone still whole at the other end? Uses Pulse's simple client.
 *   check-tone play SINK SECONDS       440 Hz, peak 12000
 *   check-tone record SOURCE SECONDS   prints peak=, gaps=, jumps= and hz=
 * A gap is over 1 ms of near silence. A jump is a step no such tone makes. */
#include <pulse/error.h>
#include <pulse/simple.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define RATE 48000
#define BLOCK 480
/* Each sample of a sine follows from the last two: 2 cos(2 pi 440 / 48000). */
#define TURN 1.996683633228057

int main(int argc, char **argv)
{
    static const pa_sample_spec spec = { PA_SAMPLE_S16LE, RATE, 2 };
    static short b[BLOCK * 2];
    int e = 0, x, last = 0, step = 0;
    double now = 0, before = -690.7683235148, next;
    long t = 0, first = -1, quiet = 0, gaps = 0, jumps = 0, peak = 0, cycles = 0;
    if (argc != 4)
        return 2;
    int play = !strcmp(argv[1], "play"), blocks = atoi(argv[3]) * (RATE / BLOCK);
    pa_simple *p = pa_simple_new(NULL, "check-tone", play ? PA_STREAM_PLAYBACK : PA_STREAM_RECORD, argv[2],
                                 "tone", &spec, NULL, NULL, &e);
    if (!p)
        return printf("%s: %s\n", argv[1], pa_strerror(e)), 1;
    while (blocks--) {
        for (int i = 0; play && i < BLOCK; i++) {
            b[2 * i] = b[2 * i + 1] = (short)now;
            next = TURN * now - before;
            before = now;
            now = next;
        }
        if ((play ? pa_simple_write(p, b, sizeof(b), &e) : pa_simple_read(p, b, sizeof(b), &e)) < 0)
            return printf("%s: %s\n", argv[1], pa_strerror(e)), 1;
        for (int i = 0; !play && i < BLOCK; i++, t++) {
            x = b[2 * i];
            peak = abs(x) > peak ? abs(x) : peak;
            if (first < 0 && abs(x) > 100)
                first = t;
            if (first >= 0) {
                quiet = abs(x) < 20 ? quiet + 1 : 0;
                gaps += quiet == RATE / 1000;
                /* A 440 Hz sine bends by at most peak * (2 pi 440 / 48000)^2 a sample. */
                jumps += t > first + BLOCK && abs(x - last - step) > peak / 50 + 8;
                cycles += last < 0 && x >= 0;
            }
            step = x - last;
            last = x;
        }
    }
    if (!play)
        printf("peak=%ld gaps=%ld jumps=%ld hz=%.0f\n", peak, gaps, jumps,
               first < 0 ? 0 : (double)cycles * RATE / (double)(t - first));
    return 0;
}
