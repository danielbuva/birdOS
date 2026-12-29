// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Unpack a kernel that pair.py packed as many small frames, on all four cores, while the card still delivers them. In place of
 * pair.c, with the same calls. README.md, "Many frames on four cores", has the reasons.
 *
 * Every frame is unpacked by itself, right into its place in the Image. A core takes the next one that is there and nobody has.
 * So no core has a share of its own, and one that comes late or never costs only its help. After the kernel the three helpers do
 * the same with the middle part (middle.h), while Linux already runs on the first core. BL31 switches each of them on once, here.
 * Then it waits in a reserved page of its own until Linux takes it from there.
 */
#include "boot.h"
#include "branch.h"
#include "pair.h"
#include "middle.h"
#include <linux/xxhash.h>
#define ZSTD_STATIC_LINKING_ONLY
#include <linux/zstd_lib.h>

#define FRAME		MIDDLE_FRAME	/* of the Image, or less in the last one */
#define FEED_TICKS	(2000 * TICKS_US)	/* more than any frame takes */
#define WORK		0x30000UL	/* the decoder's own memory */
#define EACH		0x100000UL	/* a core's: that, and a frame that lies in two pieces */
#define PSCI_CPU_ON	0xc4000003UL
/* Offsets in the page a core waits in, as in start.S. A line for each writer. */
#define PARKED		0		/* that core: it uses no other memory now */
#define HERE		4		/* that core: BL31 started it */
#define RELEASE		64		/* Linux: where it goes next */
#define TAKEN		128		/* the first core: too late, it isn't waited for */
#define SECOND		136		/* the first core: where its work begins */
#define MAP		144		/* the first core: the page table of all */
#define PEN_CODE	192

#define TOLD		((u64 *)(PEN + MIDDLE_TOLD))
#define STEP_MARK	0xdeadb12d	/* card.c's, and no fourth word of a step in the file is the same (middle.py) */

struct frames {
	const struct frame *list;
	const u8 *from;
	u64 to, bytes, begins;			/* where it goes, how much, and its place in the Image */
	u32 count, failed;
	u32 place[FRAMES + 1];			/* packed bytes in front of each */
	u32 next __attribute__((aligned(64)));	/* the first that nobody has */
	u32 finished;
	u8 done[FRAMES];
};

static struct frames kernel, middle;
static struct pair_head head;
static struct frame list[FRAMES];
static struct middle_head plan;
static u64 arrived __attribute__((aligned(64)));	/* bytes of the kernel's file */
static u64 middle_at, middle_come;			/* the archive's file in memory, and its bytes that are there */
static u32 looking, planning, planned;
static bool on[CORES], taken[CORES], clean[CORES];
u8 other_stacks[CORES - 2][0x8000] NOINIT;	/* start.S */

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
 * mark is a step's last word, and the controller writes in turn. A frame that came damaged fails its sum. One core looks at a time.
 */
static u64 middle_there(void)
{
	static u64 seen;		/* steps */
	u64 before, there;

	if (__atomic_exchange_n(&looking, 1, __ATOMIC_ACQUIRE))
		return __atomic_load_n(&middle_come, __ATOMIC_ACQUIRE);
	before = seen;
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
		/* Lines fetched ahead of the controller hold what was there before. Nobody has read them: they weren't told of yet. */
		cache_drop(middle_at + (before ? before - 1 : 0) * MIDDLE_STEP, middle_at + seen * MIDDLE_STEP);
	}
	there = seen == head.middle / MIDDLE_STEP ? head.middle : seen ? (seen - 1) * MIDDLE_STEP : 0;
	__atomic_store_n(&middle_come, there, __ATOMIC_RELEASE);
	__atomic_store_n(&looking, 0, __ATOMIC_RELEASE);
	return there;
}

