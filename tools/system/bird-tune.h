/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The menu's sounds and tune, computed: nothing is recorded or taken from
 * anywhere. The notes below are birdOS's own. 48 kHz, one channel copied to
 * both. No libm and no allocation. */
#ifndef BIRD_TUNE_H
#define BIRD_TUNE_H
#include <stdint.h>

#define TUNE_RATE 48000U
#define TUNE_STEP (TUNE_RATE * 60U / 96U / 2U) /* an eighth note at 96 a minute */

/* MIDI note numbers, 0 is a rest. Eight bars of eight eighths, then round. */
static const uint8_t tune_lead[64] = {
    76, 0, 79, 0, 81, 79, 76, 0,   74, 0, 76, 0, 72, 0, 0, 0,
    69, 0, 72, 0, 76, 74, 72, 0,   74, 0, 71, 0, 67, 0, 0, 0,
    76, 0, 79, 0, 84, 0, 81, 79,   81, 0, 76, 0, 79, 0, 0, 0,
    77, 0, 76, 0, 74, 0, 72, 0,    74, 76, 74, 0, 72, 0, 0, 0,
};
static const uint8_t tune_bass[16] = { /* half a bar each */
    48, 55, 45, 52,  41, 48, 43, 50,  48, 55, 45, 52,  41, 43, 48, 48,
};

/* Frequencies of one octave from middle C, in thousandths of a hertz. */
static inline uint32_t tune_step_of(unsigned note)
{
    static const uint32_t octave[12] = { 261626, 277183, 293665, 311127, 329628, 349228,
                                         369994, 391995, 415305, 440000, 466164, 493883 };
    uint64_t millihertz = octave[note % 12U];
    unsigned at = note / 12U; /* 5 is the octave of middle C */
    millihertz = at >= 5U ? millihertz << (at - 5U) : millihertz >> (5U - at);
    return (uint32_t)((millihertz << 32) / (1000ULL * TUNE_RATE));
}

static inline int tune_triangle(uint32_t phase) /* -32767 to 32767 */
{
    uint32_t half = phase < 0x80000000U ? phase : ~phase;
    return (int)(half >> 15) - 32767;
}

struct tune { uint32_t at, lead_phase, bass_phase; };

/* `frames` more of it, both channels. Quiet enough to talk over: about -20 dB of
 * full scale at its loudest. */
static inline void tune_play(struct tune *t, int16_t *out, uint32_t frames)
{
    while (frames) {
        uint32_t step = t->at / TUNE_STEP, into = t->at % TUNE_STEP, half = t->at % (4U * TUNE_STEP);
        uint32_t run = TUNE_STEP - into < frames ? TUNE_STEP - into : frames;
        unsigned note = tune_lead[step];
        uint32_t lead = note ? tune_step_of(note) : 0, bass = tune_step_of(tune_bass[step / 4U]);
        frames -= run;
        t->at = (t->at + run) % (64U * TUNE_STEP);
        for (; run; run--, into++, half++, out += 2) {
            int level = half < 960U ? (int)half * 2000 / 960 : 2000 - (int)((half - 960U) * 1500U / (4U * TUNE_STEP));
            int v;
            t->bass_phase += bass;
            v = tune_triangle(t->bass_phase) * level >> 15;
            if (lead) {
                /* A soft bell: quick in, slow out. */
                level = into < 480U ? (int)into * 2400 / 480 : 2400 - (int)((into - 480U) * 2000U / TUNE_STEP);
                t->lead_phase += lead;
                v += tune_triangle(t->lead_phase) * level >> 15;
                v += tune_triangle(t->lead_phase * 2U) * (level / 5) >> 15;
            }
            out[0] = out[1] = (int16_t)v;
        }
    }
}

/* A press: one short note, or two for select (up) and back (down). */
struct click { uint32_t at, length, phase; uint8_t first, second; const int16_t *data; };

static inline void click_start(struct click *c, char what)
{
    c->at = 0;
    c->phase = 0;
    c->data = 0;
    if (what == 's')
        c->first = 84, c->second = 91, c->length = TUNE_RATE * 70U / 1000U;
    else if (what == 'b')
        c->first = 84, c->second = 77, c->length = TUNE_RATE * 70U / 1000U;
    else
        c->first = c->second = 88, c->length = TUNE_RATE * 25U / 1000U;
}

static inline int click_sample(struct click *c)
{
    int level;
    if (c->at >= c->length)
        return 0;
    if (c->data) { /* a look's (bird-look-sounds.h), never louder than 8192 */
        level = c->data[c->at++];
        return level > 8192 ? 8192 : level < -8192 ? -8192 : level;
    }
    level = c->at < 48U ? (int)c->at * 4200 / 48
                        : (int)((uint64_t)(c->length - c->at) * 4200U / (c->length - 48U));
    c->phase += tune_step_of(c->at < c->length / 2U ? c->first : c->second);
    c->at++;
    return tune_triangle(c->phase) * level >> 15;
}
#endif
