// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Unpack the zstd kernel to where it runs while the card still delivers it.
 * The Image itself is the decoder's window, so nothing is copied. The frame's
 * checksum is tested with its last block.
 */
#include "boot.h"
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
static u64 whole, room, used, made;
static bool failed, finished;

void unpack_begin(u64 from, u32 bytes, u64 to, u64 space)
{
	source = (const u8 *)from;
	target = (u8 *)to;
	whole = bytes;
	room = space;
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
