/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A kernel file from pair.py: two Brotli halves of a branch.py Image. Off: only build.sh with BROTLI_TGZ has it. */
#ifndef PAIR_H
#define PAIR_H

/* What the file begins with. */
#define PAIR_TURN	0x10000UL
struct pair_head {
	u32 mark[4];
	u32 image, split;		/* bytes of the Image, and of its first half */
	u32 packed[2];
	u64 hash[2];			/* xxh64 of what is above and of each packed half */
	u64 late;			/* bytes of a split kernel's other part behind the archive. For the tools */
#ifdef MIDDLE
	u32 rest;			/* so many of them at the end Linux reads itself. 0 before there was such a kernel */
	u32 middle;			/* bytes of the archive's file in front of the first archive: middle.h. Mostly 0 */
#else
	u64 rest;			/* with a middle part it is far too much, and U-Boot starts that kernel */
#endif
};
_Static_assert(sizeof(struct pair_head) == 64, "pair.py writes 64 bytes");

/* Windows and tables. Free until Linux runs, between the packed kernel and this program. */
#define PAIR_MEMORY		0x46000000UL
#define PAIR_MEMORY_EACH	0x02000000UL

/* The page the second core waits in, kept from Linux. tools/system/held-core.patch knows RELEASE. */
#define PEN		(LEAVE + 0x1000)
#define PEN_ROOM	0x1000UL

#ifdef PAIR
bool pair_known(const void *start);
static inline u64 pair_rest(const struct pair_head *head) { return head->rest; }
#ifdef MIDDLE
/* Is there a middle part? Then these before and after the read of the archive's file begins, which goes to to. */
u64 pair_middle(void);
void pair_middle_marks(u64 to);
void pair_middle_begin(u64 to);
#endif
bool pair_begin(const struct pair_head *first, u64 from, u32 bytes, u64 room);
bool pair_second_on(void);
void pair_unpack(u64 there, u64 to_come);
u64 pair_end(void);
struct file;
bool pair_stress(const struct file *kernel, void *report, void (*feed_watchdog)(void));	/* check/stress.h */
/* start.S */
void second(void);
void near_write(void);
extern char arrive[], pen_end[];
#else
static inline bool pair_known(const void *start) { return false; }
static inline u64 pair_rest(const struct pair_head *head) { return 0; }
static inline bool pair_begin(const struct pair_head *first, u64 from, u32 bytes, u64 room) { return false; }
static inline bool pair_second_on(void) { return false; }
static inline void pair_unpack(u64 there, u64 to_come) { }
static inline u64 pair_end(void) { return 0; }
#endif
#endif
