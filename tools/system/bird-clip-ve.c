// SPDX-License-Identifier: GPL-2.0
/*
 * The H.264 encoder of the H700 for one user: birdOS's clip recorder
 * (docs/CLIPS.md). A picture that is on the screen goes in as a dma-buf, one
 * coded slice comes out. Nothing copies the picture.
 *
 * Linux has a V4L2 way to do this in cedrus. It brings nine modules and a
 * queue of buffers for one program that wants one picture at a time, and it
 * takes no RGB. This is a file of its own, loaded only while clips are on.
 * It and cedrus use the same hardware, so only one of them may be loaded.
 */
#include <linux/clk.h>
#include <linux/completion.h>
#include <linux/delay.h>
#include <linux/dma-buf.h>
#include <linux/dma-mapping.h>
#include <linux/dma-resv.h>
#include <linux/interrupt.h>
#include <linux/io.h>
#include <linux/iopoll.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/of_irq.h>
#include <linux/platform_device.h>
#include <linux/uaccess.h>

#include "bird-clip-ve.h"

#define OUT_SIZE (512 * 1024)	/* one coded picture at most */
#define ENCODE_MS 100		/* 1080p takes 7 */
#define VE_RATE 600000000	/* as cedrus on the H616 */

/* The input unit turns the screen's RGB into the encoder's colours. Nobody has
 * written down which value of its format field means that, so a trial on a
 * unit finds it (bird-clip-trial.c) and it goes here. 0: not known yet. */
#define ISP_XRGB 0
#define ISP_XRGB_STRIDE(bytes) ((bytes) / 16)

/* The H700's addresses and numbers. They are here and not in the device tree,
 * so a start knows nothing of clips and no card needs another tree. */
#define VE_BASE 0x01c0e000
#define VE_IRQ 93
#define CLOCK_BUS 41		/* of the clock controller, as in its header */
#define CLOCK_VE 40
#define CLOCK_MEMORY 51
/* The bus gate and the reset share a register that is all the engine's own. */
#define VE_BUS_RESET 0x0300169c
#define VE_RUN BIT(16)
/* The system controller's first word lends the engine its own memory. */
#define SRAM_CONTROL 0x03000000
#define SRAM_TO_CPU BIT(0)

struct ve {
	struct platform_device *pdev;
	void __iomem *base;
	struct clk *clocks[3];
	void __iomem *reset;
	int irq;
	struct completion done;
	u32 status;
	bool stuck, on;
	struct mutex lock;
	unsigned long open;
};

static void ve_write(struct ve *ve, u32 reg, u32 value)
{
	writel(value, ve->base + reg);
}

static u32 ve_read(struct ve *ve, u32 reg)
{
	return readl(ve->base + reg);
}

static void ve_wait(struct ve *ve, u32 reg, u32 bits)
{
	u32 value;

	/* The first miss is enough: don't spin again for every bit after it. */
	if (!ve->stuck &&
	    readl_poll_timeout_atomic(ve->base + reg, value,
				      (value & bits) == bits, 1, 1000))
		ve->stuck = true;
}

#include "bird-clip-regs.h"

enum { MB_INFO, MV, DEBLOCK, CLASSIFY, REC0, REC1, SUBPIX0, SUBPIX1, OUT, MEMORIES };

struct session {
	struct clip_plan plan;
	struct { void *cpu; dma_addr_t dma; size_t size; } memory[MEMORIES];
	u32 frame, now;
};

static struct ve engine;

static irqreturn_t ve_irq(int irq, void *data)
{
	struct ve *ve = data;
	u32 status = ve_read(ve, VE_AVC_STATUS) & VE_AVC_STATUS_ALL;

	if (!status)
		return IRQ_NONE;
	ve_write(ve, VE_AVC_INT, 0);
	ve_write(ve, VE_AVC_STATUS, VE_AVC_STATUS_ALL);
	ve->status = status;
	complete(&ve->done);
	return IRQ_HANDLED;
}

static void ve_off(struct ve *ve)
{
	if (!ve->on)
		return;
	ve->on = false;
	writel(readl(ve->reset) & ~VE_RUN, ve->reset);
	for (int i = 3; i--;)
		clk_disable_unprepare(ve->clocks[i]);
}

