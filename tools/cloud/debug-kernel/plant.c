// SPDX-License-Identifier: GPL-2.0
/*
 * Guest only: bugs on purpose, to see the checkers report them. A write of "l"
 * to /proc/bird_plant takes two locks in both orders. Any other write reads
 * freed memory, sleeps under a spinlock and races two threads. The two are
 * apart because lockdep stops looking after the first report of any kind.
 */
#include <linux/delay.h>
#include <linux/init.h>
#include <linux/kthread.h>
#include <linux/mutex.h>
#include <linux/proc_fs.h>
#include <linux/slab.h>
#include <linux/spinlock.h>
#include <linux/uaccess.h>

static DEFINE_SPINLOCK(plant_lock);
static DEFINE_MUTEX(plant_a);
static DEFINE_MUTEX(plant_b);
long plant_shared;

static int racer(void *unused)
{
	while (!kthread_should_stop()) {
		plant_shared++;
		cond_resched();
	}
	return 0;
}

static void both_orders(void)
{
	mutex_lock(&plant_a);
	mutex_lock(&plant_b);
	mutex_unlock(&plant_b);
	mutex_unlock(&plant_a);
	mutex_lock(&plant_b);
	mutex_lock(&plant_a);
	mutex_unlock(&plant_a);
	mutex_unlock(&plant_b);
}

static ssize_t plant(struct file *f, const char __user *u, size_t n, loff_t *p)
{
	struct task_struct *one, *two;
	volatile char *gone;
	char what;

	if (get_user(what, u))
		return -EFAULT;
	if (what == 'l') {
		both_orders();
		return n;
	}

	gone = kmalloc(32, GFP_KERNEL);
	if (!gone)
		return -ENOMEM;
	kfree((void *)gone);
	pr_err("plant: read after free %d\n", gone[0]);

	/* Says it would sleep, without doing it: a real sleep here hangs the guest. */
	spin_lock(&plant_lock);
	might_sleep();
	spin_unlock(&plant_lock);

	one = kthread_run(racer, NULL, "plant1");
	two = kthread_run(racer, NULL, "plant2");
	msleep(3000);
	if (!IS_ERR(one))
		kthread_stop(one);
	if (!IS_ERR(two))
		kthread_stop(two);
	return n;
}

static const struct proc_ops ops = { .proc_write = plant };

static int __init plant_init(void)
{
	proc_create("bird_plant", 0200, NULL, &ops);
	return 0;
}
late_initcall(plant_init);
