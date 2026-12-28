/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A look's own tune (docs/FRONTENDS.md, A look's tune): notes and the names of
 * our instruments, nothing recorded. tools/look/tunes.py writes it, themes.py
 * puts it behind the look's sounds in Bird/state/menu-sounds, and bird-chime
 * plays it where it would play bird-tune.h. A few hundred bytes, no player and
 * no decoding. 48 kHz, one channel copied to both. No libm, no allocation. */
#ifndef BIRD_LOOK_TUNE_H
#define BIRD_LOOK_TUNE_H
#include <stdint.h>

#define LOOK_STEPS 128U
#define LOOK_PARTS 3U   /* lead, second, bass */

/* All bytes, so it may lie at any even place. */
struct look_tune {
    char magic[4];                  /* "TUN1" */
    uint8_t beats;                  /* a minute, 40 to 220; a step is half a beat */
    uint8_t steps;                  /* 8 to 128, then round */
    uint8_t voice[LOOK_PARTS];
    uint8_t spare[3];               /* 0 */
    uint8_t note[LOOK_PARTS][LOOK_STEPS]; /* MIDI 24 to 108; 0 lets it ring, 1 damps it */
    uint8_t tap[LOOK_STEPS];        /* 0 none, 1 tick, 2 thump, 3 brush */
};

/* What an instrument is: a wave, two partials beside it, and how it comes and goes. */
struct look_voice {
    uint8_t wave;                   /* 0 round (near a sine), 1 triangle, 2 soft square */
    uint16_t ratio2, ratio3;        /* of the note, in 256ths */
    uint8_t amount2, amount3;       /* of the note, in 256ths */
    uint8_t attack_ms;
    uint8_t fade;                   /* falls to 1/e in 2^fade samples */
    uint8_t stays;                  /* what it falls to, in 256ths; 0 dies away */
    uint16_t loud;                  /* loudest, of 32767 */
};

#define LOOK_VOICES 11U
static const struct look_voice look_voices[LOOK_VOICES] = {
    /*            wave ratio2 ratio3  a2  a3 attack fade stays loud */
    /* 0 none   */ { 0,    0,    0,    0,   0,  1,  11,   0,    0 },
    /* 1 bell   */ { 0,  768, 1083,   48,  16,  3,  14,   0, 2100 },
    /* 2 glass  */ { 0,  707, 1382,   56,  22,  2,  15,   0, 1800 },
    /* 3 pluck  */ { 1,  512,  768,   40,   0,  2,  13,   0, 2400 },
    /* 4 flute  */ { 0,  512,  768,   30,  10, 40,  13, 190, 1700 },
    /* 5 chip   */ { 2,  512,    0,    0,   0,  2,  13,  90, 1100 },
    /* 6 organ  */ { 0,  512,  768,  110,  56, 15,  12, 200, 1300 },
    /* 7 mallet */ { 0,  998, 2355,   60,  12,  2,  12,   0, 2600 },
    /* 8 pad    */ { 1,  257,  512,  200,  20, 180, 14, 180,  900 },
    /* 9 deep   */ { 0,  512,    0,   36,   0, 12,  14, 120, 2300 },
    /* 10 reed  */ { 1,  258,  768,  190,  90, 30,  13, 210,  850 },
};

struct look_part { uint32_t phase[3]; int32_t level; int rising; uint32_t step_of; int held; };
struct look_song {
    uint32_t at;                    /* samples into the loop */
    struct look_part part[LOOK_PARTS];
    uint32_t tap_age, noise, thump; /* the tap now sounding */
    uint8_t tap;
    int last_noise;
};

static inline int look_tune_good(const struct look_tune *t)
{
    static const char magic[] = "TUN1";
    for (int i = 0; i < 4; i++)
        if (t->magic[i] != magic[i])
            return 0;
    if (t->beats < 40U || t->beats > 220U || t->steps < 8U || t->steps > LOOK_STEPS)
        return 0;
    for (unsigned p = 0; p < LOOK_PARTS; p++) {
        if (t->voice[p] >= LOOK_VOICES)
            return 0;
        for (unsigned i = 0; i < LOOK_STEPS; i++)
            if (t->note[p][i] > 108U || (t->note[p][i] > 1U && t->note[p][i] < 24U))
                return 0;
    }
    return 1;
}

static inline uint32_t look_step_samples(const struct look_tune *t)
{
    return 48000U * 60U / t->beats / 2U;
}