static int ve_on(struct ve *ve)
{
	void __iomem *sram;
	int i, ret;

	sram = ioremap(SRAM_CONTROL, 4);
	if (!sram)
		return -ENOMEM;
	writel(readl(sram) & ~SRAM_TO_CPU, sram);
	iounmap(sram);

	ret = clk_set_rate(ve->clocks[1], VE_RATE);
	if (ret)
		return ret;
	for (i = 0; i < 3; i++) {
		ret = clk_prepare_enable(ve->clocks[i]);
		if (ret) {
			while (i--)
				clk_disable_unprepare(ve->clocks[i]);
			return ret;
		}
	}
	ve->on = true;
	writel(readl(ve->reset) & ~VE_RUN, ve->reset);
	udelay(10);
	writel(readl(ve->reset) | VE_RUN, ve->reset);
	udelay(10);
	return 0;
}

static void session_free(struct session *s)
{
	struct device *dev = &engine.pdev->dev;
	int i;

	for (i = 0; i < MEMORIES; i++) {
		if (!s->memory[i].cpu)
			continue;
		if (i == OUT)
			dma_free_noncoherent(dev, s->memory[i].size, s->memory[i].cpu,
					     s->memory[i].dma, DMA_FROM_DEVICE);
		else
			dma_free_coherent(dev, s->memory[i].size, s->memory[i].cpu,
					  s->memory[i].dma);
		s->memory[i].cpu = NULL;
	}
	s->plan.mbs_x = 0;
}

static int session_size(struct session *s, const struct bird_clip_size *size)
{
	struct device *dev = &engine.pdev->dev;
	struct clip_sizes n;
	int i;

	if (!size->width || !size->height || size->width % 16 || size->height % 16 ||
	    size->width > 1920 || size->height > 1088)
		return -EINVAL;
	session_free(s);
	n = clip_sizes(size->width / 16, size->height / 16);
	s->memory[MB_INFO].size = n.mb_info;
	s->memory[MV].size = n.mv;
	s->memory[DEBLOCK].size = n.deblock;
	s->memory[CLASSIFY].size = n.classify;
	s->memory[REC0].size = s->memory[REC1].size = n.rec;
	s->memory[SUBPIX0].size = s->memory[SUBPIX1].size = n.subpix;
	s->memory[OUT].size = OUT_SIZE;
	/* Zeroed: the encoder reads its neighbours' state back from some. */
	for (i = 0; i < MEMORIES; i++) {
		gfp_t how = GFP_KERNEL | __GFP_NOWARN;

		s->memory[i].cpu = i == OUT ?
			dma_alloc_noncoherent(dev, OUT_SIZE, &s->memory[i].dma,
					      DMA_FROM_DEVICE, how) :
			dma_alloc_coherent(dev, s->memory[i].size, &s->memory[i].dma, how);
		if (!s->memory[i].cpu) {
			session_free(s);
			return -ENOMEM;
		}
	}
	s->plan = (struct clip_plan) {
		.mbs_x = size->width / 16, .mbs_y = size->height / 16,
		.mb_info = s->memory[MB_INFO].dma, .mv = s->memory[MV].dma,
		.deblock = s->memory[DEBLOCK].dma, .classify = s->memory[CLASSIFY].dma,
		.rec = { s->memory[REC0].dma, s->memory[REC1].dma },
		.subpix = { s->memory[SUBPIX0].dma, s->memory[SUBPIX1].dma },
		.rec_luma = n.rec_luma,
		.out = s->memory[OUT].dma, .out_size = OUT_SIZE,
	};
	s->frame = 0;
	return 0;
}

