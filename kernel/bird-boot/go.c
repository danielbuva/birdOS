// SPDX-License-Identifier: GPL-2.0-or-later
/* Into the next program, Linux or U-Boot, by leave() in start.S. */
#include "boot.h"

void go(u64 entry, u64 tree, u64 to, u64 from, u64 bytes, u64 icache)
{
	typeof(leave) *there = (void *)LEAVE;
	u64 size = leave_end - (char *)leave;

	memcpy(there, leave, size);
	cache_write(LEAVE, LEAVE + size);
	asm volatile("ic iallu; dsb sy; isb");
	there(entry, tree, to, from, bytes, icache);
	__builtin_unreachable();
}
