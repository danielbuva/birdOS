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
 * As the split does it, 16 pages come at once with the contiguous bit, so a core may
 * keep all of them in one translation. It uses pages of its own and touches no other mapping. Loading runs
 * the test and always ends with "Operation canceled", so nothing stays loaded.
 *
 *   control=1  leave the instruction cache alone: old code should show up
 *   control=2  leave the old write translation alone: writes should get through
 *   single=1   without the contiguous bit, to tell where a FAIL comes from
 * The controls show that the test can see the fault it looks for.
 */
#define pr_fmt(fmt) KBUILD_MODNAME ": " fmt
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/sched.h>
#include <linux/smp.h>
#include <linux/stop_machine.h>
#include <linux/vmalloc.h>
#include <asm/barrier.h>
#include <asm/cacheflush.h>
#include <asm/memory.h>
#include <asm/pgtable.h>
#include <asm/sysreg.h>
#include <asm/tlbflush.h>

#define ORDER		4
#define PAGES		(1 << ORDER)	/* 64 KiB, what one contiguous translation holds */
#define SLOT		64		/* one function in every cache line */
#define SLOTS		(PAGES * PAGE_SIZE / SLOT)
#define BATCH		20
#define CALLS		8

static unsigned int rounds = 10000;
module_param(rounds, uint, 0444);
static unsigned int control;
module_param(control, uint, 0444);
static bool single;
module_param(single, bool, 0444);

u64 bird_probe(unsigned long code, unsigned long store, u64 deadline, u64 *misses);

static struct page *pages;		/* one piece of memory, at a multiple of its size */
static void *fill, *area, *run;		/* the writable and the runnable addresses */
static pte_t *fill_pte[PAGES], *run_pte[PAGES];
static pte_t fill_was[PAGES], run_was[PAGES];
static u64 deadline;
static u32 first;			/* number of the first round in this batch */
static u32 opened, taken[NR_CPUS];	/* rounds begun, rounds finished by a core */
static int publisher;
static u32 span;			/* turns of idle() in a little more than one publish() */
static struct result {
	u64 calls, late, ready, old, writes, faults;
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
		asm volatile("tlbi vaae1is, %0" :: "r" (((unsigned long)address >> 12 & GENMASK_ULL(43, 0)) + i));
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
static void publish(u32 round, unsigned int without)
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
	if (without != 1) {
		asm volatile("ic ialluis");
		dsb(ish);
	}
	isb();
	for (i = 0; i < PAGES; i++)
		WRITE_ONCE(*fill_pte[i], __pte((pte_val(fill_was[i]) | PTE_RDONLY) & ~PTE_WRITE));
	if (without != 2)
		forget(fill);
	for (i = 0; i < PAGES; i++)
		WRITE_ONCE(*run_pte[i], __pte(((pte_val(fill_was[i]) | PTE_RDONLY) & ~(PTE_WRITE | PTE_PXN)) |
						(single ? 0 : PTE_CONT)));
	dsb(ishst);
	isb();
}

static bool late(void)
{
	return read_sysreg(cntvct_el0) > deadline;
}

static noinline void idle(u32 turns)
{
	for (; turns; turns--)
		asm volatile("nop");
}

/* So that the visitors come at every step of publish(), on a chip of any speed. */
static void measure(void)
{
	u64 begin, publishing, idling;
	int i;

	preempt_disable();
	/*
	 * Whoever had these pages before may have run code from them. All of that
	 * leaves the instruction caches here, so a control can only run our own.
	 */
	publish(0, 0);
	shut();
	begin = read_sysreg(cntvct_el0);
	for (i = 0; i < 16; i++) {
		publish(0, control);
		shut();
	}
	publishing = read_sysreg(cntvct_el0) - begin;
	begin = read_sysreg(cntvct_el0);
	idle(1 << 16);
	idling = read_sysreg(cntvct_el0) - begin;
	preempt_enable();
	span = clamp_t(u64, div64_u64((publishing << 16) + (publishing << 14), max(idling, 1ULL) * 16), 256, 1 << 20);
}

