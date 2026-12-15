// SPDX-License-Identifier: GPL-2.0
/*
 * birdjump: run a candidate U-Boot proper on the RG34XX-SP from a normal
 * Linux restart, without writing the card's raw bootloader.
 *
 * Load with payload=<u-boot-dtb.bin path>.  Nothing happens until
 * /sys/module/birdjump/parameters/armed is set to 1 and Linux restarts.
 * The restart handler then arms the SoC watchdog (16 s), cleans the
 * payload and trampoline to PoC and asks the EL2 hyp stub to soft
 * restart into the trampoline.  The trampoline copies the payload to its
 * link address with the MMU and caches off and enters it at EL2, as BL31
 * would.  Any hang ends in a watchdog reset into the unchanged card chain.
 * Refuses unless only CPU0 is online when the restart begins.  The
 * runner must confirm that Linux started at EL2 (non-VHE hyp stub).
 */
#include <linux/module.h>
#include <linux/reboot.h>
#include <linux/kernel_read_file.h>
#include <linux/vmalloc.h>
#include <linux/gfp.h>
#include <linux/mm.h>
#include <linux/io.h>
#include <linux/cpumask.h>
#include <linux/irqflags.h>
#include <linux/smp.h>
#include <asm/virt.h>
#include <asm/sysreg.h>

static char *payload;
module_param(payload, charp, 0400);
static unsigned long load = 0x4a000000;
module_param(load, ulong, 0400);
static bool armed;
module_param(armed, bool, 0600);
/*
 * Breadcrumb page a diagnostic payload writes (see patches/crumbs.patch).
 * Linux owns this page while running, so the module never writes it: it
 * only keeps the staging buffers off it and reports it with peek=1.  The
 * payload's crumbs carry counter values, which identify the run.
 */
static unsigned long crumbs = 0x48ff0000;
module_param(crumbs, ulong, 0400);
static bool peek;
module_param(peek, bool, 0400);

#define WDT_BASE	0x030090a0UL
#define WDT_CTRL	0x10
#define WDT_CFG		0x14
#define WDT_MODE	0x18

extern const char birdjump_tramp[], birdjump_tramp_end[];

static void *buf;		/* physically contiguous payload copy */
static size_t size, order_bytes;
static unsigned int order;
static void *tramp;
static void __iomem *wdt;
static bool cpus_ok;

static void clean_poc(void *p, size_t n)
{
	unsigned long a = (unsigned long)p & ~63UL, end = (unsigned long)p + n;

	for (; a < end; a += 64)
		asm volatile("dc civac, %0" :: "r" (a) : "memory");
	asm volatile("dsb sy" ::: "memory");
}

static int birdjump_reboot(struct notifier_block *nb, unsigned long action, void *data)
{
	cpus_ok = num_online_cpus() == 1 && cpu_online(0);
	if (armed && !cpus_ok)
		pr_warn("birdjump: secondary CPUs online, normal restart\n");
	return NOTIFY_DONE;
}

static int birdjump_restart(struct notifier_block *nb, unsigned long mode, void *cmd)
{
	register unsigned long x0 asm("x0") = HVC_SOFT_RESTART;
	register unsigned long x1 asm("x1") = virt_to_phys(tramp);
	register unsigned long x2 asm("x2") = virt_to_phys(buf);
	register unsigned long x3 asm("x3") = load;
	register unsigned long x4 asm("x4") = size;

	if (!armed || !cpus_ok || smp_processor_id() != 0)
		return NOTIFY_DONE;
	/* Mask debug, SError, IRQ and FIQ for the rest of this CPU's life. */
	asm volatile("msr daifset, #0xf" ::: "memory");
	/* Watchdog: system reset after 16 s unless the payload takes over. */
	writel((readl(wdt + WDT_CFG) & ~3U) | 1U, wdt + WDT_CFG);
	writel((0xBU << 4) | 1U, wdt + WDT_MODE);
	writel((0x0a57U << 1) | 1U, wdt + WDT_CTRL);
	clean_poc(buf, size);
	clean_poc(tramp, PAGE_SIZE);
	asm volatile("ic iallu\n dsb sy\n isb" ::: "memory");
	asm volatile("hvc #0" : "+r" (x0) : "r" (x1), "r" (x2), "r" (x3), "r" (x4) : "memory");
	/* Unreachable when the stub accepted the request. */
	return NOTIFY_DONE;
}

