/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A DS program that keeps its save as a game does, for one kind of save chip
 * (chip-test.py builds one for each). It reads the whole chip when it starts and
 * checks every byte, remembers the turn found there, and each press of A or B writes the
 * next turn over the whole chip, reads it back, and then changes four bytes alone.
 * It never writes over a save it could not read, so that one is left to look at.
 * Screens: blue while it works, grey for an empty chip, green for a good save,
 * red for a bad one. chip-test.py knows the layout.
 *   0 "BSAV"  4 turn  8 turn again, written later  12 found at start (1 empty, 2 good)
 *   13 presses since the start  14 bytes that read back wrong  16 pattern of the turn */
#define R16(a) (*(volatile unsigned short *)(a))
#define R32(a) (*(volatile unsigned *)(a))
#define FLASH (SIZE >= 0x40000)
#define ADDRESS (SIZE == 512 ? 1 : SIZE <= 0x10000 ? 2 : 3)
#define PAGE (SIZE == 512 ? 16 : SIZE == 0x2000 ? 32 : SIZE == 0x10000 ? 128 : 256)
enum { EMPTY = 1, GOOD, BAD };

static unsigned char spi(unsigned char v, int hold)
{
    R16(0x40001A0) = 0xA000 | (hold ? 0x40 : 0);
    R16(0x40001A2) = v;
    while (R16(0x40001A0) & 0x80)
        ;
    v = R16(0x40001A2);
    if (!hold)
        R16(0x40001A0) = 0; /* as games end a command; some emulators wait for it */
    return v;
}

/* A cart with an infrared eye has the chip behind it: a zero comes first. */
static void command(unsigned char c, int hold)
{
#ifdef INFRARED
    spi(0, 1);
#endif
    spi(c, hold);
}

static void at(unsigned char c, unsigned address, int hold)
{
#if SIZE == 512
    c |= address & 0x100 ? 8 : 0;
#endif
    command(c, 1);
    for (int i = ADDRESS - 1; i >= 0; i--)
        spi(address >> 8 * i, i || hold);
}

static void ready(void)
{
    unsigned char s;
    do {
        command(5, 1);
        s = spi(0, 0);
    } while (s & 1);
}

static unsigned char pattern(unsigned turn, unsigned i)
{
    unsigned h = turn * 0x9E3779B1u ^ i * 0x85EBCA6Bu;
    return (h ^ h >> 13) >> 8;
}

static void color(unsigned c)
{
    R16(0x5000000) = c;
    R16(0x5000400) = c;
}

static unsigned char head[16]; /* always written before it is read: nobody clears .bss */

static unsigned char byte(unsigned turn, unsigned i)
{
    return i < 16 ? head[i] : pattern(turn, i);
}

static void word(unsigned at, unsigned v)
{
    for (int i = 0; i < 4; i++)
        head[at + i] = v >> 8 * i;
}

static void page(unsigned turn, unsigned address, unsigned n)
{
#if FLASH && SIZE == 0x40000
    const unsigned char write = 0x0A; /* erases and writes */
#else
    const unsigned char write = 2;
#endif
#if SIZE == 0x80000
    command(6, 0);
    at(0xDB, address & ~255u, 0);
    ready();
#endif
    command(6, 0);
    at(write, address, 1);
    for (unsigned i = 0; i < n; i++)
        spi(byte(turn, address + i), i + 1 < n);
    ready();
}

static unsigned check(unsigned turn)
{
    unsigned wrong = 0;
    at(3, 0, 1);
    for (unsigned i = 0; i < SIZE; i++)
        wrong += spi(0, i + 1 < SIZE) != byte(turn, i);
    return wrong;
}