/* The kernel's frames lie behind each other. The middle part is in fields of many files. */
static u64 end_of(const struct frames *f, u32 at)
{
	u64 last = f->place[at + 1] - 1;

	return f == &kernel ? last + 1 : last / MIDDLE_EACH * MIDDLE_FILE + MIDDLE_DATA + last % MIDDLE_EACH + 1;
}

static const u8 *source_of(const struct frames *f, u32 at, u8 *bridge)
{
	u64 from = f->place[at], bytes = f->place[at + 1] - from, done, run;

	if (f == &kernel)
		return f->from + from;
	if (from / MIDDLE_EACH == (from + bytes - 1) / MIDDLE_EACH)
		return f->from + from / MIDDLE_EACH * MIDDLE_FILE + MIDDLE_DATA + from % MIDDLE_EACH;
	for (done = 0; done < bytes; done += run, from += run) {
		run = MIDDLE_EACH - from % MIDDLE_EACH;
		if (run > bytes - done)
			run = bytes - done;
		memcpy(bridge + done, f->from + from / MIDDLE_EACH * MIDDLE_FILE + MIDDLE_DATA + from % MIDDLE_EACH, run);
	}
	return bridge;
}

static bool unpack_frame(const struct frames *f, u32 at, u32 core)
{
	u64 memory = PAIR_MEMORY + PAIR_MEMORY_EACH + core * EACH, i;
	u64 bytes = at + 1 < f->count ? FRAME : f->bytes - at * FRAME;
	u32 packed = f->place[at + 1] - f->place[at], place = f->begins + at * FRAME;
	const u8 *from = source_of(f, at, (u8 *)memory + WORK);
	u32 *to = (u32 *)(f->to + at * FRAME);
	static ZSTD_DCtx *state[CORES];

	if (!state[core])
		state[core] = ZSTD_initStaticDCtx((void *)memory, WORK);
	if (!state[core] || xxh64(from, packed, 0) != f->list[at].sum ||
	    ZSTD_decompressDCtx(state[core], to, bytes, from, packed) != bytes)
		return false;
	/* Each word is undone from itself and its place alone. Most are neither a BL nor an ADRP. */
	for (i = 0; i < bytes / 4; i++)
		if ((to[i] & 0x98000000) == 0x90000000)		/* what both have in common */
			to[i] = branch_undo(to[i], place + i * 4);
	return true;
}

/* Linux runs what lies in front of the first frame that isn't there yet. */
static void tell(struct frames *f, u32 at)
{
	u64 before = __atomic_load_n(&TOLD[0], __ATOMIC_RELAXED), bytes;

	/* Of two cores that are done at once the later one sees both, so these are in one order for all. */
	__atomic_store_n(&f->done[at], 1, __ATOMIC_SEQ_CST);
	for (at = before / FRAME; at < f->count && __atomic_load_n(&f->done[at], __ATOMIC_SEQ_CST); at++)
		;
	bytes = at < f->count ? at * FRAME : f->bytes;
	while (before < bytes && !__atomic_compare_exchange_n(&TOLD[0], &before, bytes, false, __ATOMIC_RELEASE, __ATOMIC_RELAXED))
		;
}

enum { DONE, NOT_YET, NO_MORE };

static int step(struct frames *f, u64 there, u32 core)
{
	u32 at = __atomic_load_n(&f->next, __ATOMIC_RELAXED);

	do {
		if (at >= f->count || __atomic_load_n(&f->failed, __ATOMIC_RELAXED))
			return NO_MORE;
		if (there < end_of(f, at))
			return NOT_YET;
	} while (!__atomic_compare_exchange_n(&f->next, &at, at + 1, false, __ATOMIC_RELAXED, __ATOMIC_RELAXED));
	if (!unpack_frame(f, at, core)) {
		__atomic_store_n(&f->failed, 1, __ATOMIC_RELEASE);
		if (f == &middle)
			__atomic_store_n(&TOLD[0], MIDDLE_FAILED, __ATOMIC_RELEASE);
		return NO_MORE;
	}
	if (f == &middle)
		tell(f, at);
	if (__atomic_add_fetch(&f->finished, 1, __ATOMIC_ACQ_REL) == f->count && f == &middle)
		TOLD[2] = counter();		/* only for Linux's log */
	return DONE;
}

