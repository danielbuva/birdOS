/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdint.h>
#define REG16(addr) (*(volatile uint16_t *)(addr))
#define REG32(addr) (*(volatile uint32_t *)(addr))
#define IO16(offset) REG16(0x04000000u + (offset))
#define IO32(offset) REG32(0x04000000u + (offset))
#define PATTERN_ADDR 0x02000000u
void gba_main(void) {
    // Master power first, quiet routing, default 9-bit 32768 Hz DAC bias.
    IO16(0x84)=0; IO16(0x84)=0x80; IO16(0x80)=0;
    IO16(0x82)=2; IO16(0x88)=0x0200;
#if TONE == 1
    IO16(0x60)=8;                         // no sweep
    IO16(0x62)=0xf080;                    // 50% duty, volume 15, no envelope
    IO16(0x64)=0x8000 | (2048-256);       // 512 Hz
    IO16(0x80)=0x1077;                    // CH1 left
#elif TONE == 2
    IO16(0x68)=0xf080;
    IO16(0x6c)=0x8000 | (2048-128);       // 1024 Hz
    IO16(0x80)=0x0277;                    // CH2 right
#elif TONE == 3
    IO16(0x70)=0x40;                     // select bank 1; CPU writes bank 0
    for (unsigned i=0;i<4;i++) IO32(0x90+4*i)=i<2?0x00000000:0xffffffff;
    IO16(0x70)=0x80;                     // enable 32-sample bank 0
    IO16(0x72)=0x2000;                   // full wave output level
    IO16(0x74)=0x8000 | (2048-128);       // 512 Hz
    IO16(0x80)=0x4477;                    // CH3 both
#elif TONE == 4
    IO16(0x78)=0xf000;
    IO16(0x7c)=0x8000 | 0x003a;          // ratio=2, shift=3, 7-bit LFSR
    IO16(0x80)=0x8077;                    // CH4 left
#elif TONE == 5
    IO16(0x82)=0x0a04;                   // FIFO A reset, left, full gain, timer0
    REG32(PATTERN_ADDR)=0x4040c0c0;
    IO32(0xbc)=PATTERN_ADDR;       // DMA1 source fixed aligned word
    IO32(0xc0)=0x040000a0;
    IO16(0xc4)=4; IO16(0xc6)=0xb740;
    IO16(0x100)=0xf000; IO16(0x102)=0x0080; // 4096 Hz
#elif TONE == 6 || TONE == 7
#if TONE == 7
    IO16(0x82)=0xda0c;                   // both reset, A left/timer0, B right/timer1
    REG32(PATTERN_ADDR)=0x4040c0c0;
    IO32(0xbc)=PATTERN_ADDR;
    IO32(0xc0)=0x040000a0;
    IO16(0xc4)=4; IO16(0xc6)=0xb740;
    IO16(0x100)=0xf000; IO16(0x102)=0x0080;
#else
    IO16(0x82)=0x9008;                   // FIFO B reset, right, full gain, timer0
#endif
    REG32(PATTERN_ADDR)=0x4040c0c0;
    IO32(0xc8)=PATTERN_ADDR;
    IO32(0xcc)=0x040000a4;
    IO16(0xd0)=4; IO16(0xd2)=0xb740;
#if TONE == 7
    IO16(0x104)=0xf800; IO16(0x106)=0x0080; // 8192 Hz, timer1
#else
    IO16(0x100)=0xf800; IO16(0x102)=0x0080; // 8192 Hz, timer0
#endif
#endif
    for (;;) __asm__ volatile ("nop");
}
