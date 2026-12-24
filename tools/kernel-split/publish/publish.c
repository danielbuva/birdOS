// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Can one core bring in new kernel code without calling the others?
 *
 * For the kernel split (docs/KERNEL_SPLIT.md, "The changed design"). One core
 * writes fresh functions, cleans the caches, takes the write permission away
 * and maps the pages for running. It never interrupts another core. Meanwhile
 * the others run into the same addresses with their interrupts off. They must
 * see a translation fault or the new code, never old code, and once they
 * could run it, no core may still be able to write it.
 *
 * It uses four pages of its own and touches no other mapping. Loading runs
 * the test and always ends with "Operation canceled", so nothing stays loaded.
 *
 *   control=1  leave the instruction cache alone: old code should show up
 *   control=2  leave the old write translation alone: writes should get through
 * The controls show that the test can see the fault it looks for.
 */
#include <linux/atomic.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/sched.h>
#include <linux/smp.h>
#include <linux/vmalloc.h>
#include <asm/barrier.h>
#include <asm/cacheflush.h>
#include <asm/memory.h>
#include <asm/pgtable.h>
#include <asm/sysreg.h>
#include <asm/tlbflush.h>

#define PAGES		4
#define SLOT		64		/* one function in every cache line */
#define SLOTS		(PAGES * PAGE_SIZE / SLOT)
#define BATCH		100
#define CALLS		8

static unsigned int rounds = 10000;
module_param(rounds, uint, 0444);
static unsigned int control;
module_param(control, uint, 0444);

u64 bird_probe(unsigned long code, unsigned long store, u64 deadline, u64 *misses);

static void *fill, *run;		/* the writable and the runnable addresses */
static pte_t *fill_pte[PAGES], *run_pte[PAGES];
static pte_t fill_was[PAGES], run_was[PAGES];
static u64 deadline;
static u32 first;			/* number of the first round in this batch */
static u32 opened, taken[NR_CPUS];	/* rounds begun, rounds finished by a core */
static atomic_t busy;
static unsigned int participants;
static struct result {
	u64 calls, late, old, writes, faults;
} ____cacheline_aligned result[NR_CPUS];

static u32 value(u32 round, unsigned int slot)
{
	return (round * SLOTS + slot) * 2654435761u;
}

/* No function for this is offered to modules. Only 4 KiB pages will do. */
static pte_t *entry(unsigned long address)
{
	static const int shift[] = { 39, 30, 21, 12 };
	u64 *table = __va(read_sysreg(ttbr1_el1) & GENMASK_ULL(47, 12));
	int i;

	for (i = 0; ; i++) {
		u64 *at = table + (address >> shift[i] & 511);

		if ((READ_ONCE(*at) & 3) != 3)
			return NULL;
		if (i == 3)
			return READ_ONCE(*at) & PTE_CONT ? NULL : (pte_t *)at;
		table = __va(READ_ONCE(*at) & GENMASK_ULL(47, 12));
	}
}

static void forget(void *address)
{
	int i;

	dsb(ishst);
	for (i = 0; i < PAGES; i++)
		asm volatile("tlbi vaae1is, %0" :: "r" (((unsigned long)address >> 12) + i));
	dsb(ish);
	isb();
}

static void shut(void)
{
	int i;

	for (i = 0; i < PAGES; i++)
		WRITE_ONCE(*run_pte[i], __pte(0));
	forget(run);
	for (i = 0; i < PAGES; i++)
		WRITE_ONCE(*fill_pte[i], fill_was[i]);
	forget(fill);
}

/* Steps 3 and 4 of the design. */
static void publish(u32 round)
{
	unsigned long at;
	int i;

	for (i = 0; i < SLOTS; i++) {
		u32 *code = fill + i * SLOT, v = value(round, i);

		code[0] = cpu_to_le32(0x52800000 | (v & 0xffff) << 5);	/* movz w0 */
		code[1] = cpu_to_le32(0x72a00000 | (v >> 16) << 5);	/* movk w0, lsl 16 */
		code[2] = cpu_to_le32(0xd65f03c0);			/* ret */
	}
	for (at = (unsigned long)fill; at < (unsigned long)fill + PAGES * PAGE_SIZE; at += SLOT)
		asm volatile("dc civac, %0" :: "r" (at));
	dsb(ish);
	if (control != 1) {
		asm volatile("ic ialluis");
		dsb(ish);
	}
	isb();
	for (i = 0; i < PAGES; i++)
		WRITE_ONCE(*fill_pte[i], __pte((pte_val(fill_was[i]) | PTE_RDONLY) & ~PTE_WRITE));
	if (control != 2)
		forget(fill);
	for (i = 0; i < PAGES; i++)
		WRITE_ONCE(*run_pte[i], __pte((pte_val(fill_was[i]) | PTE_RDONLY) & ~(PTE_WRITE | PTE_PXN)));
	dsb(ishst);
	isb();
}