static bool lay_out(struct frames *f, const struct frame *frames, u32 count, u64 bytes, u64 begins, u64 first)
{
	u32 i;

	if (!count || count > FRAMES || (bytes + FRAME - 1) / FRAME != count)
		return false;
	f->place[0] = first;
	for (i = 0; i < count; i++) {
		if (!frames[i].packed || frames[i].packed > EACH - WORK)
			return false;
		f->place[i + 1] = f->place[i] + frames[i].packed;
	}
	f->list = frames;
	f->to = KERNEL + begins;
	f->bytes = bytes;
	f->begins = begins;
	f->count = count;
	return true;
}

/* On the helpers Linux runs meanwhile and reads TOLD. The first of them that comes looks at the plan. */
static void middle_unpack(u32 core)
{
	int did;

	while (!__atomic_load_n(&middle_at, __ATOMIC_ACQUIRE))
		asm volatile("wfe");
	if (!__atomic_exchange_n(&planning, 1, __ATOMIC_RELAXED)) {
		while (middle_there() < MIDDLE_DATA + sizeof(plan))
			;
		plan = *(const struct middle_head *)(middle_at + MIDDLE_DATA);
		TOLD[1] = xxh64(&plan, sizeof(plan), 0);
		middle.from = (const u8 *)middle_at;
		if (plan.mark[0] != 0x44494d42 || plan.mark[1] != 0x32454c44 || plan.bytes % 4096 || plan.at % 4096 ||
		    plan.at < head.image || plan.at >= KERNEL_ROOM || plan.bytes > KERNEL_ROOM - plan.at || plan.count > MIDDLE_FRAMES ||
		    !lay_out(&middle, plan.list, plan.count, plan.bytes, plan.at, sizeof(plan)) || middle.place[plan.count] != sizeof(plan) + plan.packed ||
		    end_of(&middle, plan.count - 1) > head.middle) {
			middle.failed = 1;
			__atomic_store_n(&TOLD[0], MIDDLE_FAILED, __ATOMIC_RELEASE);
		}
		__atomic_store_n(&planned, 1, __ATOMIC_RELEASE);
	}
	while (!__atomic_load_n(&planned, __ATOMIC_ACQUIRE))
		;
	while ((did = step(&middle, middle_there(), core)) != NO_MORE) {
		u64 since = counter();

		while (did == NOT_YET && counter() - since < 5 * TICKS_US)
			;
	}
}

