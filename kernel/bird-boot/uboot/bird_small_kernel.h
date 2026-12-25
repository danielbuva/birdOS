/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_SMALL_KERNEL_H
#define BIRD_SMALL_KERNEL_H
#include <linux/types.h>
int bird_small_kernel(ulong from, ulong bytes, ulong to, ulong room, ulong *end);
#endif
