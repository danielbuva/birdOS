// SPDX-License-Identifier: GPL-2.0-or-later
/* A trial on handheld A, in no build: where a restart's time goes, and two ways to shorten it.
 * beside=1: the watchdog's 0.5 s count while the kernel stops its devices, not after it.
 * soft=1: also try the watchdog block's reset word at +8, which newer Allwinner chips have. */
#include <asm/arch_timer.h>
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/reboot.h>

static bool beside, soft;
module_param(beside, bool, 0444);
module_param(soft, bool, 0444);
static void __iomem *dog;	/* 0x030090a0: control +0x10, what it does +0x14, mode +0x18 */

static void arm(void)
{
	writel(1, dog + 0x14);		/* the whole chip */
	writel(1, dog + 0x18);		/* on, 0.5 s */
	writel(0x14af, dog + 0x10);	/* count from now */
}

static int begins(struct notifier_block *nb, unsigned long action, void *data)
{
	if (action != SYS_RESTART)
		return NOTIFY_DONE;
	if (beside)
		arm();
	pr_emerg("bird_restart: devices from %llu\n", __arch_counter_get_cntvct());
	return NOTIFY_DONE;
}

static int last(struct notifier_block *nb, unsigned long action, void *data)
{
	pr_emerg("bird_restart: reset from %llu\n", __arch_counter_get_cntvct());
	if (soft) {
		if (!beside)
			arm();		/* the way out if the word does nothing */
		writel(0x14af, dog + 0x08);
		mdelay(20);
		pr_emerg("bird_restart: the word did nothing\n");
	}
	if (beside || soft)
		mdelay(700);
	return NOTIFY_DONE;		/* then the firmware's restart, as always */
}

static struct notifier_block first = { .notifier_call = begins, .priority = -1 };
static struct notifier_block handler = { .notifier_call = last, .priority = 250 };

static int __init bird_restart_init(void)
{
	int err;

	dog = ioremap(0x030090a0, 0x20);
	if (!dog)
		return -ENOMEM;
	for (err = 0; err < 0x20; err += 4)
		pr_info("bird_restart: +%02x %08x\n", err, readl(dog + err));
	err = register_reboot_notifier(&first);
	return err ? err : register_restart_handler(&handler);
}
module_init(bird_restart_init);
MODULE_LICENSE("GPL");