static inline int look_wave(unsigned wave, uint32_t phase) /* -32767 to 32767 */
{
    if (wave == 1U)
        return tune_triangle(phase);
    int x = (int)(phase >> 16) - 32768, size = x < 0 ? -x : x;
    if (wave == 2U) { /* a square with sloped sides */
        int edge = (size - 16384) * 8;
        return edge > 16383 ? 16383 : edge < -16383 ? -16383 : edge;
    }
    int y = (x * (32768 - size)) >> 13; /* two parabolas: near a sine */
    return y > 32767 ? 32767 : y < -32767 ? -32767 : y;
}

static inline void look_note(struct look_part *p, unsigned note)
{
    if (note == 1U) {
        p->held = 0;
        p->rising = 0;
    } else if (note) {
        p->step_of = tune_step_of(note);
        p->held = 1;
        p->rising = 1;
    }
}

#define LOOK_FULL (1 << 24)

static inline int look_part_sample(struct look_part *p, const struct look_voice *v)
{
    if (p->rising) {
        p->level += LOOK_FULL / (int)(v->attack_ms * 48U);
        if (p->level >= LOOK_FULL) {
            p->level = LOOK_FULL;
            p->rising = 0;
        }
    } else if (p->held) {
        p->level -= (p->level - (int32_t)v->stays * (LOOK_FULL >> 8)) >> v->fade;
    } else {
        p->level -= p->level >> 11; /* damped: gone in some tens of ms */
    }
    if (p->level < 2048 && !p->rising)
        return 0;
    p->phase[0] += p->step_of;
    p->phase[1] += (uint32_t)((uint64_t)p->step_of * v->ratio2 >> 8);
    p->phase[2] += (uint32_t)((uint64_t)p->step_of * v->ratio3 >> 8);
    int sum = look_wave(v->wave, p->phase[0]);
    if (v->amount2)
        sum += look_wave(0, p->phase[1]) * v->amount2 >> 8;
    if (v->amount3)
        sum += look_wave(0, p->phase[2]) * v->amount3 >> 8;
    sum = sum * 256 / (256 + v->amount2 + v->amount3);
    return (sum * (int)(p->level >> 10) >> 14) * v->loud >> 15;
}

static inline int look_tap_sample(struct look_song *s)
{
    uint32_t age = s->tap_age;
    uint32_t length = s->tap == 1U ? 900U : s->tap == 2U ? 5200U : 3600U;
    if (!s->tap || age >= length)
        return 0;
    s->tap_age++;
    int fall = (int)((length - age) * 256U / length);
    fall = fall * fall >> 8;
    if (s->tap == 2U) { /* a low note that drops */
        s->thump += tune_step_of(33) + (uint32_t)((uint64_t)tune_step_of(45) * (uint32_t)fall >> 8);
        int rise = age < 96U ? (int)age : 96;
        return look_wave(0, s->thump) * fall / 256 * rise / 96 * 1800 >> 15;
    }
    s->noise ^= s->noise << 13;
    s->noise ^= s->noise >> 17;
    s->noise ^= s->noise << 5;
    int raw = (int)(s->noise >> 17) - 16384, high = raw - s->last_noise;
    s->last_noise = raw;
    if (s->tap == 1U)
        return high * fall / 256 * 700 >> 15;
    int swell = age < 1200U ? (int)(age * 256U / 1200U) : 256;
    return raw * fall / 256 * swell / 256 * 900 >> 15;
}

/* `frames` more of it, both channels. */
static inline void look_tune_play(struct look_song *s, const struct look_tune *t, int16_t *out, uint32_t frames)
{
    uint32_t each = look_step_samples(t), whole = each * t->steps;
    if (s->at >= whole)
        s->at = 0;
    if (!s->noise)
        s->noise = 0x6b697264U;
    for (; frames; frames--, out += 2) {
        if (!(s->at % each)) {
            uint32_t step = s->at / each;
            for (unsigned p = 0; p < LOOK_PARTS; p++)
                look_note(&s->part[p], t->note[p][step]);
            if (t->tap[step]) {
                s->tap = t->tap[step];
                s->tap_age = 0;
            }
        }
        int v = look_tap_sample(s);
        for (unsigned p = 0; p < LOOK_PARTS; p++)
            if (t->voice[p])
                v += look_part_sample(&s->part[p], &look_voices[t->voice[p]]);
        out[0] = out[1] = (int16_t)(v > 32767 ? 32767 : v < -32767 ? -32767 : v);
        if (++s->at == whole)
            s->at = 0;
    }
}
#endif