/* On every other core. */
static void visitor(int me)
{
	struct result *r = &result[me];
	unsigned long flags;
	int i, n;

	flags = arch_local_save_flags();
	asm volatile("msr daifset, #0xf");
	for (n = 0; n < BATCH; n++) {
		u32 round = first + n, slot = round * 7919 + me * 131;
		u64 misses = 0, got;

		while ((s32)(smp_load_acquire(&opened) - round) < 0 && !late())
			cpu_relax();
		isb();
		/*
		 * Remember the writable translation, as a core does that wrote there before. Otherwise
		 * only the publisher has it, and nobody could notice that it was not taken away.
		 */
		READ_ONCE(*(u32 *)(fill + slot % SLOTS * SLOT + 32));
		/* From too early to too late, to hit every step of the other core. */
		idle((round * 2654435761u + me * 0x31415927u) % span);
		for (i = 0; i < CALLS; i++, slot += 37) {
			slot %= SLOTS;
			got = bird_probe((unsigned long)run + slot * SLOT, 0, deadline, &misses);
			r->calls++;
			r->late += misses != 0;
			r->ready += !i && !misses;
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
}

/*
 * Every core runs this at once, with its interrupts off. Only stop_machine() can
 * gather them without a deadlock: a core that already waits in one with its
 * interrupts off would never answer a call of ours.
 */
static int batch(void *unused)
{
	int cpu, n, me = smp_processor_id();
	bool good = true;

	if (me != publisher) {
		visitor(me);
		return 0;
	}
	for (n = 0; n < BATCH && good; n++) {
		u32 round = first + n;

		smp_store_release(&opened, round);
		publish(round, control);
		for_each_online_cpu(cpu)
			while (cpu != me && smp_load_acquire(&taken[cpu]) != round && good) {
				good = !late();
				cpu_relax();
			}
		shut();
	}
	/* The visitors give up at the deadline too. */
	return good ? 0 : -ETIMEDOUT;
}

static int __init bird_publish(void)
{
	struct page *list[PAGES];
	struct result sum = {};
	bool good = true;
	int i, cpu, done = 0, failed;

	pages = alloc_pages(GFP_KERNEL, ORDER);
	area = vmalloc(2 * PAGES * PAGE_SIZE);
	if (!pages || !area || num_online_cpus() < 2)
		goto out;
	for (i = 0; i < PAGES; i++)
		list[i] = pages + i;
	fill = vmap(list, PAGES, VM_MAP, PAGE_KERNEL);
	if (!fill)
		goto out;
	run = PTR_ALIGN(area, PAGES * PAGE_SIZE);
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
	measure();
	publisher = cpumask_first(cpu_online_mask);
	for (; good && done < rounds; done += BATCH, first += BATCH) {
		deadline = read_sysreg(cntvct_el0) + read_sysreg(cntfrq_el0);
		failed = stop_machine(batch, NULL, cpu_online_mask);
		good = !failed;
		cond_resched();
	}
	shut();
	for (i = 0; i < PAGES; i++)
		WRITE_ONCE(*run_pte[i], run_was[i]);
	forget(run);

	for_each_online_cpu(cpu) {
		sum.calls += result[cpu].calls;
		sum.late += result[cpu].late;
		sum.ready += result[cpu].ready;
		sum.old += result[cpu].old;
		sum.writes += result[cpu].writes;
		sum.faults += result[cpu].faults;
	}
	pr_info("control %u, %d rounds, %u cores visiting: %llu calls, %llu ran into missing code, %llu came first and found it ready, %llu old code, %llu writes got through, %llu other faults%s\n",
		control, done, num_online_cpus() - 1, sum.calls, sum.late, sum.ready, sum.old, sum.writes, sum.faults,
		good ? "" : ", TIMED OUT");
	pr_info("%s\n", control ? "control done" :
		!good || sum.old | sum.writes | sum.faults ? "FAIL" :
		min(sum.late, sum.ready) * 100 < sum.calls ? "TOO FEW came at the right time, says nothing" : "PASS");
out:
	vfree(area);
	vunmap(fill);
	if (pages)
		__free_pages(pages, ORDER);
	return -ECANCELED;
}
module_init(bird_publish);

MODULE_DESCRIPTION("Bring in kernel code without calling other cores: a test");
MODULE_LICENSE("GPL");
