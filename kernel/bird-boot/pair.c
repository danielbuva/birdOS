// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Unpack a kernel that pair.py packed as two halves, one on this core and
 * one on the second, while the card still delivers them. Both write the finished
 * Image in place. README.md, "Two halves on two cores", has the reasons.
 *
 * The second core is switched on through BL31 once, here, and never off again.
 * After its half it waits in a reserved page until Linux takes it from there.
 * If it has not come when it is needed, this core takes its half.
 */
#include "boot.h"
#include "halves.h"

#define FEED_TICKS	(FEED_US * TICKS_MS / 1000)
#define PSCI_CPU_ON	0xc4000003UL
/* Offsets in the page the core waits in, as in start.S. A line for each writer. */
#define PARKED		0		/* the second core: it uses no other memory now */
#define HERE		4		/* the second core: BL31 started it */
#define RELEASE		64		/* Linux: where it goes next */
#define TAKEN		128		/* this core: too late, its half is taken */
#define SECOND		136		/* this core: where its work begins */
#define MAP		144		/* this core: the page table of both */
#define PEN_CODE	192

static u64 arrived __attribute__((aligned(64)));
static bool second_on, second_done, taken;
#ifdef STRESS
static bool second_began;
#endif

#ifdef MIDDLE
#define TOLD		((u64 *)(PEN + MIDDLE_TOLD))
#define STEP_MARK	0xdeadb12d	/* card.c's, and no fourth word of a step in the file is the same (middle.py) */

static u64 middle_at;			/* the archive's file in memory, as soon as the card sends it */

u64 pair_middle(void)
{
	return head.middle;
}

/* The controller tells what is there by 64 KiB. This tells it sooner. */
void pair_middle_marks(u64 to)
{
	u64 at;

	for (at = to + MIDDLE_STEP; at <= to + head.middle; at += MIDDLE_STEP) {
		*(u32 *)(at - 4) = STEP_MARK;
		cache_write(at - 4, at);
	}
}

void pair_middle_begin(u64 to)
{
	__atomic_store_n(&middle_at, to, __ATOMIC_RELEASE);
	asm volatile("dsb ish; sev");
}

/*
 * So many bytes of the file have come. A step counts when the one after it has come too, and the last one a while later: the
 * mark is a step's last word, and the controller writes in turn. A piece that came damaged fails its sum.
 */
static u64 middle_there(void)
{
	static u64 seen;		/* steps */
	u64 before = seen, there;

	while (seen < head.middle / MIDDLE_STEP) {
		u64 last = middle_at + (seen + 1) * MIDDLE_STEP - 4;

		cache_drop(last, last + 4);
		if (*(volatile u32 *)last == STEP_MARK)
			break;
		seen++;
	}
	if (seen != before) {
		if (seen == head.middle / MIDDLE_STEP)
			for (there = counter(); counter() - there < 20 * TICKS_US;)
				;
		/* Lines fetched ahead of the controller hold what was there before. */
		cache_drop(middle_at + (before ? before - 1 : 0) * MIDDLE_STEP, middle_at + seen * MIDDLE_STEP);
	}
	return seen == head.middle / MIDDLE_STEP ? head.middle : seen ? (seen - 1) * MIDDLE_STEP : 0;
}

static bool middle_known(const struct middle_head *m)
{
	return m->mark[0] == 0x44494d42 && m->mark[1] == 0x31454c44 && m->bytes && !(m->bytes % 4096) && !(m->at % 4096) &&
	       m->at >= head.image && m->at < KERNEL_ROOM && m->bytes <= KERNEL_ROOM - m->at &&
	       m->pieces == (m->bytes + MIDDLE_PIECE - 1) / MIDDLE_PIECE && m->pieces <= MIDDLE_PIECES &&
	       (m->packed + sizeof(*m) + MIDDLE_EACH - 1) / MIDDLE_EACH <= (head.middle + MIDDLE_FILE - 1) / MIDDLE_FILE;
}

