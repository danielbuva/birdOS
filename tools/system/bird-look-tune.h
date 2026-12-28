/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A look's own tune (docs/FRONTENDS.md, A look's tune): notes and the names of
 * our instruments, nothing recorded. tools/look/tunes.py writes it, themes.py
 * puts it behind the look's sounds in Bird/state/menu-sounds, and bird-chime
 * plays it where it would play bird-tune.h. A few hundred bytes, no player and
 * no decoding. No libm, no allocation.
 *
 * Made at half the card's 48 kHz, with the sample between two set halfway: these
 * soft instruments have nothing above 12 kHz to lose, and it is half the work.
 * Everything that can be is worked out at a note's start, not for each sample. */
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
    uint8_t fade;                   /* falls to 1/e in 2^fade samples, of 24,000 a second */
    uint8_t stays;                  /* what it falls to, in 256ths; 0 dies away */
    uint16_t loud;                  /* loudest, of 32767 */
};

#define LOOK_VOICES 11U
static const struct look_voice look_voices[LOOK_VOICES] = {
    /*            wave ratio2 ratio3  a2  a3 attack fade stays loud */
    /* 0 none   */ { 0,    0,    0,    0,   0,  1,  11,   0,    0 },
    /* 1 bell   */ { 0,  768, 1083,   48,  16,  3,  13,   0, 2100 },
    /* 2 glass  */ { 0,  707, 1382,   56,  22,  2,  14,   0, 1800 },
    /* 3 pluck  */ { 1,  512,  768,   40,   0,  2,  12,   0, 2400 },
    /* 4 flute  */ { 0,  512,  768,   30,  10, 40,  12, 190, 1700 },
    /* 5 chip   */ { 2,  512,    0,    0,   0,  2,  12,  90, 1100 },
    /* 6 organ  */ { 0,  512,  768,  110,  56, 15,  11, 200, 1300 },
    /* 7 mallet */ { 0,  998, 2355,   60,  12,  2,  11,   0, 2600 },
    /* 8 pad    */ { 1,  257,  512,  200,  20, 180, 13, 180,  900 },
    /* 9 deep   */ { 0,  512,    0,   36,   0, 12,  13, 120, 2300 },
    /* 10 reed  */ { 1,  258,  768,  190,  90, 30,  12, 210,  850 },
};

#define LOOK_RATE 24000U

