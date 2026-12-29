/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * The middle part of a split kernel (docs/KERNEL_SPLIT.md, "While Linux starts"). It is what a start runs between Linux's
 * maps and its other cores. The kernel's own file doesn't have it, so Linux can begin sooner. It is the first thing in the
 * archive's file. The second core unpacks it right into its place after its half, while Linux runs on the first one.
 *
 * tools/kernel-split/middle.py packs it into gzip files of 64 KiB that hold an empty archive each, with these bytes in a field of
 * their heads that every gzip reader skips. So whoever copies or changes an early archive piece by piece needs to know nothing of it.
 */
#ifndef MIDDLE_H
#define MIDDLE_H

#define MIDDLE_FILE	0x10000UL	/* such a gzip file, but for the last */
#define MIDDLE_DATA	16UL		/* where the field begins in each */
#define MIDDLE_EACH	65440UL		/* and what it holds */
#define MIDDLE_PIECE	0x8000UL	/* of the Image, with a sum of its own. As in bird-late.c */
#define MIDDLE_PIECES	60
#define MIDDLE_STEP	0x1000UL	/* what is there is found out to so many bytes */
#define MIDDLE_ROOM	0x400000UL	/* for the decoder */
#define MIDDLE_TOLD	1024UL		/* in the page that the second core waits in: bytes that are in place, and the head's sum */
#define MIDDLE_FAILED	(~0UL)

#ifdef FOUR_CORES
/* As many frames as frames.c's kernels have, in place of one. Three cores take them in turn. A sum is of what is packed. */
#define MIDDLE_FRAME	0x10000UL
#define MIDDLE_FRAMES	30
struct middle_head {
	u32 mark[2];
	u32 at, bytes;			/* where in the Image, and how much */
	u32 packed, count;
	u64 reserved;
	struct frame list[MIDDLE_FRAMES];	/* pair.h */
};
#else
/* The first bytes of the first field. */
struct middle_head {
	u32 mark[2];
	u32 at, bytes;			/* where in the Image, and how much */
	u32 packed, pieces;
	u64 reserved;
	u64 sum[MIDDLE_PIECES];		/* xxh64 of each piece as Linux runs it */
};
#endif
_Static_assert(sizeof(struct middle_head) == 512, "middle.py writes 512 bytes");
#endif
