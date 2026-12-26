// SPDX-License-Identifier: GPL-2.0-or-later
/* A trial on handheld A, in no build: does the watchdog's count survive being stopped?
 * At the very end of an ordinary restart: the watchdog runs for ran_ms with a 16 s limit, is stopped, and a second
 * later restarts the chip as loader fe50103b does, without starting the count again. If that misses,
 * the count is started again 3 s later. The firmware's own restart comes last. */
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/reboot.h>

static unsigned int ran_ms;
module_param(ran_ms, uint, 0444);
static void __iomem *dog;	/* 0x030090a0: control +0x10, what it does +0x14, mode +0x18 */

static int last(struct notifier_block *nb, unsigned long action, void *data)
{
	writel(1, dog + 0x14);
	writel(0xb1, dog + 0x18);
	writel(0x14af, dog + 0x10);
	mdelay(ran_ms);
	writel(0, dog + 0x18);
	mdelay(1000);
	writel(1, dog + 0x14);		/* as the old firmware does */
	writel(1, dog + 0x18);
	mdelay(3000);
	writel(0x14af, dog + 0x10);	/* the way out */
	mdelay(1000);
	return NOTIFY_DONE;
}

static struct notifier_block handler = { .notifier_call = last, .priority = 250 };

static int __init bird_count_init(void)
{
	if (ran_ms > 10000)
		return -EINVAL;
	dog = ioremap(0x030090a0, 0x20);
	return dog ? register_restart_handler(&handler) : -ENOMEM;
}
module_init(bird_count_init);
MODULE_DESCRIPTION("birdOS: does the watchdog's count survive a stop");
MODULE_LICENSE("GPL");
