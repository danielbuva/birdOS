// SPDX-License-Identifier: GPL-2.0-or-later
// Compiler-generated ARM/Thumb calls, stack, main/TCM table work and
// unsigned positive 16.16 fractions through the DS hardware divider.
#include "ds.h"
extern u32 thumb_mix(u32 n, volatile u32 *table);
extern const u32 __itcm_src_start[], __itcm_src_end[];
static volatile u32 main_table[64];

__attribute__((noinline,section(".itcmtext")))
static u32 itcm_mix(u32 n, volatile u32 *table)
{
    volatile u32 local[8];
    for (u32 i=0;i<8;i++) local[i] = table[(n+i)&63] ^ (n + i*17u);
    for (u32 i=0;i<8;i++) n = (n<<5 | n>>27) ^ local[i];
    return n;
}

__attribute__((noinline)) static u32 arm_mix(u32 n, volatile u32 *table)
{
    return itcm_mix(n,table);
}

static u32 fixed_div(u32 numerator, u32 denominator)
{
    R16(0x04000280u)=0;
    R32(0x04000290u)=numerator; R32(0x04000294u)=0;
    R32(0x04000298u)=denominator; R32(0x0400029cu)=0;
    while (R16(0x04000280u)&0x8000u) {}
    return R32(0x040002a0u);
}

static u32 reference_div(u32 num, u32 den)
{
    u32 q=0, rem=0;
    for (int bit=31;bit>=0;--bit) {
        rem=(rem<<1)|((num>>bit)&1u);
        if(rem>=den) { rem-=den; q|=1u<<bit; }
    }
    return q;
}

void arm9_main(void)
{
    volatile u32 *dtcm=(volatile u32 *)0x03000100u;
    volatile u32 *dest=(volatile u32 *)0x00001000u;
    for (const u32 *p=__itcm_src_start;p<__itcm_src_end;) *dest++=*p++;
    __asm__ volatile("mcr p15, 0, %0, c7, c5, 0"::"r"(0):"memory");
    u32 (*tcm_call)(u32, volatile u32 *)=(void *)0x1000u;
    R16(0x04000304u)=0x8203; R32(0x04000000u)=0x10000; R32(0x04001000u)=0x10000;
    u32 seed=0x375ab1c9u, bad=0;
    for (u32 frame=0;frame<1800;frame++) {
        for (u32 i=0;i<64;i++) {
            seed=seed*1664525u+1013904223u;
            main_table[i]=seed; dtcm[i]=seed;
        }
        for (u32 i=0;i<48;i++) {
            u32 a=arm_mix(seed,main_table);
            u32 b=thumb_mix(seed,main_table);
            u32 c=tcm_call(seed,dtcm);
            bad|=(a^b)|(a^c);
            u32 n=((seed>>8)&1023u)<<16, d=(seed&127u)+1u;
            u32 f=fixed_div(n,d);
            bad|=f^reference_div(n,d);
            seed=a^f;
        }
        R16(0x05000000u)=(u16)(seed&0x7fffu);
        R16(0x05000400u)=bad?0x001f:0x03e0;
        ds_vblank();
    }
    R16(0x05000000u)=bad?0x001f:0x03e0;
    for (;;) ds_vblank();
}
