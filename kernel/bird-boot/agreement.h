/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * What the loader's locked part and a build's own START agree on. Off: only
 * build.sh with TWO_PARTS=1 has two parts. docs/LOADER_LOCK.md, "The agreement".
 *
 * Once a loader with a locked part is out, nothing here may change but by fields
 * at the end and a new VERSION. The locked part refuses a START that asks for more
 * than its own version, and START gets from an older part what that one knows.
 */
#ifndef AGREEMENT_H
#define AGREEMENT_H

/*
 * 2: START's second core finds a table of 32 bits on a 64-byte boundary. For a START
 * of version 1 it was one of 39 bits on 4 KiB. Without a second core START sets
 * no memory map, needs 1 and runs on both. No build has had one of version 1 with two.
 * A START asks for no more than it needs: updaters refuse what is newer than they know.
 */
#define AGREED_VERSION	2
#ifdef PAIR
#define START_NEEDS	2
#else
#define START_NEEDS	1
#endif
#define START_MAGIC	0x54525453u	/* "STRT" */
#define START_PLACE	0x4a100000	/* the locked part is below, and stays whole */
#define START_ROOM	0x00100000
#define START_HEAD	64

/* START's flags. The locked part ignores the ones it does not know. */
#define START_ALONE	1u		/* U-Boot can't start this build's kernel */

#ifndef __ASSEMBLER__
/* The file begins with this. */
struct start_head {
	u32 magic;
	u32 sum;			/* CRC-32, as zlib's, of all that comes after it */
	u32 version;			/* of the agreement, the least that it needs */
	u32 bytes;			/* the whole file, as its folder says too */
	u64 entry;
	u32 flags;
	u32 nothing[9];
};
_Static_assert(sizeof(struct start_head) == START_HEAD, "start.S and the updater know it");

/* Times are the 24 MHz counter's. Addresses are in the locked part and are only read. */
struct start_told {
	u32 version, bytes;		/* the locked part's version, and this record's length */
	u64 entered;			/* the locked part's first instruction */
	u64 opened;			/* the card's 8 s began */
	u64 chosen;			/* the selector was read */
	u64 selector;			/* its text */
	u32 selector_bytes;
	u32 which;			/* 0 extlinux.conf, 1 trial.conf, 2 spare.conf */
	u32 tree;			/* the first word of the tree BL31 looked for */
	u32 unfinished;			/* starts in a row before this one */
	u64 kept, kept_at;		/* what was read of the card's folders: data, and u32 numbers */
	u32 kept_count, kept_sectors;	/* so many pieces of so many sectors. A number is the first sector + 1, or 0 */
	u32 first;			/* the sector where BIRD begins */
	u32 nothing;
};
_Static_assert(sizeof(struct start_told) == 88, "START knows it");

/*
 * START is a function: it comes back with ODD or BROKEN (boot.h), or not at all.
 * It is entered at EL2 on one core, with the stack, the vectors and the memory map
 * of the locked part, both caches on, the 16 s watchdog running, and the card
 * selected and idle with the controller's DMA off. Interrupts, SError and debug
 * exceptions are masked. It must not write below START_PLACE down to BASE. It comes
 * back with ODD only when the card sends nothing, the controller's DMA is off, no
 * second core runs, and memory map, vectors and caches are as it found them.
 * After BROKEN the system restarts, so nothing of that matters.
 * START's second core runs on the same map (pair.c): the table that TTBR0_EL2 names,
 * read with start.S's MAIR_EL2 0xff00 and TCR_EL2 0x80813520. Agreed too, and never
 * to change once a loader with a locked part is out: 32 bits of address in blocks of
 * 1 GiB, so four entries, on a 64-byte boundary below START_PLACE. Attribute 0 is
 * device memory, 1 write-back. A START that wants another map makes its own.
 */
typedef int start_fn(const struct start_told *told);

/* What the locked part does next. step.c, also built for the host's test. */
enum next {
	NEXT_START, NEXT_UBOOT, NEXT_RESTART, NEXT_STOP,
	NEXT_LOOK,		/* read START the slow way, then step_read() */
	NEXT_SPARE		/* the spare build and nothing else, or step_no_spare() */
};
struct step { enum next next; bool write; u32 count; };	/* the count is written first, if at all */
struct step step_begin(u32 unfinished);
struct step step_read(u32 unfinished, int read, bool alone);
struct step step_uncounted(int read, bool alone);
struct step step_back(int said, bool alone);
struct step step_try(struct step step);
bool step_other(u32 unfinished, int read);
bool step_spare(int read, bool due);
struct step step_count_spare(void);
struct step step_back_spare(int said);
struct step step_no_spare(void);
struct step step_no_way(u32 unfinished);
struct step step_no_uboot(u32 unfinished);
/*
 * One try for a new build (README.md#a-new-build-that-hangs): the RTC word the
 * updater arms. Any other value means there is no trial.
 */
#define TRIAL_ARMED	0x42545231u	/* "BTR1": the next start is the new build's one try */
#define TRIAL_TRIED	0x42545232u	/* "BTR2": it has had it */
#define TRIAL_FAILED	0x42545230u	/* "BTR0": and did not say that it runs */
enum { TRIAL_NONE, TRIAL_NEW, TRIAL_AFTER };
int trial_step(u32 *word);
#endif
#endif
