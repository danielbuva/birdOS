/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A look's own sounds (docs/FRONTENDS.md, A look's sounds): data only, played by
 * our two players. themes.py makes the one file, Bird/state/menu-sounds, from
 * the look's WAVs when the look is chosen. It is played only while that look's
 * menu says it is the one on the screen. No libc. */
#ifndef BIRD_LOOK_SOUNDS_H
#define BIRD_LOOK_SOUNDS_H
#include "bird-tune.h"
#include "bird-look-tune.h"

#define LOOK_SOUNDS 9U            /* move open back value error extra1 to 4 */
#define LOOK_SAMPLES 65536U       /* all of them together: 128 KB */
#define LOOK_PEAK 8192

struct look_sounds {
    char magic[8], name[24];      /* "BSOUNDS1", the look's name */
    uint32_t count[LOOK_SOUNDS];  /* samples of each, 0: ours */
    int16_t samples[LOOK_SAMPLES];
    struct look_tune room;        /* the tune lies behind the last sample used */
};

/* Which of the nine a press is, or -1. */
static inline int look_slot(char what)
{
    static const char names[] = "msbve1234";
    for (int i = 0; names[i]; i++)
        if (names[i] == what)
            return i;
    return -1;
}

/* The file of `bytes` is whole and is the sounds of the menu whose marker (its
 * name and a newline, nothing for ours) this is. */
static inline int look_sounds_good(const struct look_sounds *s, long bytes, const char *marker, long length)
{
    static const char magic[] = "BSOUNDS1";
    uint32_t total = 0;
    long head = (long)__builtin_offsetof(struct look_sounds, samples), n = 0;
    if (bytes < head)
        return 0;
    for (int i = 0; i < 8; i++)
        if (s->magic[i] != magic[i])
            return 0;
    while (n < 24 && s->name[n])
        n++;
    if (!n || n == 24 || length != n + 1 || marker[n] != '\n')
        return 0;
    for (long i = 0; i < n; i++)
        if (s->name[i] != marker[i])
            return 0;
    for (unsigned i = 0; i < LOOK_SOUNDS; i++) {
        if (s->count[i] > LOOK_SAMPLES - total)
            return 0;
        total += s->count[i];
    }
    return bytes == head + 2L * total || bytes == head + 2L * total + (long)sizeof(struct look_tune);
}

/* The tune of a file that look_sounds_good took, or none. */
static inline const struct look_tune *look_sounds_tune(const struct look_sounds *s, long bytes)
{
    uint32_t total = 0;
    for (unsigned i = 0; i < LOOK_SOUNDS; i++)
        total += s->count[i];
    long end = (long)__builtin_offsetof(struct look_sounds, samples) + 2L * total;
    const struct look_tune *t = (const struct look_tune *)((const uint8_t *)s + end);
    return bytes == end + (long)sizeof(*t) && look_tune_good(t) ? t : 0;
}

/* A press: the look's sound if `s` has one, else ours. */
static inline void press_start(struct click *c, char what, const struct look_sounds *s)
{
    int slot = look_slot(what);
    click_start(c, what == 'e' ? 'b' : what);
    if (s && slot >= 0 && s->count[slot]) {
        uint32_t from = 0;
        for (int i = 0; i < slot; i++)
            from += s->count[i];
        c->data = s->samples + from;
        c->length = s->count[slot];
    }
}
#endif
