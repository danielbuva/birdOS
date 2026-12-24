/* SPDX-License-Identifier: GPL-3.0-or-later
 * Is play-libretro.h the same as the header it was cut from? One of the two is
 * compiled at a time and prints what it says: test-app-player.py compares.
 *   cc -DWHOLE -I<libretro-common/include> check-libretro.c */
#include <stdio.h>
#ifdef WHOLE
#include <libretro.h>
#else
#include "play-libretro.h"
#endif
#define N(name) printf(#name " %ld\n", (long)(name));
#define S(type) printf(#type " %zu\n", sizeof(struct type));
#define F(type, field) printf(#type "." #field " %zu\n", offsetof(struct type, field));
int main(void)
{
#include "check-libretro.inc"
    return 0;
}
