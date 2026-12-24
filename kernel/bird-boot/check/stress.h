/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * Unpack the kernel again and again on both cores before Linux starts, for a
 * trial from memory only: build.sh with "lab" and STRESS=ROUNDS. Included at the
 * end of pair.c. The emulated board has no caches, a handheld does.
 *
 * Every round is a real one. The card delivers the file anew, and the second
 * core comes out of its page as from BL31, switches its caches on, unpacks,
 * writes them back and parks. Before each round the Image is overwritten, so
 * that nothing old can look right. Afterwards core 0 compares the checksum:
 * - in even rounds what it sees through its caches,
 * - in odd ones the second half as it lies in RAM. Its lines are dropped first,
 *   so a line that core 1 did not write back before it parked shows up.
 * /chosen/bird,two-cores says how it went, eight numbers of 64 bits: rounds done, wrong
 * through the caches, wrong in RAM, the Image's xxh64, the shortest and the
 * longest wait after the last byte in counter ticks, rounds that core 0 did alone, 0.
 * A round that is not even finished restarts, as in a start without the trial.
 */
#include <libfdt.h>

_Static_assert(STRESS > 0 && STRESS <= 1000, "rounds");

static u64 stress_sum(u64 from, u64 to)
{
	return xxh64((const void *)from, to - from, 0);
}

static void stress_arriving(u64 bytes, u64 to_come)
{
	if (to_come)
		pair_unpack(bytes, to_come);
}

/* pen: Linux would write its own entry there. */
static bool stress_release(void)
{
	u64 since = counter();

	*(volatile u32 *)(PEN + PARKED) = 0;
	cache_write(PEN + PARKED, PEN + PARKED + 4);
	__atomic_store_n(&second_began, false, __ATOMIC_RELEASE);
	*(volatile u64 *)(PEN + RELEASE) = (u64)second;
	cache_write(PEN + RELEASE, PEN + RELEASE + 8);
	asm volatile("sev");
	/* The word goes as soon as it has left, or it would leave again. */
	while (!__atomic_load_n(&second_began, __ATOMIC_ACQUIRE))
		if (counter() - since > 100 * TICKS_MS)
			return false;
	*(volatile u64 *)(PEN + RELEASE) = 0;
	cache_write(PEN + RELEASE, PEN + RELEASE + 8);
	return true;
}

bool pair_stress(const struct file *kernel, void *report, void (*feed_watchdog)(void))
{
	const u64 end = KERNEL + head.image, cut = (KERNEL + head.split + 63) & ~63UL;	/* a line of core 1 alone */
	const u64 whole = stress_sum(KERNEL, end), second_half = stress_sum(cut, end);
	u64 told[8] = { 0, 0, 0, whole, ~0UL, 0, 0, 0 };
	fdt64_t cells[8];
	int i, round;

	for (round = 0; second_on && round < STRESS; round++) {
		u64 since;

		feed_watchdog();
		memset((void *)KERNEL, 0xa5, head.image);
		for (i = 0; i < 2; i++) {
			memset(&half[i], 0, sizeof(half[i]));
			if (!half_begin(i, PAIR_MEMORY + i * PAIR_MEMORY_EACH, PAIR_MEMORY_EACH))
				return false;
		}
		second_done = false;
		__atomic_store_n(&arrived, 0, __ATOMIC_RELEASE);
		if (!taken && !stress_release())
			return false;
		if (file_read(kernel, STAGED, stress_arriving))
			return false;
		since = counter();
		if (!pair_end())
			return false;
		since = counter() - since;
		if (since < told[4])
			told[4] = since;
		if (since > told[5])
			told[5] = since;
		told[6] += taken;
		if (round & 1) {
			cache_drop(cut, end);
			told[2] += stress_sum(cut, end) != second_half;
		} else {
			told[1] += stress_sum(KERNEL, end) != whole;
		}
		told[0]++;
	}
	for (i = 0; i < 8; i++)
		cells[i] = cpu_to_fdt64(told[i]);
	memcpy(report, cells, sizeof(cells));
	/* Linux starts only from a whole Image. */
	return stress_sum(KERNEL, end) == whole;
}
