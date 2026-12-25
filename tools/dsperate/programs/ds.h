// SPDX-License-Identifier: GPL-2.0-or-later
#ifndef BIRD_DS_DIAG_H
#define BIRD_DS_DIAG_H
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed char s8;
typedef signed short s16;
typedef signed int s32;
#define R8(a) (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))
static inline void ds_vblank(void)
{
    // ARM9: wait for the next hardware VBlank with CPSR I kept masked.
    // IE/IME enable wakeup; IF is acknowledged by the waiting caller.
    R16(0x04000004u) |= 8u;
    R32(0x04000210u) = 1u;
    R32(0x04000208u) = 1u;
    R32(0x04000214u) = 1u;
    while (!(R32(0x04000214u) & 1u))
        __asm__ volatile("mcr p15, 0, %0, c7, c0, 4"::"r"(0):"memory");
    R32(0x04000214u) = 1u;
}
#endif
