/* SPDX-License-Identifier: GPL-2.0-or-later */
/* bird-boot: the one page that everything in it shares. See README.md. */
#ifndef BOOT_H
#define BOOT_H

#include "compat.h"
#include "agreement.h"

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

/*
 * Unfinished starts, counted where U-Boot counts them (its safe patch), with
 * the same meaning. A start that this code did not finish is U-Boot's.
 */
#define COUNT		0x07000118UL	/* an RTC word that survives a restart */
#define COUNT_MAGIC	0x42534600u

/*
 * With BESIDE: which of the build's two kernels START takes. README.md, "The word", has the table, and
 * tools/system/bird-unfinished.h moves it on once a start is done. The upper bytes are the build's name.
 */
#define FORM		0x0700010cUL
#define FORM_FAST	0x00		/* and 0x01 */
#define FORM_TRY	0x1a
#define FORM_TRYING	0x21
#define FORM_FAST_3V3	0x30		/* and 0x31 */
#define FORM_UBOOT	0x40
#define FORM_BATTERY	20		/* percent, for the one try */

/* start.S */
void leave(u64 entry, u64 tree, u64 to, u64 from, u64 bytes, u64 icache) __attribute__((noreturn));
extern char leave_end[];
/* go.c */
void go(u64 entry, u64 tree, u64 to, u64 from, u64 bytes, u64 icache) __attribute__((noreturn));
/* boot.c: all but the first part. Here it is a call, with TWO_PARTS a file of its own. */
start_fn start_linux;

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

#define WATCHDOG	0x030090a0UL
#define WATCHDOG_16S	0xb1
#define WATCHDOG_HALF_S	1

static inline void watchdog(u32 mode)
{
	writel(1, WATCHDOG + 0x14);	/* resets the whole system */
	writel(mode, WATCHDOG + 0x18);
	writel(0x0a57 << 1 | 1, WATCHDOG + 0x10);
}
#endif
#ifdef __aarch64__
/* BL31 does it, as for Linux: PSCI's SYSTEM_OFF. */
static inline void power_off(void)
{
	register u64 call asm("x0") = 0x84000008;

	asm volatile("smc #0" : "+r" (call) : : "x1", "x2", "x3", "x4", "x5", "x6", "x7", "x8", "x9", "x10", "x11", "x12",
		     "x13", "x14", "x15", "x16", "x17", "memory");
}
#else
static inline void power_off(void) {}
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
void card_meanwhile(void (*work)(void));
void card_open(void);
u64 card_opened(void);
void card_resume(u64 opened);			/* its time limit began in the first part */
void card_slowly(bool slowly);			/* whole reads without DMA, after a failed start */

/* files.c, also built for the host's tests */
struct extent { u32 sector, sectors; };
#define EXTENTS 64
struct file { u32 bytes, extents; struct extent at[EXTENTS]; };
int files_open(void);
void files_give(struct start_told *told);	/* what was read of the folders so far */
int files_take(const struct start_told *told);
/* Reads what file_find() is about to need, in one go. Leaving it out changes nothing but the time. */
int files_ahead(const char *path, const char *other);
int file_find(const char *path, struct file *file);
int file_read(const struct file *file, u64 to, arrived_fn *arrived);
int file_read_rest(const struct file *file, u64 to, u32 there, arrived_fn *arrived);	/* THERE: so many bytes have come already */

/* choice.c, also built for the host's tests */
struct choice { char kernel[256], archive[256], tree[256], arguments[1024]; };
int choice_kernel(const char *text, u32 bytes, char path[256]);
bool choice_edited(const char *text, u32 bytes);
bool choice_word(const char *text, u32 bytes, const char *word);
int choice_parse(const char *text, u32 bytes, struct choice *choice);

/* cpu.c */
void cpu_voltage(void);
int battery_percent(void);	/* or -1 */
void cpu_clock(void);
#define CPU_REPORT	48
void cpu_report(void *to);

#ifndef CARD18
#define ARRIVING	1041UL		/* 24 MHz ticks in which the card delivers 1 KiB */
#else
/* faster.c */
extern u64 arriving_ticks;
#define ARRIVING	arriving_ticks
int card_faster(u32 mhz, u32 *rca, int (*part)(u32 side));
void card_words(int mhz, u32 words[5]);
void card_proven(void);
#define CARD_AT_SPEED	6
#ifdef WHY
/* A trial wants to know more. Of a card that was at 1.8 V already: 1 its modes, 2 the pins, 3 the fast mode, 4 heard at the first point. */
#define CARD_STEPS	10	/* 7 the kernel found, 8 the archive found, 9 the kernel's first piece */
#define CARD_STAMP(n)	(!!(card_steps[n] = card_steps[n] ? card_steps[n] : counter()))	/* true */
#else
#define CARD_STEPS	7	/* asked, reset, its own waiting, ready, at 1.8 V, chosen, at speed */
#define CARD_STAMP(n)	true
#endif
extern u64 card_steps[CARD_STEPS];
extern u32 card_again;		/* commands asked once more after the switch */
#define CARD_SWITCH 6
extern u32 card_switch[CARD_SWITCH];
#endif
#if !defined(HALVES_ONLY) || defined(BESIDE)
/* unpack.c */
int unpack_kind(const void *start);	/* 0 unknown, 1 zstd, 2 zstd of branch.py's Image */
void unpack_begin(u64 from, u32 bytes, u64 to, u64 room, bool marked);
/* Unpack what has arrived, but start nothing that would outlast to_come. */
void unpack(u64 arrived, u64 to_come);
/* The whole frame is in RAM. to_come belongs to another file's read. */
void unpack_behind(u64 to_come);
/* Bytes unpacked, or 0 when the frame is not one, is damaged or is cut off. */
u64 unpack_end(void);
#else
/* START of a build whose kernel is pair.py's. Any other is one it does not know. */
static inline int unpack_kind(const void *start) { return 0; }
static inline void unpack_begin(u64 from, u32 bytes, u64 to, u64 room, bool marked) { }
static inline void unpack(u64 arrived, u64 to_come) { }
static inline void unpack_behind(u64 to_come) { }
static inline u64 unpack_end(void) { return 0; }
#endif

#endif
