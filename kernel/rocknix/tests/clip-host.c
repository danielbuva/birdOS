/* SPDX-License-Identifier: GPL-2.0 */
/* Fills a clip's ring the way the recorder does, with a pretend encoder behind
 * the driver's real register writes (test-clip.py).
 *
 *   clip-host RING STORY     writes the ring, prints one line a picture:
 *                            its time in ns, its number, key or not
 *   clip-host rate           the quality control against a made-up game */
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

#include "bird-clip-put.h"

#define WIDTH 64
#define HEIGHT 48
#define MBS (WIDTH / 16 * HEIGHT / 16)

typedef uint32_t u32;
typedef int32_t s32;

struct ve { u32 reg[0x400]; uint8_t out[65536]; u32 bits, zeros; bool raw; int number; };
static void ve_write(struct ve *ve, u32 reg, u32 value);
static u32 ve_read(struct ve *ve, u32 reg) { return ve->reg[reg / 4]; }
static void ve_wait(struct ve *ve, u32 reg, u32 bits) { (void)ve, (void)reg, (void)bits; }
#include "bird-clip-regs.h"

/* Bits as the encoder writes them: a 3 goes in where a start code would show. */
static void bit(struct ve *ve, u32 on)
{
    if (!(ve->bits % 8))
        ve->out[ve->bits / 8] = 0;
    ve->out[ve->bits / 8] |= on << (7 - ve->bits % 8);
    if (++ve->bits % 8)
        return;
    u32 last = ve->bits / 8 - 1;
    uint8_t byte = ve->out[last];
    if (!ve->raw && ve->zeros >= 2 && byte <= 3) {
        ve->out[last] = 3;
        ve->out[last + 1] = byte;
        ve->bits += 8;
        ve->zeros = 0;
    }
    ve->zeros = byte ? 0 : ve->zeros + 1;
}

static void bits(struct ve *ve, u32 value, u32 count)
{
    while (count--)
        bit(ve, value >> count & 1);
}

static void ue(struct ve *ve, u32 value)
{
    bits(ve, value + 1, 2 * (31 - __builtin_clz(value + 1)) + 1);
}

/* Block `mb` of picture `n`: test-clip.py paints the same. */
static int newest(int n, int mb)
{
    return n - ((n - mb) % MBS + MBS) % MBS;
}

/* Every block whole in an IDR. After that one block a picture, the others
 * repeated from the last, so a lost or swapped reference shows. */
static void picture(struct ve *ve)
{
    bool inter = ve->reg[VE_AVC_PARA0 / 4] & VE_AVC_PARA0_P;
    int n = ve->number, skipped = 0;
    for (int mb = 0; mb < MBS; mb++) {
        if (inter && newest(n, mb) != n) {
            skipped++;
            continue;
        }
        if (inter)
            ue(ve, skipped);
        skipped = 0;
        ue(ve, inter ? 30 : 25);
        while (ve->bits % 8)
            bit(ve, 0);
        for (int i = 0; i < 384; i++)
            bits(ve, (newest(n, mb) * 7 + mb + (i < 256 ? i / 16 * 5 : i)) & 255, 8);
    }
    if (skipped)
        ue(ve, skipped);
    bit(ve, 1);
    while (ve->bits % 8)
        bit(ve, 0);
    ve->reg[VE_AVC_OUT_LENGTH / 4] = ve->bits;
}

static void ve_write(struct ve *ve, u32 reg, u32 value)
{
    ve->reg[reg / 4] = value;
    if (reg == VE_AVC_OUT_OFFSET)
        ve->bits = ve->zeros = 0;
    if (reg == VE_AVC_PARA0) {
        ve->raw = value & VE_AVC_PARA0_NO_EPB;
        ve->zeros = 0;
    }
    if (reg == VE_AVC_TRIGGER && value & VE_AVC_PUT_BITS)
        bits(ve, ve->reg[VE_AVC_BITS / 4], value >> 8);
    if (reg == VE_AVC_TRIGGER && value & VE_AVC_START)
        picture(ve);
}