static int encode(struct session *s, struct bird_clip_picture *p, dma_addr_t from)
{
	struct device *dev = &engine.pdev->dev;
	struct clip_job job = {
		.luma = from, .isp = p->isp, .isp_stride = p->isp_stride,
		.qp = p->qp, .now = s->now,
	};
	ktime_t start;
	u32 length;

	if (p->format == BIRD_CLIP_NV12) {
		job.chroma = from + p->stride * s->plan.mbs_y * 16;
		job.isp_stride = p->stride / 16;
	} else if (!p->isp) {
		job.isp = ISP_XRGB;
		job.isp_stride = ISP_XRGB_STRIDE(p->stride);
	}
	if (p->idr || s->frame >= BIRD_CLIP_GROUP_MAX)
		s->frame = 0;
	job.frame = s->frame;

	reinit_completion(&engine.done);
	engine.stuck = false;
	engine.status = 0;
	dma_sync_single_for_device(dev, s->plan.out, OUT_SIZE, DMA_FROM_DEVICE);
	start = ktime_get();
	clip_start(&engine, &s->plan, &job);
	if (!wait_for_completion_timeout(&engine.done, msecs_to_jiffies(ENCODE_MS)))
		engine.stuck = true;
	p->usec = ktime_us_delta(ktime_get(), start);
	length = ve_read(&engine, VE_AVC_OUT_LENGTH);
	ve_write(&engine, VE_AVC_INT, 0);
	ve_write(&engine, VE_MODE, VE_MODE_NO_DECODER);
	synchronize_irq(engine.irq);

	/* After any fault the reference is in doubt, so start anew. */
	s->frame = 0;
	if (engine.stuck) {
		dev_warn_ratelimited(dev, "no answer, mode %08x status %08x\n",
				     ve_read(&engine, VE_MODE),
				     ve_read(&engine, VE_AVC_STATUS));
		ve_off(&engine);
		return ve_on(&engine) ?: -EIO;
	}
	if (!(engine.status & VE_AVC_STATUS_FINISH))
		return -ENOSPC;
	p->size = DIV_ROUND_UP(length, 8);
	if (p->size < 6 || p->size > min(p->room, OUT_SIZE))
		return -ENOSPC;
	dma_sync_single_for_cpu(dev, s->plan.out, p->size, DMA_FROM_DEVICE);
	if (copy_to_user(u64_to_user_ptr(p->out), s->memory[OUT].cpu, p->size))
		return -EFAULT;
	p->idr = !job.frame;
	s->frame = job.frame + 1;
	s->now ^= 1;
	return 0;
}

static int picture(struct session *s, struct bird_clip_picture *p)
{
	u32 rows = s->plan.mbs_y * 16, width = s->plan.mbs_x * 16;
	bool rgb = p->format == BIRD_CLIP_XRGB;
	struct dma_buf_attachment *at;
	struct dma_buf *buffer;
	struct sg_table *table;
	dma_addr_t from;
	u64 bytes;
	long ret;

	if (!engine.on)
		return -EIO;
	if (!width || p->qp < 1 || p->qp > 51 || p->stride % 16 || p->stride > 16384 ||
	    p->stride < (rgb ? width * 4 : width) || p->offset % 16 ||
	    (!rgb && p->format != BIRD_CLIP_NV12))
		return -EINVAL;
	if (rgb && !p->isp && !ISP_XRGB)
		return -EOPNOTSUPP;
	bytes = (u64)p->stride * rows * (rgb ? 2 : 3) / 2 + p->offset;

	buffer = dma_buf_get(p->fd);
	if (IS_ERR(buffer))
		return PTR_ERR(buffer);
	ret = -EINVAL;
	if (bytes > buffer->size)
		goto put;
	/* A flip can be asked for before the GPU is done with the picture. */
	ret = dma_resv_wait_timeout(buffer->resv, DMA_RESV_USAGE_WRITE, true,
				    msecs_to_jiffies(50));
	if (ret <= 0) {
		ret = ret ?: -EAGAIN;
		goto put;
	}
	at = dma_buf_attach(buffer, &engine.pdev->dev);
	if (IS_ERR(at)) {
		ret = PTR_ERR(at);
		goto put;
	}
	table = dma_buf_map_attachment_unlocked(at, DMA_TO_DEVICE);
	if (IS_ERR(table)) {
		ret = PTR_ERR(table);
		goto detach;
	}
	from = sg_dma_address(table->sgl) + p->offset;
	ret = -EINVAL;
	if (sg_dma_len(table->sgl) >= bytes)
		ret = encode(s, p, from);
	dma_buf_unmap_attachment_unlocked(at, table, DMA_TO_DEVICE);
detach:
	dma_buf_detach(buffer, at);
put:
	dma_buf_put(buffer);
	return ret;
}

