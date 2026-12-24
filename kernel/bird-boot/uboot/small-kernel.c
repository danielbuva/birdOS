// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * The kernel files that only bird-boot could read, for the U-Boot behind it:
 * branch.py's, and pair.py's two Brotli halves. One core, one half after the
 * other. A start gets here only after bird-boot gave up, so nothing is hurried.
 * README.md, "A smaller kernel file".
 */
#include <image.h>
#include <malloc.h>
#include <bird_small_kernel.h>
#include <linux/errno.h>
#include <linux/string.h>
#include <asm/unaligned.h>
#include "halves.h"

#define MEMORY	PAIR_MEMORY_EACH

static const u32 packed_for_arm64[4] = { 0x184d2a5b, 8, 0x366d7261, 0x00312d34 };	/* branch.py */

static int two_halves(ulong from, ulong room_there, ulong to, ulong room, ulong *end)
{
	const struct pair_head *h = (void *)from;
	/* U-Boot only knows how much could be there. Each half's checksum finds a file that is cut short. */
	u64 bytes = sizeof(*h) + (u64)h->packed[0] + h->packed[1];
	void *memory = malloc(MEMORY);
	int i, err = -EINVAL;

	if (!memory)
		return -ENOMEM;
	if (bytes > room_there || !halves_known(h, from, bytes, to, room))
		goto out;
	for (i = 0; i < 2; i++) {
		memset(&half[i], 0, sizeof(half[i]));
		if (!half_begin(i, ((u64)memory + 63) & ~63UL, MEMORY - 64))
			goto out;
		while (feed(i, bytes))
			;
		if (!half[i].finished)
			goto out;
	}
	*end = to + head.image;
	err = 0;
out:
	free(memory);
	return err;
}

static int branches(ulong from, ulong bytes, ulong to, ulong room, ulong *end)
{
	ulong at;
	int err;

	from += sizeof(packed_for_arm64);
	bytes -= sizeof(packed_for_arm64);
	if (image_decomp_type((void *)from, 2) != IH_COMP_ZSTD)
		return -EINVAL;
	err = image_decomp(IH_COMP_ZSTD, to, from, IH_TYPE_KERNEL, (void *)to, (void *)from, bytes, room, end);
	if (err)
		return err;
	for (at = to; at + 4 <= *end; at += 4)
		*(u32 *)at = branch_undo(*(u32 *)at, at - to);
	return 0;
}

/* 1: the Image is at to and ends at *end. 0: another kind of file. */
int bird_small_kernel(ulong from, ulong bytes, ulong to, ulong room, ulong *end)
{
	int err;

	if (bytes > sizeof(struct pair_head) && halves_mark((void *)from))
		err = two_halves(from, bytes, to, room, end);
	else if (bytes > sizeof(packed_for_arm64) && !memcmp((void *)from, packed_for_arm64, sizeof(packed_for_arm64)))
		err = branches(from, bytes, to, room, end);
	else
		return 0;
	return err ? err : 1;
}