static struct ve engine;
static u32 frame, now;
static int64_t last_key = -SECOND;

static void show(int n, int64_t at)
{
    static const struct clip_plan plan = { .mbs_x = WIDTH / 16, .mbs_y = HEIGHT / 16, .out_size = 65536 };
    struct bird_clip_picture done = {0};
    if (at - last_key >= SECOND || frame >= BIRD_CLIP_GROUP_MAX) {
        frame = 0;
        last_key = at;
    }
    engine.number = n;
    clip_start(&engine, &plan, &(struct clip_job){ .qp = 28, .frame = frame, .now = now });
    done.size = engine.reg[VE_AVC_OUT_LENGTH / 4] / 8;
    done.idr = !frame;
    memcpy(coded, engine.out, done.size);
    picture_put(&done, at);
    printf("%lld %d %d\n", (long long)at, n, done.idr);
    frame++;
    now ^= 1;
}

/* Silence with a 5 ms burst at each whole second of the clip's clock. */
static void hear(int64_t from, int64_t frames)
{
    static int16_t block[CLIP_RATE][2];
    int64_t first = from / 1000 * CLIP_RATE / 1000000;
    for (int64_t i = 0; i < frames; i++)
        block[i][0] = block[i][1] = (first + i) % CLIP_RATE < 240 ? (i / 12 % 2 ? 20000 : -20000) : 0;
    sound_put(block, frames, from);
}

static int rate(void)
{
    int64_t account = 0, total = 0;
    int qp = QP_FIRST, worst = 0;
    /* 60 seconds of a wild game, then a quiet one. Six steps halve a picture. */
    for (int n = 0; n < 7200; n++) {
        double full = n < 3600 ? 25000 : 3000, size = full;
        for (int q = 28; q < qp; q++)
            size /= 1.122;
        for (int q = 28; q > qp; q--)
            size *= 1.122;
        if (n < 3600) {
            total += size;
            worst = qp > worst ? qp : worst;
        }
        qp = quality(&account, SECOND / 60, size);
    }
    printf("%lld %d %d\n", (long long)(total / 60), worst, qp);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "rate"))
        return rate();
    if (argc != 3)
        return 2;
    const char *story = argv[2];
    int fd = open(argv[1], O_RDWR | O_CREAT | O_TRUNC, 0600);
    if (fd < 0 || ftruncate(fd, sizeof(*ring)))
        return 1;
    ring = mmap(NULL, sizeof(*ring), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (ring == MAP_FAILED)
        return 1;
    ring->magic = CLIP_MAGIC;
    ring->width = WIDTH;
    ring->height = HEIGHT;
    strcpy(ring->path, "/storage/roms/GBA/A Game: \"Two\" (Europe).gba");
    /* Refreshes at 59.73 a second, sound in blocks of 1024. */
    const int64_t beat = 16742706, start = 100 * SECOND;
    int64_t length = !strcmp(story, "short") ? 5 : !strcmp(story, "empty") ? 0 : 100, sounded = start;
    length *= SECOND;
    int n = 0;
    for (int64_t t = 0; t < length; t += beat) {
        int64_t at = start + t;
        /* "still": the last 60 seconds show one picture. "slow": one each 1.5 s,
         * so every one is an IDR. "dense": a picture each refresh fills the ring. */
        bool new = true;
        if (!strcmp(story, "still"))
            new = t < 40 * SECOND;
        if (!strcmp(story, "slow"))
            new = t / (SECOND * 3 / 2) != (t - beat) / (SECOND * 3 / 2) || !t;
        if (new)
            show(n++, at);
        for (; sounded < at && strcmp(story, "silent"); sounded += 1024 * SECOND / CLIP_RATE)
            hear(sounded, 1024);
        atomic_store(&ring->now, at);
    }
    return 0;
}
