// SPDX-License-Identifier: GPL-2.0-or-later
/* Original focused capture diagnostic; no game/assets. Full-size A+B blend
 * every frame, with only a backdrop on engine A and a sampled real capture
 * on engine B. A fixed LCDC source and distinct destinations avoid feedback.
 * Each 120th capture goes to bank C, then C is remapped to sub BG at VBlank:
 * the display is the actual captured bytes, not a CPU-created imitation.
 */
#include "ds.h"
#define CAPCNT R32(0x04000064u)
#define CAP_ENABLE (1u << 31)
#define FRAMES 1800u
#define B ((volatile u16 *)0x06820000u)
#define C ((volatile u16 *)0x06840000u)

static u16 rgb(u32 r,u32 g,u32 b,u32 a) {
    return (u16)((a<<15)|r|(g<<5)|(b<<10));
}
static u16 source_b(u32 x,u32 y) {
    u32 a=x>>4, b=y>>4;
    return rgb((a&15u)*2u,(b&15u)*2u,((a^b)&15u)*2u,(a+b)%5u!=0u);
}
static u16 colour_a(u32 frame) {
    return rgb((frame&15u)*2u,((frame>>2)&15u)*2u,((frame>>5)&15u)*2u,1);
}
/* Both RGB555 sources are even, so the 8/16+8/16 blend has no half-integer
 * rounding ambiguity. A transparent source B contributes no colour. */
static u16 expected(u32 x,u32 y,u32 frame) {
    u16 a=colour_a(frame), b=source_b(x,y);
    if(!(b&0x8000u)) b=0;
    return rgb(((a&31u)+(b&31u))/2u,(((a>>5)&31u)+((b>>5)&31u))/2u,
               (((a>>10)&31u)+((b>>10)&31u))/2u,1);
}
static void sub_setup(void) {
    R16(0x0400100cu)=0x4084;
    R16(0x04001020u)=0x0100; R16(0x04001022u)=0;
    R16(0x04001024u)=0; R16(0x04001026u)=0x0100;
    R32(0x04001028u)=0; R32(0x0400102cu)=0;
    R16(0x04001050u)=0; R16(0x0400106cu)=0;
    R32(0x04001000u)=0x00010405u;
}
static u32 sample(volatile u16 *bank,u32 x,u32 y,u32 frame) {
    return bank[y*256u+x]!=expected(x,y,frame);
}
void arm9_main(void) {
    R16(0x04000304u)=0x8203u;
    R32(0x04000000u)=0x80u; R32(0x04001000u)=0x80u;
    CAPCNT=0;
    R8(0x04000240u)=0x80u; /* A: immutable VRAM source B at offset zero */
    R8(0x04000241u)=0x80u; /* B: full-frame capture output */
    R8(0x04000242u)=0x80u; /* C: capture snapshot output, later sub BG */
    R8(0x04000243u)=0; R8(0x04000244u)=0;
    R8(0x04000245u)=0; R8(0x04000246u)=0;
    R8(0x04000248u)=0; R8(0x04000249u)=0;
    for(u32 y=0;y<192;y++)
        for(u32 x=0;x<256;x+=16) {
            u32 colour=source_b(x,y);
            for(u32 i=0;i<16;i+=2)
                R32(0x06800000u+2u*(y*256u+x+i))=colour|(colour<<16);
        }
    // A distinct sentinel at the two always-checked corners suffices.
    B[0]=0x9c1fu; B[256u*192u-1u]=0x9c1fu;
    ds_vblank();
    // Engine A backdrop only; VRAM source bank 0, no display layers.
    R32(0x04000000u)=0x00010000u;
    u32 bad=0, count=0;
    for(u32 frame=1;frame<=FRAMES;frame++) {
        u32 snapshot=(frame%120u)==0u;
        if(snapshot) {
            R32(0x04001000u)=0x80u;
            R8(0x04000242u)=0x80u; // destination C accessible to capture
        }
        R16(0x05000000u)=colour_a(frame);
        // 256x192, A+B blend, both coefficients 8, normal LCDC offset.
        CAPCNT=CAP_ENABLE|0x40300808u|((snapshot?2u:1u)<<16);
        ds_vblank();
        volatile u16 *bank=snapshot?C:B;
        if(CAPCNT&CAP_ENABLE) bad=1;
        bad |= sample(bank,0,0,frame);
        bad |= sample(bank,255,191,frame);
        bad |= sample(bank,(frame*13u)&255u,(frame*7u)%192u,frame);
        bad |= sample(bank,(frame*29u)&255u,(frame*11u)%192u,frame);
        if(snapshot) {
            for(u32 y=8;y<192;y+=16)
                for(u32 x=8;x<256;x+=16) bad|=sample(bank,x,y,frame);
            R8(0x04000242u)=0x84u;
            sub_setup();
            R16(0x04000304u)=(u16)(0x0203u|(((frame/120u)&1u)?0:0x8000u));
        }
        count++;
    }
    CAPCNT=0;
    // Last real capture remains visible on the sub engine; the other
    // physical screen shows the sticky pass/fail result.
    R16(0x05000000u)=bad||count!=FRAMES?0x001fu:0x03e0u;
    // Encode the exact completed count using eleven blocks on the last snapshot.
    for(u32 y=188;y<192;y++) for(u32 x=0;x<256;x++) {
        u16 p=0x8000u;
        if(x<32) p=bad?0x801fu:0x83e0u;
        else if(x>=40&&x<238&&((x-40u)%18u)<14u)
            p=(count&(1u<<((x-40u)/18u)))?0xffffu:0x8c63u;
        R16(0x06200000u+2u*(y*256u+x))=p;
    }
    for(;;) ds_vblank();
}
