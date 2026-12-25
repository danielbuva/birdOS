// SPDX-License-Identifier: GPL-2.0-or-later
#include "ds.h"
__attribute__((noinline)) u32 thumb_mix(u32 n, volatile u32 *table)
{
    volatile u32 local[8];
    for (u32 i=0;i<8;i++) local[i] = table[(n+i)&63] ^ (n + i*17u);
    for (u32 i=0;i<8;i++) n = (n<<5 | n>>27) ^ local[i];
    return n;
}