/* On the second core Linux runs meanwhile and reads TOLD. */
static void middle_unpack(void)
{
	static struct middle_head m;
	struct half *h = &half[2];
	u64 told = 0, begin;
#ifdef RG35XXSP
	/* Only the helper publishes second_done before entering here. It must
	 * never touch the panel, even after Linux has taken over the pins. */
	bool primary = !__atomic_load_n(&second_done, __ATOMIC_ACQUIRE);
#endif

	while (!__atomic_load_n(&middle_at, __ATOMIC_ACQUIRE))
		asm volatile("wfe");
	while (middle_there() < MIDDLE_DATA + sizeof(m))
#ifdef RG35XXSP
		if (primary)
			bird_panel_poll();
#else
		;
#endif
	m = *(const struct middle_head *)(middle_at + MIDDLE_DATA);
	TOLD[1] = xxh64(&m, sizeof(m), 0);
	if (!middle_known(&m))
		goto failed;
	middle_source = (const u8 *)middle_at;
	h->whole = m.packed;
	begin = h->at = image_at + m.at;
	h->end = h->at + m.bytes;
	/* Where the second half was unpacked. It is done. */
	h->memory = PAIR_MEMORY + PAIR_MEMORY_EACH;
	h->memory_end = h->memory + MIDDLE_ROOM;
	if (!half_open(h, h->memory, MIDDLE_ROOM))
		goto failed;
	while (told < m.bytes) {
		bool fed = feed(2, middle_there());
		u64 bytes, since = counter();

#ifdef RG35XXSP
		if (primary)
			bird_panel_poll();
#endif
		if (h->failed)
			goto failed;
		/* The last piece counts when the decoder has taken every byte. */
		while ((bytes = m.bytes - told < MIDDLE_PIECE ? m.bytes - told : MIDDLE_PIECE) &&
		       h->at >= begin + told + bytes && (told + bytes < m.bytes || h->finished)) {
			if (xxh64((void *)(begin + told), bytes, 0) != m.sum[told / MIDDLE_PIECE])
				goto failed;
			told += bytes;
			__atomic_store_n(&TOLD[0], told, __ATOMIC_RELEASE);
		}
		while (!fed && counter() - since < 5 * TICKS_US)
			;
	}
	TOLD[2] = counter();		/* only for Linux's log */
	return;
failed:
	__atomic_store_n(&TOLD[0], MIDDLE_FAILED, __ATOMIC_RELEASE);
}
#endif

/* start.S enters here on the second core, with the MMU and both caches on. */
#ifndef MIDDLE
void pair_second(void)
#else
bool pair_second(void)			/* True: Linux runs by now, or soon. */
#endif
{
#ifdef STRESS
	__atomic_store_n(&second_began, true, __ATOMIC_RELEASE);
#endif
	while (!half[1].finished && !half[1].failed)
		if (!feed(1, __atomic_load_n(&arrived, __ATOMIC_ACQUIRE)))
			asm volatile("wfe");
#ifdef MIDDLE
	if (head.middle && half[1].finished) {
		/* Linux begins with its caches off, and what it finds then has to be in memory. The first core writes back the L2. */
		near_write();
		__atomic_store_n(&second_done, true, __ATOMIC_RELEASE);
		middle_unpack();
		return true;
	}
#endif
	__atomic_store_n(&second_done, true, __ATOMIC_RELEASE);
#ifdef MIDDLE
	return false;
#endif
}

_Static_assert(PEN == 0x4bff1000 && PARKED == 0 && HERE == 4 && RELEASE == 64 && TAKEN == 128 && SECOND == 136 && MAP == 144 && PEN_CODE == 192,
	       "start.S has the same numbers");

static u32 cpu_on(u64 core, u64 entry, u64 context)
{
	register u64 x0 asm("x0") = PSCI_CPU_ON;
	register u64 x1 asm("x1") = core;
	register u64 x2 asm("x2") = entry;
	register u64 x3 asm("x3") = context;

	asm volatile("dsb sy; smc #0" : "+r" (x0), "+r" (x1), "+r" (x2), "+r" (x3) : :
		     "x4", "x5", "x6", "x7", "x8", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17",
		     "memory", "cc");
	return x0;
}