static int look(unsigned *turn)
{
    unsigned full = 0, zero = 0, wrong = 0;
    at(3, 0, 1);
    for (unsigned i = 0; i < SIZE; i++) {
        unsigned char v = spi(0, i + 1 < SIZE);
        full += v == 0xFF;
        zero += !v;
        if (i < 16)
            head[i] = v;
        if (i == 15)
            *turn = head[4] | head[5] << 8 | head[6] << 16 | (unsigned)head[7] << 24;
        if (i > 15)
            wrong += v != pattern(*turn, i);
    }
    if (full == SIZE || zero == SIZE) {
        *turn = 0;
        return EMPTY;
    }
    for (int i = 0; i < 4; i++)
        wrong += head[i] != "BSAV"[i] || head[8 + i] != head[4 + i];
    return wrong ? BAD : GOOD;
}

static unsigned save(unsigned turn, int found, unsigned presses)
{
    unsigned wrong;
    for (int i = 0; i < 4; i++)
        head[i] = "BSAV"[i];
    word(4, turn);
    word(8, 0);
    head[12] = found;
    head[13] = presses;
    head[14] = head[15] = 0;
#if SIZE == 0x100000
    for (unsigned a = 0; a < SIZE; a += 0x10000) {
        command(6, 0);
        at(0xD8, a, 0);
        ready();
    }
#endif
    for (unsigned a = 0; a < SIZE; a += PAGE)
        page(turn, a, PAGE);
    wrong = check(turn);
    /* Later and alone, as a game marks a save complete. */
    for (int n = 0; n < 40; n++) {
        while (R16(0x4000006) >= 192)
            ;
        while (R16(0x4000006) < 192)
            ;
    }
    word(8, turn);
    head[14] = wrong > 255 ? 255 : wrong;
#if SIZE == 0x100000
    /* This chip can only clear bits without an erase: the first sector again. */
    command(6, 0);
    at(0xD8, 0, 0);
    ready();
    for (unsigned a = 0; a < 0x10000; a += PAGE)
        page(turn, a, PAGE);
#elif SIZE == 0x80000
    page(turn, 0, PAGE);
#else
    page(turn, 8, 8);
#endif
    return wrong + check(turn);
}

__attribute__((section(".start"), naked)) void _start(void)
{
    /* 4 MB of main memory go through the instruction cache, or 1 MB takes a minute. */
    asm("ldr sp,=0x02380000\n"
        "mov r0,#0x3F\n mcr p15,0,r0,c6,c0,0\n"
        "ldr r0,=0x0200002B\n mcr p15,0,r0,c6,c1,0\n"
        "mov r0,#0\n mcr p15,0,r0,c2,c0,0\n mcr p15,0,r0,c3,c0,0\n"
        "mov r0,#2\n mcr p15,0,r0,c2,c0,1\n"
        "mov r0,#0x33\n mcr p15,0,r0,c5,c0,2\n mcr p15,0,r0,c5,c0,3\n"
        "mov r0,#0\n mcr p15,0,r0,c7,c5,0\n"
        "mrc p15,0,r0,c1,c0,0\n orr r0,r0,#0x1000\n orr r0,r0,#1\n mcr p15,0,r0,c1,c0,0\n"
        "b main\n");
}

int main(void)
{
    static const unsigned short shown[] = { 0, 0x3DEF, 0x03E0, 0x001F };
    unsigned turn, presses = 0, held = 1, frame = 0;
    R16(0x4000204) &= ~0x0800; /* the cart belongs to this processor */
    R32(0x4000304) = 0x8203;
    R32(0x4000000) = 0x10000;
    R32(0x4001000) = 0x10000;
    color(0x7C00);
    /* One byte first, as games do: it tells an emulator that has no list what the chip is. */
    at(3, 0, 1);
    spi(0, 0);
    int found = look(&turn), state = found;
    for (;;) {
        while (R16(0x4000006) >= 192)
            ;
        while (R16(0x4000006) < 192)
            ;
        color(shown[state]);
        unsigned a = (~R16(0x4000130) & 3) != 0; /* A or B: whichever way round a pad has them */
        frame += frame < 100;
#ifdef BY_ITSELF /* without a pad: one press after a second */
        a = frame == 60;
#endif
        if (a && !held && state != BAD) {
            color(0x7C00);
            presses++;
            turn++;
            state = save(turn, found, presses) ? BAD : GOOD;
        }
        held = a;
    }
}
