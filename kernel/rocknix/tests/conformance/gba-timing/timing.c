/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Original timer-versus-video cadence witness. Two binary rows: interval, frame count. */
typedef unsigned short u16;
#define REG16(a) (*(volatile u16 *)(a))
static volatile u16 *const pixels=(volatile u16 *)0x06000000;
static void box(unsigned row,unsigned col,u16 color) {
    for(unsigned y=0;y<8;y++)for(unsigned x=0;x<8;x++)pixels[(row+y)*240+col*8+x]=color;
}
static void draw(unsigned row,u16 value) {
    for(unsigned i=0;i<16;i++)box(row,i,(value&(1u<<i))?0:0x7fff);
}
static void vblank(void) {
    while(REG16(0x04000006)>=160){}
    while(REG16(0x04000006)<160){}
}
void gba_main(void) {
    REG16(0x04000000)=0x0080;REG16(0x04000208)=0;
    for(unsigned i=0;i<240*160;i++)pixels[i]=0x7fff;
    box(0,17,0);box(16,17,0);
    REG16(0x04000020)=0x100;REG16(0x04000022)=0;REG16(0x04000024)=0;REG16(0x04000026)=0x100;
    REG16(0x04000028)=0;REG16(0x0400002a)=0;REG16(0x0400002c)=0;REG16(0x0400002e)=0;
    REG16(0x04000000)=0x0403;
    REG16(0x04000102)=0;REG16(0x04000100)=0;
    vblank();REG16(0x04000102)=0x0081; /* free-running Timer 0, divide by 64 */
    u16 previous=REG16(0x04000100),count=0;
    for(;;){vblank();u16 now=REG16(0x04000100);draw(0,(u16)(now-previous));draw(16,++count);previous=now;}
}