static bool late(void)
{
	return read_sysreg(cntvct_el0) > deadline;
}

/* On every other core, from the one call that starts a batch. Interrupts are off. */
static void visitor(void *unused)
{
	int me = smp_processor_id(), i, n;
	struct result *r = &result[me];
	unsigned long flags;

	flags = arch_local_save_flags();
	asm volatile("msr daifset, #0xf");
	for (n = 0; n < BATCH; n++) {
		u32 round = first + n, slot = round * 7919 + me * 131;
		u64 misses = 0, got;

		while ((s32)(smp_load_acquire(&opened) - round) < 0 && !late())
			cpu_relax();
		isb();
		/* From too early to too late, to hit every step of the other core. */
		for (i = (round * 61 + me * 977) & 4095; i; i--)
			cpu_relax();
		for (i = 0; i < CALLS; i++, slot += 37) {
			slot %= SLOTS;
			got = bird_probe((unsigned long)run + slot * SLOT, 0, deadline, &misses);
			r->calls++;
			r->late += misses != 0;
			if (got == ~0ULL)
				r->faults++;
			else if ((u32)got != value(round, slot))
				r->old++;
			if (!i && got != ~0ULL)	/* it could be run, so nobody may write it */
				r->writes += bird_probe(0, (unsigned long)fill + slot * SLOT + 32, 0, NULL) != 1;
		}
		smp_store_release(&taken[me], round);
	}
	arch_local_irq_restore(flags);
	atomic_dec_return_release(&busy);
}

static bool batch(void)
{
	unsigned long flags;
	int cpu, n, me = get_cpu();
	bool good = true;

	deadline = read_sysreg(cntvct_el0) + read_sysreg(cntfrq_el0);
	participants = num_online_cpus() - 1;
	atomic_set(&busy, participants);
	smp_mb();
	smp_call_function(visitor, NULL, 0);
	local_irq_save(flags);
	for (n = 0; n < BATCH && good; n++) {
		u32 round = first + n;

		smp_store_release(&opened, round);
		publish(round);
		for_each_online_cpu(cpu)
			while (cpu != me && smp_load_acquire(&taken[cpu]) != round && good) {
				good = !late();
				cpu_relax();
			}
		shut();
	}
	local_irq_restore(flags);
	/* The visitors give up at the deadline too, so this ends. */
	while (atomic_read_acquire(&busy))
		cpu_relax();
	put_cpu();
	first += BATCH;
	return good;
}

static int __init bird_publish(void)
{
	struct result sum = {};
	bool good = true;
	int i, cpu, done = 0;

	fill = vmalloc(PAGES * PAGE_SIZE);
	run = vmalloc(PAGES * PAGE_SIZE);
	if (!fill || !run || num_online_cpus() < 2)
		goto out;
	for (i = 0; i < PAGES; i++) {
		fill_pte[i] = entry((unsigned long)fill + i * PAGE_SIZE);
		run_pte[i] = entry((unsigned long)run + i * PAGE_SIZE);
		if (!fill_pte[i] || !run_pte[i])
			goto out;
		fill_was[i] = READ_ONCE(*fill_pte[i]);
		run_was[i] = READ_ONCE(*run_pte[i]);
	}
	first = 1;
	shut();
	for (; good && done < rounds; done += BATCH) {
		good = batch();
		cond_resched();
	}
	shut();
	for (i = 0; i < PAGES; i++)
		WRITE_ONCE(*run_pte[i], run_was[i]);
	forget(run);

	for_each_online_cpu(cpu) {
		sum.calls += result[cpu].calls;
		sum.late += result[cpu].late;
		sum.old += result[cpu].old;
		sum.writes += result[cpu].writes;
		sum.faults += result[cpu].faults;
	}
	pr_info("control %u, %d rounds, %u cores visiting: %llu calls, %llu ran into missing code, %llu old code, %llu writes got through, %llu other faults%s\n",
		control, done, participants, sum.calls, sum.late, sum.old, sum.writes, sum.faults,
		good ? "" : ", TIMED OUT");
	pr_info("%s\n", control ? "control done" :
		good && sum.late && !(sum.old | sum.writes | sum.faults) ? "PASS" : "FAIL");
out:
	vfree(run);
	vfree(fill);
	return -ECANCELED;
}
module_init(bird_publish);

MODULE_DESCRIPTION("Bring in kernel code without calling other cores: a test");
MODULE_LICENSE("GPL");
