/* SPDX-License-Identifier: GPL-2.0-or-later */
/* bird-boot: the one page that everything in it shares. See README.md. */
#ifndef BOOT_H
#define BOOT_H

#include "compat.h"

/*
 * Memory. BL31 is at the bottom of RAM and bird-boot at 0x4a000000, where BL31
 * enters. Linux may use the areas below the moment it starts, except the
 * device tree and the early archive.
 */
#define BASE		0x4a000000UL
#define KERNEL		0x40200000UL	/* the running Image, 2 MiB aligned */
#define STAGED		0x44000000UL	/* the compressed kernel, below BASE */
#define UBOOT_COPY	0x4b000000UL	/* U-Boot on its way to BASE */
#define LEAVE		0x4bff0000UL	/* the last instructions, outside both */
#define UNPACKED	0x4c000000UL	/* a branch.py Image before its last step, up to the archive */
#define TREE		0x4fa00000UL
#define TREE_ROOM	0x00080000UL	/* with the room the reports need */
#define ARCHIVE_END	0x4fa00000UL	/* the early archive ends below this */
#define ARCHIVE_MAX	0x02000000UL
#define KERNEL_ROOM	(STAGED - KERNEL)
#define UNPACKED_ROOM	(ARCHIVE_END - ARCHIVE_MAX - 0x00200000UL - UNPACKED)
#define STAGED_ROOM	(BASE - STAGED)

#define SECTOR		512UL
/* Not cleared at the start. The host test builds on macOS too, which has no such section. */
#ifdef __ELF__
#define NOINIT		__attribute__((aligned(64), section(".noinit")))
#else
#define NOINIT		__attribute__((aligned(64)))
#endif
#define LINE		64UL

/* start.S */
void leave(u64 entry, u64 tree, u64 to, u64 from, u64 bytes, u64 icache) __attribute__((noreturn));
extern char leave_end[];

#ifdef __aarch64__
/* Caches. Every reader of the card needs them. */
#define CACHE_RANGE(name, op) \
static inline void name(u64 start, u64 end) \
{ \
	for (start &= ~(LINE - 1); start < end; start += LINE) \
		asm volatile("dc " op ", %0" : : "r" (start) : "memory"); \
	asm volatile("dsb sy" : : : "memory"); \
}
CACHE_RANGE(cache_drop, "ivac")		/* RAM is newer */
CACHE_RANGE(cache_write, "cvac")	/* the cache is newer */

static inline u64 counter(void)
{
	u64 v;

	asm volatile("isb; mrs %0, cntpct_el0" : "=r" (v));
	return v;
}
#endif
#define TICKS_MS	24000UL
#define TICKS_US	24UL

/*
 * The outcome of everything that can go wrong. ODD: something this code does
 * not know, so U-Boot starts instead, at once. BROKEN: the card or its
 * controller failed, so the unit restarts and U-Boot starts from a card that
 * the first stage has set up again.
 */
enum { OK = 0, ODD = -1, BROKEN = -2 };

/* card.c */
typedef void arrived_fn(u64 bytes, u64 to_come);
void card_renew(void);				/* check/stress.h */
int card_read(u32 sector, u64 to, u32 sectors, arrived_fn *arrived);
int card_leave(u32 sector, u64 to, u32 sectors, u64 at);
int card_going(void);
#define LIST_ENTRY	16
#define LIST_PIECE	0x10000UL
int card_read_slowly(u32 sector, u64 to, u32 sectors);
void card_open(void);

/* files.c, also built for the host's tests */
struct extent { u32 sector, sectors; };
#define EXTENTS 64
struct file { u32 bytes, extents; struct extent at[EXTENTS]; };
int files_open(void);
int file_find(const char *path, struct file *file);
int file_read(const struct file *file, u64 to, arrived_fn *arrived);

/* choice.c, also built for the host's tests */
struct choice { char kernel[256], archive[256], tree[256], arguments[1024]; };
int choice_parse(const char *text, u32 bytes, struct choice *choice);
/*
 * One try for a new build (README.md#a-new-build-that-hangs): the RTC word the
 * updater arms. Any other value means there is no trial.
 */
#define TRIAL_ARMED	0x42545231u	/* "BTR1": the next start is the new build's one try */
#define TRIAL_TRIED	0x42545232u	/* "BTR2": it has had it */
#define TRIAL_FAILED	0x42545230u	/* "BTR0": and did not say that it runs */
enum { TRIAL_NONE, TRIAL_NEW, TRIAL_AFTER };
int trial_step(u32 *word);

/* cpu.c */
void cpu_voltage(void);
void cpu_clock(void);
#define CPU_REPORT	48
void cpu_report(void *to);

/* unpack.c */
#define ARRIVING	1041UL		/* 24 MHz ticks in which the card delivers 1 KiB */
int unpack_kind(const void *start);	/* 0 unknown, 1 zstd, 2 zstd of branch.py's Image */
void unpack_begin(u64 from, u32 bytes, u64 to, u64 room, bool marked);
/* Unpack what has arrived, but start nothing that would outlast to_come. */
void unpack(u64 arrived, u64 to_come);
/* The whole frame is in RAM. to_come belongs to another file's read. */
void unpack_behind(u64 to_come);
/* Bytes unpacked, or 0 when the frame is not one, is damaged or is cut off. */
u64 unpack_end(void);

#endif
