// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Unpack the zstd kernel to where it runs while the card still delivers it.
 * The Image itself is the decoder's window, so nothing is copied. The frame's
 * checksum is tested with its last block.
 *
 * An Image packed by branch.py cannot be its own window, because the decoder
 * needs the packed words. Each block then goes to its place while it is still
 * in the cache, in time that would be spent waiting for the card.
 */
#include "boot.h"
#include "branch.h"
#define ZSTD_STATIC_LINKING_ONLY
#include <linux/zstd_lib.h>

/* 24 MHz ticks for 1 KiB: what the card delivers, and what one takes to unpack. */
#define ARRIVING	1041UL
#define UNPACKING	460UL
#define BLOCK_KB	128UL

static u64 work[0x30000 / 8] __attribute__((aligned(64), section(".noinit")));
static ZSTD_DCtx *zstd;
static const u8 *source;
static u8 *target;
static u64 whole, room, used, made, placed;
static u32 *image;		/* NULL: the target is the Image */
static bool failed, finished;

static const u32 mark[4] = { 0x184d2a5b, 8, 0x366d7261, 0x00312d34 };	/* branch.py */

/* Only a frame that ends in a checksum: it is what notices a bad read. */
static bool checked(const u32 *frame)
{
	return frame[0] == 0xfd2fb528 && frame[1] & 4;
}

/* The first bytes of a kernel file: 0 for one that is not ours to start. */
int unpack_kind(const void *start)
{
	const u32 *word = start;

	if (checked(word))
		return 1;
	return !memcmp(word, mark, sizeof(mark)) && checked(word + 4) ? 2 : 0;
}

/* Whole words up to what is unpacked. The end of the Image may be a part of one. */
static void place(void)
{
	const u32 *from = (const u32 *)target;
	u64 end = made >> 2;

	for (; placed < end; placed++)
		image[placed] = branch_undo(from[placed], placed << 2);
	if (finished)
		memcpy(image + end, from + end, made & 3);
}

void unpack_begin(u64 from, u32 bytes, u64 to, u64 space, bool marked)
{
	source = (const u8 *)from;
	target = (u8 *)to;
	whole = bytes;
	room = space;
	used = made = placed = 0;
	image = NULL;
	finished = false;
	if (marked) {
		image = (u32 *)to;
		target = (u8 *)UNPACKED;
		if (room > UNPACKED_ROOM)
			room = UNPACKED_ROOM;
		used = sizeof(mark);
	}
	zstd = ZSTD_initStaticDCtx(work, sizeof(work));
	failed = !zstd || ZSTD_isError(ZSTD_decompressBegin(zstd));
}

void unpack(u64 arrived, u64 to_come)
{
	u64 until = counter() + (to_come >> 10) * ARRIVING;

	if (arrived > whole)
		arrived = whole;
	while (!failed && !finished) {
		size_t need = ZSTD_nextSrcSizeToDecompress(zstd), got;

		if (!need) {
			finished = true;
			failed = used != whole;
			if (image && !failed)
				place();
			return;
		}
		if (arrived - used < need)
			return;
		if (to_come && counter() + BLOCK_KB * UNPACKING > until)
			return;
		got = ZSTD_decompressContinue(zstd, target + made, room - made, source + used, need);
		if (ZSTD_isError(got)) {
			failed = true;
			return;
		}
		used += need;
		made += got;
		if (image)
			place();
		bird_panel_poll();
	}
}

void unpack_behind(u64 to_come)
{
	unpack(whole, to_come);
}

u64 unpack_end(void)
{
	unpack(whole, 0);
	return finished && !failed ? made : 0;
}
