// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Unpack a kernel that pair.py packed as two Brotli halves, one on this core and
 * one on the second, while the card still delivers them. Both write the finished
 * Image in place. README.md, "Two halves on two cores", has the reasons.
 *
 * The second core is switched on through BL31 once, here, and never off again.
 * After its half it waits in a reserved page until Linux takes it from there.
 * If it has not come when it is needed, this core takes its half.
 */
#include "boot.h"
#include "branch.h"
#include "pair.h"
#include <brotli/decode.h>
#include <linux/xxhash.h>

#define FEED	0x2000UL		/* packed bytes at once, below 1 ms */
#define FEED_TICKS	(1 * TICKS_MS)
#define PSCI_CPU_ON	0xc4000003UL
/* Offsets in the page the core waits in, as in start.S. A line for each writer. */
#define PARKED		0		/* the second core: it uses no other memory now */
#define HERE		4		/* the second core: BL31 started it */
#define TAKEN		128		/* this core: too late, its half is taken */
#define SECOND		136		/* this core: where its work begins */
#define PEN_CODE	192

struct half {
	BrotliDecoderState *state;
	struct xxh64_state hash;
	u64 used, whole;		/* packed bytes */
	u64 at, end;			/* where its Image bytes go */
	u64 memory, memory_end;
	u32 part, parts;		/* the bytes of a word that is not whole yet */
	bool finished, failed;
} __attribute__((aligned(64)));

static struct half half[2];
static struct pair_head head;		/* a copy: the card has yet to send the real one */
static const u8 *source;
static u64 arrived __attribute__((aligned(64)));
static bool second_on, second_done, taken;

static void *take(void *of, size_t bytes)
{
	struct half *h = of;
	u64 at = h->memory;

	bytes = (bytes + 63) & ~63UL;
	if (bytes > h->memory_end - at)
		return NULL;
	h->memory = at + bytes;
	return (void *)at;
}

static void keep(void *of, void *what)
{
	(void)of;
	(void)what;
}

/* Turns of 64 KiB, first half first, then what is left of the first and of the second. */
static u64 place_of(u32 which, u64 used, u64 *run)
{
	u64 turns = (head.packed[0] < head.packed[1] ? head.packed[0] : head.packed[1]) / PAIR_TURN;
	u64 rest = used - turns * PAIR_TURN;

	if (used < turns * PAIR_TURN) {
		*run = PAIR_TURN - used % PAIR_TURN;
		return sizeof(head) + (2 * (used / PAIR_TURN) + which) * PAIR_TURN + used % PAIR_TURN;
	}
	*run = head.packed[which] - used;
	return sizeof(head) + 2 * turns * PAIR_TURN + rest +
	       (which ? head.packed[0] - turns * PAIR_TURN : 0);
}

/* The decoder's bytes on their way to the Image, whole words at a time. */
static bool put(struct half *h, const u8 *from, u64 bytes)
{
	if (bytes > h->end - h->at - h->parts)
		return false;
	for (; h->parts && bytes; bytes--) {
		h->part |= (u32)*from++ << 8 * h->parts;
		if (++h->parts < 4)
			continue;
		*(u32 *)h->at = branch_undo(h->part, h->at - KERNEL);
		h->at += 4;
		h->part = h->parts = 0;
	}
	for (; bytes >= 4; bytes -= 4, from += 4, h->at += 4)
		*(u32 *)h->at = branch_undo(get_unaligned((const u32 *)from), h->at - KERNEL);
	for (; bytes; bytes--)
		h->part |= (u32)*from++ << 8 * h->parts++;
	return true;
}