struct look_part {
    uint32_t phase[3], step[3];
    int32_t level;
    int amount2, amount3, scale;    /* the partials in use, and 2^16 over all of it */
    int rising, held;
};
struct look_song {
    uint32_t at;                    /* samples of 24,000 a second into the loop */
    struct look_part part[LOOK_PARTS];
    uint32_t tap_age, noise, thump; /* the tap now sounding */
    uint8_t tap, owed;              /* owed: the second card sample of `last` */
    int last_noise, last;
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
    return LOOK_RATE * 60U / t->beats / 2U;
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

/* A note starts: its three waves, and which of them lie below half the rate. */
static inline void look_note(struct look_part *p, const struct look_voice *v, unsigned note)
{
    if (note == 1U) {
        p->held = 0;
        p->rising = 0;
    } else if (note) {
        uint32_t step = tune_step_of(note) * 2U;
        uint64_t two = (uint64_t)step * v->ratio2 >> 8, three = (uint64_t)step * v->ratio3 >> 8;
        p->step[0] = step;
        p->step[1] = (uint32_t)two;
        p->step[2] = (uint32_t)three;
        p->amount2 = two < 0x80000000U ? v->amount2 : 0;
        p->amount3 = three < 0x80000000U ? v->amount3 : 0;
        p->scale = (256 << 16) / (256 + p->amount2 + p->amount3);
        p->held = 1;
        p->rising = 1;
    }
}

#define LOOK_FULL (1 << 24)

/* `count` samples of one part added to `mix`. */
static inline void look_part_add(struct look_part *p, const struct look_voice *v, int32_t *mix, uint32_t count)
{
    int32_t level = p->level;
    int rise = LOOK_FULL / (int)(v->attack_ms * (LOOK_RATE / 1000U));
    int32_t floor = p->held ? (int32_t)v->stays * (LOOK_FULL >> 8) : 0;
    unsigned fade = p->held ? v->fade : 10U; /* damped: gone in some tens of ms */
    for (uint32_t i = 0; i < count; i++) {
        if (p->rising) {
            level += rise;
            if (level >= LOOK_FULL) {
                level = LOOK_FULL;
                p->rising = 0;
            }
        } else {
            level -= (level - floor) >> fade;
            if (level < 2048)
                break; /* too faint to hear, until the next note */
        }
        p->phase[0] += p->step[0];
        int sum = look_wave(v->wave, p->phase[0]);
        if (p->amount2) {
            p->phase[1] += p->step[1];
            sum += look_wave(0, p->phase[1]) * p->amount2 >> 8;
        }
        if (p->amount3) {
            p->phase[2] += p->step[2];
            sum += look_wave(0, p->phase[2]) * p->amount3 >> 8;
        }
        sum = (sum >> 2) * p->scale >> 14;
        mix[i] += (sum * (int)(level >> 10) >> 14) * v->loud >> 15;
    }
    p->level = level;
}

static inline int look_tap_sample(struct look_song *s)
{
    uint32_t age = s->tap_age;
    uint32_t length = s->tap == 1U ? 450U : s->tap == 2U ? 2600U : 1800U;
    if (!s->tap || age >= length)
        return 0;
    s->tap_age++;
    int fall = (int)((length - age) * 256U / length);
    fall = fall * fall >> 8;
    if (s->tap == 2U) { /* a low note that drops */
        s->thump += 2U * (tune_step_of(33) + (uint32_t)((uint64_t)tune_step_of(45) * (uint32_t)fall >> 8));
        int rise = age < 48U ? (int)age : 48;
        return ((look_wave(0, s->thump) * fall >> 8) * rise / 48) * 1800 >> 15;
    }
    s->noise ^= s->noise << 13;
    s->noise ^= s->noise >> 17;
    s->noise ^= s->noise << 5;
    int raw = (int)(s->noise >> 17) - 16384, high = raw - s->last_noise;
    s->last_noise = raw;
    if (s->tap == 1U)
        return (high * fall >> 8) * 700 >> 15;
    int swell = age < 600U ? (int)(age * 437U >> 10) : 256;
    return ((raw * fall >> 8) * swell >> 8) * 900 >> 15;
}

#define LOOK_BLOCK 128U

/* `frames` more of it, both channels. */
static inline void look_tune_play(struct look_song *s, const struct look_tune *t, int16_t *out, uint32_t frames)
{
    uint32_t each = look_step_samples(t), whole = each * t->steps;
    if (s->at >= whole)
        s->at = 0;
    if (!s->noise)
        s->noise = 0x6b697264U;
    if (s->owed && frames) {
        out[0] = out[1] = (int16_t)s->last;
        out += 2;
        frames--;
        s->owed = 0;
    }
    while (frames) {
        int32_t mix[LOOK_BLOCK];
        uint32_t step = s->at / each, into = s->at - step * each;
        uint32_t count = (frames + 1U) / 2U;
        count = count > LOOK_BLOCK ? LOOK_BLOCK : count;
        count = count > each - into ? each - into : count; /* up to the next step */
        if (!into) {
            for (unsigned p = 0; p < LOOK_PARTS; p++)
                look_note(&s->part[p], &look_voices[t->voice[p]], t->note[p][step]);
            if (t->tap[step]) {
                s->tap = t->tap[step];
                s->tap_age = 0;
            }
        }
        for (uint32_t i = 0; i < count; i++)
            mix[i] = look_tap_sample(s);
        for (unsigned p = 0; p < LOOK_PARTS; p++)
            if (t->voice[p])
                look_part_add(&s->part[p], &look_voices[t->voice[p]], mix, count);
        for (uint32_t i = 0; i < count; i++) {
            int v = mix[i] > 32767 ? 32767 : mix[i] < -32767 ? -32767 : mix[i];
            out[0] = out[1] = (int16_t)((s->last + v) / 2);
            out += 2;
            s->last = v;
            if (--frames) {
                out[0] = out[1] = (int16_t)v;
                out += 2;
                frames--;
            } else {
                s->owed = 1;
            }
        }
        s->at += count;
        if (s->at >= whole)
            s->at = 0;
    }
}
#endif