static bool switch_on(void)
{
	memset((void *)PEN, 0, PEN_ROOM);
	*(u64 *)(PEN + SECOND) = (u64)second;
	asm("mrs %0, ttbr0_el2" : "=r" (*(u64 *)(PEN + MAP)));
	memcpy((void *)(PEN + PEN_CODE), arrive, pen_end - arrive);
	cache_write(PEN, PEN + PEN_ROOM);
	return !cpu_on(1, PEN + PEN_CODE, PEN);
}

/* What the second core wrote with its caches off. */
static bool told_by_second(u64 what)
{
	cache_drop(PEN + what, PEN + what + 4);
	return *(volatile u32 *)(PEN + what);
}

/*
 * Do the second half here if that core has not come. It writes HERE, then reads
 * TAKEN. This core writes TAKEN, then reads HERE. So at least one of them sees the
 * other, and a core that comes later goes to its pen and touches nothing.
 */
static void take_over(void)
{
	*(volatile u32 *)(PEN + TAKEN) = 1;
	cache_write(PEN + TAKEN, PEN + TAKEN + 4);
	taken = !told_by_second(HERE);
}

bool pair_known(const void *start)
{
#ifdef ZSTD_HALVES
	/* The same file with other halves. card.py looks for these four bytes in START too. */
	return halves_mark(start) && !memcmp((const struct pair_head *)start + 1, "\x28\xb5\x2f\xfd", 4);
#else
	return halves_mark(start);
#endif
}

/* The head is in the sector that was looked at, before the kernel's read. */
bool pair_begin(const struct pair_head *first, u64 from, u32 bytes, u64 room)
{
	int i;

	if (!halves_known(first, from, bytes, KERNEL, room) || bytes > PAIR_MEMORY - STAGED)
		return false;
	for (i = 0; i < 2; i++)
		if (!half_begin(i, PAIR_MEMORY + i * PAIR_MEMORY_EACH, PAIR_MEMORY_EACH))
			return false;
	second_on = switch_on();
	return true;
}

/* Linux gets a core that BL31 calls on, even one that has not come yet. */
bool pair_second_on(void)
{
	return second_on;
}

static u64 come_so_far(u64 there)
{
	if (there > sizeof(head) + (u64)head.packed[0] + head.packed[1])
		there = sizeof(head) + (u64)head.packed[0] + head.packed[1];
	__atomic_store_n(&arrived, there, __ATOMIC_RELEASE);
	asm volatile("dsb ish; sev");
	return there;
}

static bool one(u64 there)
{
	return feed(0, there) || (!(second_on && !taken) && feed(1, there));
}

/* As unpack(): nothing that would outlast to_come. */
void pair_unpack(u64 there, u64 to_come)
{
	u64 until = counter() + (to_come >> 10) * ARRIVING;

	there = come_so_far(there);
	while ((!to_come || counter() + FEED_TICKS < until) && one(there))
		bird_panel_poll();
}

/* While the card sends something else: a block, and back to the card. */
void pair_unpack_one(u64 there)
{
	one(come_so_far(there));
}

/* Bytes of the Image, or 0. On return the second core uses no memory but its page. Or it goes on with the middle part, and only that. */
u64 pair_end(void)
{
	u64 since;

	pair_unpack(~0UL, 0);
	if (second_on && !told_by_second(HERE))
		take_over();
	since = counter();
	while (second_on && !taken) {
#ifdef MIDDLE
		if (head.middle && __atomic_load_n(&second_done, __ATOMIC_ACQUIRE) && half[1].finished)
			break;
#endif
		if (told_by_second(PARKED)) {
			if (__atomic_load_n(&second_done, __ATOMIC_ACQUIRE))
				break;
			taken = true;			/* it came too late and left its half alone */
		}
		/* It may still write. Only a restart stops it. */
		if (counter() - since > 1000 * TICKS_MS)
			return 0;
		bird_panel_poll();
	}
	if (taken)
		pair_unpack(~0UL, 0);
#ifdef MIDDLE
	/* Nobody else does it. A damaged one is Linux's to find. */
	if (head.middle && half[1].finished && (taken || !second_on))
		middle_unpack();
#endif
	return half[0].finished && half[1].finished ? head.image : 0;
}
#ifdef STRESS
#include "check/stress.h"
#endif