/* One helping of what is there. False when this half has nothing to do now. */
static bool feed(u32 which, u64 there)
{
	struct half *h = &half[which];
	BrotliDecoderResult result;
	const u8 *next;
	size_t left, none = 0;
	u64 at, run;

	if (h->finished || h->failed)
		return false;
	at = place_of(which, h->used, &run);
	left = run < FEED ? run : FEED;
	if (there < at + left)
		return false;
	next = source + at;
	xxh64_update(&h->hash, next, left);
	h->used += left;
	do {
		result = BrotliDecoderDecompressStream(h->state, &left, &next, &none, NULL, NULL);
		while (BrotliDecoderHasMoreOutput(h->state)) {
			size_t bytes = 0;
			const u8 *from = BrotliDecoderTakeOutput(h->state, &bytes);

			if (!put(h, from, bytes))
				goto failed;
		}
	} while (result == BROTLI_DECODER_RESULT_NEEDS_MORE_OUTPUT);
	if (result == BROTLI_DECODER_RESULT_NEEDS_MORE_INPUT && !left && h->used < h->whole)
		return true;
	if (result != BROTLI_DECODER_RESULT_SUCCESS || left || h->used != h->whole ||
	    h->at + h->parts != h->end || xxh64_digest(&h->hash) != head.hash[which])
		goto failed;
	for (at = h->at; h->parts; h->parts--, h->part >>= 8)
		*(u8 *)at++ = h->part;
	h->finished = true;
	return true;
failed:
	h->failed = true;
	return false;
}

/* start.S enters here on the second core, with the MMU and both caches on. */
void pair_second(void)
{
	while (!half[1].finished && !half[1].failed)
		if (!feed(1, __atomic_load_n(&arrived, __ATOMIC_ACQUIRE)))
			asm volatile("wfe");
	__atomic_store_n(&second_done, true, __ATOMIC_RELEASE);
}

_Static_assert(PEN == 0x4bff1000 && PARKED == 0 && HERE == 4 && TAKEN == 128 && SECOND == 136 && PEN_CODE == 192,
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
	const struct pair_head *h = start;
	static const u32 mark[4] = { 0x184d2a5b, sizeof(*h) - 8, 0x366d7261, 0x00322d34 };

	return !memcmp(h, mark, sizeof(mark));
}

/* The head is in the sector that was looked at, before the kernel's read. */
bool pair_begin(const struct pair_head *first, u64 from, u32 bytes, u64 room)
{
	int i;

	head = *first;
	source = (const u8 *)from;
	if ((u64)head.packed[0] + head.packed[1] + sizeof(head) != bytes || !head.packed[0] || !head.packed[1] ||
	    bytes > PAIR_MEMORY - STAGED || head.image > room || head.split >= head.image || !head.split || head.split & 3)
		return false;
	for (i = 0; i < 2; i++) {
		struct half *h = &half[i];

		h->memory = PAIR_MEMORY + i * PAIR_MEMORY_EACH;
		h->memory_end = h->memory + PAIR_MEMORY_EACH;
		h->whole = head.packed[i];
		h->at = KERNEL + (i ? head.split : 0);
		h->end = KERNEL + (i ? head.image : head.split);
		h->state = BrotliDecoderCreateInstance(take, keep, h);
		if (!h->state)
			return false;
		xxh64_reset(&h->hash, 0);
		xxh64_update(&h->hash, &head, offsetof(struct pair_head, hash));	/* the sizes too */
	}
	second_on = switch_on();
	return true;
}

/* Linux gets a core that BL31 calls on, even one that has not come yet. */
bool pair_second_on(void)
{
	return second_on;
}

/* As unpack(): nothing that would outlast to_come. */
void pair_unpack(u64 there, u64 to_come)
{
	u64 until = counter() + (to_come >> 10) * ARRIVING;

	if (there > sizeof(head) + (u64)head.packed[0] + head.packed[1])
		there = sizeof(head) + (u64)head.packed[0] + head.packed[1];
	__atomic_store_n(&arrived, there, __ATOMIC_RELEASE);
	asm volatile("dsb ish; sev");
	while (!to_come || counter() + FEED_TICKS < until) {
		if (!feed(0, there) && ((second_on && !taken) || !feed(1, there)))
			return;
		bird_panel_poll();
	}
}

/* Bytes of the Image, or 0. On return the second core uses no memory but its page. */
u64 pair_end(void)
{
	u64 since;

	pair_unpack(~0UL, 0);
	if (second_on && !told_by_second(HERE))
		take_over();
	since = counter();
	while (second_on && !taken) {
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
	return half[0].finished && half[1].finished ? head.image : 0;
}