/* start.S enters here on each helper, with the MMU and both caches on. True: Linux runs by now, or soon. */
bool pair_second(u32 core)
{
	int did;

	while ((did = step(&kernel, __atomic_load_n(&arrived, __ATOMIC_ACQUIRE), core)) != NO_MORE)
		if (did == NOT_YET)
			asm volatile("wfe");
	/* Linux begins with its caches off, and what it finds then has to be in memory. The first core writes back the L2. */
	near_write();
	__atomic_store_n(&clean[core], true, __ATOMIC_RELEASE);
	if (head.middle && !kernel.failed)
		middle_unpack(core);
	return true;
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

static bool switch_on(u32 core)
{
	u64 pen = PEN_OF(core);

	memset((void *)pen, 0, PEN_ROOM);
	*(u64 *)(pen + SECOND) = (u64)second;
	asm("mrs %0, ttbr0_el2" : "=r" (*(u64 *)(pen + MAP)));
	memcpy((void *)(pen + PEN_CODE), arrive, pen_end - arrive);
	cache_write(pen, pen + PEN_ROOM);
	return !cpu_on(core, pen + PEN_CODE, pen);
}

/* What a helper wrote with its caches off. */
static bool told_by(u32 core, u64 what)
{
	u64 at = PEN_OF(core) + what;

	cache_drop(at, at + 4);
	return *(volatile u32 *)at;
}

bool pair_known(const void *start)
{
	static const u32 mark[4] = { 0x184d2a5b, sizeof(struct pair_head) - 8, 0x366d7261, 0x00662d34 };

	return !memcmp(start, mark, sizeof(mark));
}

/* The head and its list are in the first piece of the kernel that came. */
bool pair_begin(const struct pair_head *first, u64 from, u32 bytes, u64 room)
{
	struct xxh64_state sum;
	u32 core;

	head = *first;
	if (!pair_known(&head) || !head.count || head.count > FRAMES || head.image > room || bytes > PAIR_MEMORY - STAGED)
		return false;
	memcpy(list, first + 1, head.count * sizeof(*list));
	xxh64_reset(&sum, 0);
	xxh64_update(&sum, &head, offsetof(struct pair_head, sum));
	xxh64_update(&sum, list, head.count * sizeof(*list));
	if (xxh64_digest(&sum) != head.sum || !lay_out(&kernel, list, head.count, head.image, 0, sizeof(head) + head.count * sizeof(*list)) ||
	    kernel.place[head.count] != bytes)
		return false;
	kernel.from = (const u8 *)from;
	for (core = 1; core < CORES; core++)
		on[core] = switch_on(core);
	return true;
}

bool pair_second_on(void)
{
	return on[1] || on[2] || on[3];
}

/* Linux gets every core that BL31 calls on, even one that has not come yet. */
bool pair_is_on(u32 core)
{
	return on[core];
}

static bool one(u64 there)
{
	return step(&kernel, there, 0) == DONE;
}

static void come_so_far(u64 there)
{
	__atomic_store_n(&arrived, there, __ATOMIC_RELEASE);
	asm volatile("dsb ish; sev");
}

/* As unpack(): nothing that would outlast to_come. */
void pair_unpack(u64 there, u64 to_come)
{
	u64 until = counter() + (to_come >> 10) * ARRIVING;

	come_so_far(there);
	while ((!to_come || counter() + FEED_TICKS < until) && one(there))
		bird_panel_poll();
}

/* While the card sends something else: a frame, and back to the card. */
void pair_unpack_one(u64 there)
{
	come_so_far(there);
	one(there);
}

/*
 * Bytes of the Image, or 0. On return the helpers use no memory but their pages. Or they go on with the middle part, and only that.
 * A helper writes HERE, then reads TAKEN. This core writes TAKEN, then reads HERE. So at least one of them sees the other, and a
 * core that comes later goes to its page and touches nothing.
 */
u64 pair_end(void)
{
	bool help = false;
	u64 since;
	u32 core;

	pair_unpack(~0UL, 0);
	since = counter();
	for (core = 1; core < CORES; core++) {
		if (!on[core])
			continue;
		if (!told_by(core, HERE)) {
			*(volatile u32 *)(PEN_OF(core) + TAKEN) = 1;
			cache_write(PEN_OF(core) + TAKEN, PEN_OF(core) + TAKEN + 4);
			taken[core] = !told_by(core, HERE);
		}
		/* It has a frame, or writes its cache back. If it doesn't end, only a restart stops it. */
		while (!taken[core] && !__atomic_load_n(&clean[core], __ATOMIC_ACQUIRE)) {
			if (told_by(core, PARKED))
				taken[core] = true;	/* it came too late and left everything alone */
			if (counter() - since > 1000 * TICKS_MS)
				return 0;
			bird_panel_poll();
		}
		help |= !taken[core];
	}
	if (kernel.finished != kernel.count)
		return 0;
	/* Nobody else does it. A damaged one is Linux's to find. */
	if (head.middle && !help)
		middle_unpack(0);
	return head.image;
}
