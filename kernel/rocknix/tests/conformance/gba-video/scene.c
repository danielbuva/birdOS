/* SPDX-License-Identifier: GPL-2.0-or-later
 * Original GBA video witness: CPU writes only halfwords to video RAM.
 * HOST_WITNESS captures the writes to ordinary RAM, not a GBA emulator.
 */
#include <stdint.h>
#if defined(HOST_WITNESS)
#if !defined(ARM_WITNESS)
#include <stdio.h>
#endif
static uint16_t io[0x100/2], pal[0x400/2], vram[0x18000/2], oam[0x400/2];
#define IO(a) io[(a)/2]
#define PAL(a) pal[(a)]
#define VRAM(a) vram[(a)/2]
#define OAM(a) oam[(a)/2]
#else
#define IO(a) (*(volatile uint16_t *)(0x04000000u+(a)))
#define PAL(a) (*(volatile uint16_t *)(0x05000000u+2*(a)))
#define VRAM(a) (*(volatile uint16_t *)(0x06000000u+(a)))
#define OAM(a) (*(volatile uint16_t *)(0x07000000u+(a)))
#endif
#ifndef SCENE
#error Compile with SCENE=0..5
#endif
#define BACK 0x4208u
#define RED 0x001fu
#define YELLOW 0x03ffu
#define GREEN 0x03e0u
#define BLUE 0x7c00u
#define WHITE 0x7fffu
#define MAGENTA 0x7c1fu
#define CYAN 0x7fe0u
static void zero_video(void) {
    IO(0)=0x0080; /* forced blank during setup */
    for(unsigned i=8;i<=0x4c;i+=2) IO(i)=0;
    IO(0x50)=0; IO(0x52)=0; IO(0x54)=0;
    for(unsigned i=0;i<512;i++) PAL(i)=0;
    for(unsigned i=0;i<0x18000;i+=2) VRAM(i)=0;
    for(unsigned i=0;i<0x400;i+=8) {
        OAM(i)=0x0200; OAM(i+2)=0; OAM(i+4)=0; OAM(i+6)=0;
    }
    PAL(0)=BACK; PAL(1)=RED; PAL(2)=YELLOW; PAL(3)=GREEN; PAL(4)=BLUE; PAL(5)=CYAN;
}
static void affine(unsigned reg, int pa, int pc, int pb, int pd, unsigned x, unsigned y) {
    IO(reg)=(uint16_t)pa; IO(reg+2)=(uint16_t)pb;
    IO(reg+4)=(uint16_t)pc; IO(reg+6)=(uint16_t)pd;
    IO(reg+8)=(uint16_t)x; IO(reg+10)=(uint16_t)(x>>16);
    IO(reg+12)=(uint16_t)y; IO(reg+14)=(uint16_t)(y>>16);
}
static void regular(unsigned layer, unsigned tile, unsigned x0, unsigned y0,
                    unsigned x1, unsigned y1, unsigned sx, unsigned sy) {
    unsigned block=24+layer;
    IO(8+2*layer)= (uint16_t)((block<<8)|layer);
    IO(16+4*layer)=(uint16_t)sx; IO(18+4*layer)=(uint16_t)sy;
    for (unsigned y=y0;y<y1;y++) for(unsigned x=x0;x<x1;x++)
        VRAM(block*0x800+(32*y+x)*2)=(uint16_t)tile;
}
static void tiles(void) {
    for(unsigned i=0;i<32;i+=2) {
        VRAM(32+i)=(i&2)?0:0x1111; /* red stripes, transparent half */
        VRAM(64+i)=0x2222; VRAM(96+i)=0x3333; VRAM(128+i)=0x4444;
    }
    for(unsigned i=0;i<64;i+=2) {
        VRAM(0x4000+64+i)=0x0303;
        VRAM(0x4000+128+i)=0x0404;
    }
}
static void affine_map(unsigned layer, unsigned tile, unsigned base,
                       unsigned x0, unsigned y0,unsigned x1,unsigned y1) {
    unsigned block=24+layer;
    IO(8+2*layer)=(uint16_t)((block<<8)|0x2000|4|layer);
    for(unsigned y=0;y<16;y++) for(unsigned x=0;x<16;x+=2) {
        unsigned a=(x>=x0&&x<x1&&y>=y0&&y<y1)?tile:base;
        unsigned b=(x+1>=x0&&x+1<x1&&y>=y0&&y<y1)?tile:base;
        VRAM(block*0x800+y*16+x)=(uint16_t)(a|(b<<8));
    }
}
static uint16_t bands(unsigned x,unsigned y) {
    if (x<8 || y<8) return RED;
    if (x>=112 && y>=64) return BLUE;
    if (((x>>4)^(y>>4))&1) return GREEN;
    return YELLOW;
}
static unsigned indices(unsigned x,unsigned y) {
    if (x<8 || y<8) return 1;
    if (x>=112 && y>=64) return 4;
    return (((x>>4)^(y>>4))&1)?3:2;
}
static void objects(unsigned picture_mode) {
    unsigned tile=picture_mode>=3?512:0;
    unsigned base=0x10000+32*tile;
    PAL(256+1)=WHITE; PAL(256+2)=MAGENTA;
    for (unsigned i=0;i<32;i+=2) VRAM(base+i)=(i&2)?0:0x1111;
    for (unsigned i=0;i<64;i+=2) VRAM(base+64+i)=0x0202;
    /* 8x8 transparent white half-tile with horizontal flip; another 8bpp solid. */
    OAM(0)=25; OAM(2)=30|0x1000; OAM(4)=(uint16_t)tile;
    OAM(8)=130|0x2000; OAM(10)=190; OAM(12)=(uint16_t)(tile+2);
}
static void setup(void) {
    zero_video();
    uint16_t enable=0;
    if(SCENE==0) {
        tiles();
        regular(3,4,0,0,32,32,0,0);
        regular(2,3,2,3,13,13,7,3);
        regular(1,2,10,5,20,15,11,5);
        regular(0,1,16,2,27,11,0,0);
        enable=0x0f00;
    } else if(SCENE==1 || SCENE==2) {
        tiles();
        affine_map(2,1,SCENE==1?2:0,2,3,11,12);
        affine(0x20,0,-256,256,0,5*256,127*256);
        if(SCENE==1) {
            regular(1,2,10,5,20,15,11,5);
            regular(0,1,16,2,27,11,0,0);
            enable=0x0700;
        } else {
            affine_map(3,2,2,0,0,16,16);
            affine(0x30,256,0,0,256,0,0);
            enable=0x0c00;
        }
    } else {
        affine(0x20,256,0,0,256,0,0);
        enable=0x0400;
        if(SCENE==3) {
            for(unsigned y=0;y<160;y++) for(unsigned x=0;x<240;x++)
                VRAM(2*(y*240+x))=bands(x,y);
        } else if(SCENE==4) {
            for(unsigned y=0;y<160;y++) for(unsigned x=0;x<240;x+=2) {
                VRAM(y*240+x)=0x0505; /* wrong-page cyan sentinel */
                VRAM(0xa000+y*240+x)=(uint16_t)(indices(x,y)|(indices(x+1,y)<<8));
            }
            enable|=0x0010;
        } else {
            for(unsigned y=0;y<128;y++) for(unsigned x=0;x<160;x++) {
                VRAM(2*(y*160+x))=CYAN;
                VRAM(0xa000+2*(y*160+x))=bands(x,y);
            }
            enable|=0x0010;
        }
    }
    objects(SCENE);
    IO(0)=(uint16_t)(SCENE|enable|0x1040); /* OBJ 1-D */
}
#if defined(ARM_WITNESS)
/* Linux-user only: capture identical ARMv4T-generated writes, no GBA mapping. */
static int emit(const void *data,unsigned size) {
    const uint8_t *p=data;
    while(size) {
        register int r0 __asm__("r0")=1;
        register const uint8_t *r1 __asm__("r1")=p;
        register unsigned r2 __asm__("r2")=size;
        register int r7 __asm__("r7")=4;
        __asm__ volatile ("svc #0" : "+r"(r0):"r"(r1),"r"(r2),"r"(r7):"memory","cc");
        if(r0<=0) return 1;
        p+=r0; size-=(unsigned)r0;
    }
    return 0;
}
__attribute__((noreturn)) void witness_entry(void) {
    setup();
    int failure=emit(io,sizeof io)||emit(pal,sizeof pal)||emit(vram,sizeof vram)||emit(oam,sizeof oam);
    register int r0 __asm__("r0")=failure;
    register int r7 __asm__("r7")=1;
    __asm__ volatile ("svc #0"::"r"(r0),"r"(r7):"memory","cc");
    for(;;) __asm__ volatile ("nop");
}
#elif defined(HOST_WITNESS)
int main(void) {
    setup();
    if(fwrite(io,sizeof io,1,stdout)!=1 || fwrite(pal,sizeof pal,1,stdout)!=1 ||
       fwrite(vram,sizeof vram,1,stdout)!=1 || fwrite(oam,sizeof oam,1,stdout)!=1) return 1;
    return 0;
}
#else
void gba_main(void) { setup(); for(;;) __asm__ volatile ("nop"); }
#endif