static struct notifier_block reboot_nb = { .notifier_call = birdjump_reboot };
static struct notifier_block restart_nb = {
	.notifier_call = birdjump_restart,
	.priority = 255,
};

static int __init birdjump_init(void)
{
	void *data = NULL;
	ssize_t got;
	phys_addr_t pb, pt;
	int ret;

	/* The runner checks "started at EL2" in the kernel log first. */
	if (is_kernel_in_hyp_mode())
		return -ENODEV;
	if (peek && crumbs) {
		u64 *c = phys_to_virt(crumbs);
		int i;

		for (i = 0; i < 56; i += 4)
			pr_info("birdjump: crumb %2d: %016llx %016llx %016llx %016llx\n",
				i, c[i], c[i + 1], c[i + 2], c[i + 3]);
		return -EAGAIN;	/* report only, do not stay loaded */
	}
	if (!payload)
		return -EINVAL;
	got = kernel_read_file_from_path(payload, 0, &data, 8 << 20, NULL, READING_UNKNOWN);
	if (got < 4096) {
		vfree(data);
		return got < 0 ? got : -EINVAL;
	}
	size = ALIGN(got, 16);
	order = get_order(size);
	order_bytes = PAGE_SIZE << order;
	{
		/* Retry placements that would collide with load or crumbs. */
		void *bad[4];
		int nbad = 0;

		for (;;) {
			phys_addr_t p;

			buf = (void *)__get_free_pages(GFP_KERNEL | __GFP_ZERO, order);
			if (!buf)
				break;
			p = virt_to_phys(buf);
			if (!((p < load + size && p + order_bytes > load) ||
			      (crumbs && p <= crumbs && crumbs < p + order_bytes)) ||
			    nbad == ARRAY_SIZE(bad))
				break;
			bad[nbad++] = buf;
		}
		while (nbad)
			free_pages((unsigned long)bad[--nbad], order);
	}
	{
		/* The same for the trampoline page. */
		void *bad[64];
		int nbad = 0;

		for (;;) {
			phys_addr_t p;

			tramp = (void *)get_zeroed_page(GFP_KERNEL);
			if (!tramp || nbad == ARRAY_SIZE(bad))
				break;
			p = virt_to_phys(tramp);
			if (!(p < load + size && p + PAGE_SIZE > load) &&
			    !(crumbs && p <= crumbs && crumbs < p + PAGE_SIZE))
				break;
			bad[nbad++] = tramp;
		}
		while (nbad)
			free_page((unsigned long)bad[--nbad]);
	}
	ret = -ENOMEM;
	if (!buf || !tramp)
		goto fail;
	memcpy(buf, data, got);
	vfree(data);
	data = NULL;
	pb = virt_to_phys(buf);
	pt = virt_to_phys(tramp);
	ret = -EBUSY;
	/* Source and trampoline must survive the copy to [load, load+size). */
	if ((pb < load + size && pb + order_bytes > load) ||
	    (pt < load + size && pt + PAGE_SIZE > load) ||
	    (crumbs && ((pb <= crumbs && crumbs < pb + order_bytes) ||
			(pt <= crumbs && crumbs < pt + PAGE_SIZE)))) {
		pr_err("birdjump: overlap: payload %pa trampoline %pa\n", &pb, &pt);
		goto fail;
	}
	memcpy(tramp, birdjump_tramp, birdjump_tramp_end - birdjump_tramp);
	wdt = ioremap(WDT_BASE, 0x20);
	ret = -ENOMEM;
	if (!wdt)
		goto fail;
	register_reboot_notifier(&reboot_nb);
	register_restart_handler(&restart_nb);
	pr_info("birdjump: %zu bytes for %#lx staged at %pa, trampoline %pa\n",
		size, load, &pb, &pt);
	return 0;
fail:
	vfree(data);
	if (buf)
		free_pages((unsigned long)buf, order);
	if (tramp)
		free_page((unsigned long)tramp);
	return ret;
}

static void __exit birdjump_exit(void)
{
	unregister_restart_handler(&restart_nb);
	unregister_reboot_notifier(&reboot_nb);
	iounmap(wdt);
	free_pages((unsigned long)buf, order);
	free_page((unsigned long)tramp);
}

module_init(birdjump_init);
module_exit(birdjump_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("birdOS: run a candidate U-Boot proper from a Linux restart");
