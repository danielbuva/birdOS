/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Original mode-3 joypad witness, read once per display frame. */
typedef unsigned short u16;
#define REG16(a) (*(volatile u16 *)(a))
static volatile u16 *const pixels=(volatile u16 *)0x06000000;
static void box(unsigned col,u16 color) {
    for (unsigned y=0;y<8;y++) for(unsigned x=0;x<8;x++) pixels[y*240+col*8+x]=color;
}
void gba_main(void) {
    REG16(0x04000000)=0x0080; /* forced blank during initialization */
    REG16(0x04000208)=0;
    for(unsigned i=0;i<240*160;i++) pixels[i]=0x7fff;
    box(11,0);
    REG16(0x04000020)=0x100; REG16(0x04000022)=0;
    REG16(0x04000024)=0; REG16(0x04000026)=0x100;
    REG16(0x04000028)=0; REG16(0x0400002a)=0;
    REG16(0x0400002c)=0; REG16(0x0400002e)=0;
    REG16(0x04000000)=0x0403; /* Mode 3, BG2 */
    for (;;) {
        while (REG16(0x04000006)>=160) {}
        while (REG16(0x04000006)<160) {}
        const u16 pressed=(u16)~REG16(0x04000130)&0x3ff;
        for(unsigned i=0;i<10;i++) box(i,(pressed&(1u<<i))?0:0x7fff);
    }
}