static long clip_ioctl(struct file *file, unsigned int what, unsigned long where)
{
	void __user *user = (void __user *)where;
	struct session *s = file->private_data;
	struct bird_clip_picture p;
	struct bird_clip_size size;
	long ret;

	switch (what) {
	case BIRD_CLIP_SIZE:
		if (copy_from_user(&size, user, sizeof(size)))
			return -EFAULT;
		mutex_lock(&engine.lock);
		ret = session_size(s, &size);
		mutex_unlock(&engine.lock);
		return ret;
	case BIRD_CLIP_PICTURE:
		if (copy_from_user(&p, user, sizeof(p)))
			return -EFAULT;
		mutex_lock(&engine.lock);
		ret = picture(s, &p);
		mutex_unlock(&engine.lock);
		if (!ret && copy_to_user(user, &p, sizeof(p)))
			ret = -EFAULT;
		return ret;
	}
	return -ENOTTY;
}

static int clip_open(struct inode *inode, struct file *file)
{
	struct session *s;
	int ret;

	if (test_and_set_bit(0, &engine.open))
		return -EBUSY;
	s = kzalloc(sizeof(*s), GFP_KERNEL);
	ret = s ? ve_on(&engine) : -ENOMEM;
	if (ret) {
		kfree(s);
		clear_bit(0, &engine.open);
		return ret;
	}
	file->private_data = s;
	return 0;
}

static int clip_release(struct inode *inode, struct file *file)
{
	struct session *s = file->private_data;

	ve_off(&engine);
	session_free(s);
	kfree(s);
	clear_bit(0, &engine.open);
	return 0;
}

static const struct file_operations clip_files = {
	.owner = THIS_MODULE,
	.open = clip_open,
	.release = clip_release,
	.unlocked_ioctl = clip_ioctl,
};

static struct miscdevice clip_device = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = "bird-clip",
	.fops = &clip_files,
	.mode = 0600,
};

static int __init clip_init(void)
{
	static const u32 numbers[] = { CLOCK_BUS, CLOCK_VE, CLOCK_MEMORY };
	struct of_phandle_args clock = { .args_count = 1 };
	struct of_phandle_args irq = { .args_count = 3, .args = { 0, VE_IRQ, 4 } };
	struct platform_device_info info = {
		.name = "bird-clip", .id = PLATFORM_DEVID_NONE,
		.dma_mask = DMA_BIT_MASK(32),
	};
	int i = 0, ret = -ENODEV;

	clock.np = of_find_compatible_node(NULL, NULL, "allwinner,sun50i-h616-ccu");
	irq.np = of_find_compatible_node(NULL, NULL, "arm,gic-400");
	if (!clock.np || !irq.np)
		goto nodes;
	mutex_init(&engine.lock);
	init_completion(&engine.done);
	engine.pdev = platform_device_register_full(&info);
	if (IS_ERR(engine.pdev)) {
		ret = PTR_ERR(engine.pdev);
		goto nodes;
	}
	engine.base = ioremap(VE_BASE, 0x1000);
	engine.reset = ioremap(VE_BUS_RESET, 4);
	ret = -ENOMEM;
	if (!engine.base || !engine.reset)
		goto clocks;
	for (; i < 3; i++) {
		clock.args[0] = numbers[i];
		engine.clocks[i] = of_clk_get_from_provider(&clock);
		if (IS_ERR(engine.clocks[i])) {
			ret = PTR_ERR(engine.clocks[i]);
			goto clocks;
		}
	}
	engine.irq = irq_create_of_mapping(&irq);
	ret = engine.irq > 0 ? request_irq(engine.irq, ve_irq, 0, "bird-clip", &engine) :
			       -ENXIO;
	if (ret)
		goto clocks;
	ret = misc_register(&clip_device);
	if (!ret)
		goto nodes;
	free_irq(engine.irq, &engine);
clocks:
	while (i--)
		clk_put(engine.clocks[i]);
	if (engine.reset)
		iounmap(engine.reset);
	if (engine.base)
		iounmap(engine.base);
	platform_device_unregister(engine.pdev);
nodes:
	of_node_put(irq.np);
	of_node_put(clock.np);
	return ret;
}
module_init(clip_init);

static void __exit clip_exit(void)
{
	int i;

	misc_deregister(&clip_device);
	free_irq(engine.irq, &engine);
	for (i = 0; i < 3; i++)
		clk_put(engine.clocks[i]);
	iounmap(engine.reset);
	iounmap(engine.base);
	platform_device_unregister(engine.pdev);
}
module_exit(clip_exit);

MODULE_DESCRIPTION("birdOS clips: the H700's H.264 encoder");
MODULE_LICENSE("GPL");
MODULE_IMPORT_NS("DMA_BUF");
