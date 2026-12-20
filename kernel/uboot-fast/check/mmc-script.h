// SPDX-License-Identifier: GPL-2.0+
// Shared by the host register tests and the diskless FAT guest. Only
// read commands go through the driver. Card discovery and cache
// operations are stubs. The including file supplies the register model.
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef unsigned long ulong, lbaint_t;
typedef uint32_t u32;
typedef uint64_t u64;
#ifndef ENOMEDIUM
#define ENOMEDIUM ENODEV
#endif
#define CONFIG_ARCH_SUNXI 1
#define CONFIG_SUN50I_GEN_H6 1
#define CONFIG_SUNXI_GEN_NCAT2 0
#define CONFIG_IS_ENABLED(x) ENABLE_##x
#define ENABLE_BLK 1
#define ENABLE_MMC_TINY 0
#define IS_ENABLED(x) (x)
#define __aligned(x) __attribute__((aligned(x)))
#define ARCH_DMA_MINALIGN 64
#define DIV_ROUND_UP(x,d) (((x) + (d) - 1) / (d))
#define ALIGN_DOWN(x,a) ((x) & ~((a) - 1UL))
#define ALIGN(x,a) ALIGN_DOWN((x) + (a) - 1, a)
#define min(x,y) ((x) < (y) ? (x) : (y))
#define BIT(n) (1UL << (n))
#define MMC_CMD_STOP_TRANSMISSION 12
#define MMC_CMD_READ_SINGLE_BLOCK 17
#define MMC_CMD_READ_MULTIPLE_BLOCK 18
#define MMC_DATA_READ 1
#define MMC_DATA_WRITE 2
#define MMC_RSP_PRESENT 1
#define MMC_RSP_BUSY 2
#define MMC_RSP_136 4
#define MMC_RSP_CRC 8
#define MMC_RSP_R1 (MMC_RSP_PRESENT | MMC_RSP_CRC)
#define pr_debug(...)
#define debug(...) ((void)0)
#define log_err(...)
#include "registers.h"

struct sunxi_mmc_priv { unsigned fatal_err; struct sunxi_mmc *reg; };
struct blk_desc { int devnum, hwpart; ulong lba; };
struct udevice { struct sunxi_mmc_priv *priv; struct blk_desc *blk; };
struct mmc {
	struct udevice *dev;
	u32 cid[4], high_capacity, read_bl_len, has_init, init_in_progress;
	u64 capacity;
};
struct mmc_cmd { u32 cmdidx, resp_type, cmdarg, response[4]; };
struct mmc_data { union { void *src, *dest; }; u32 blocks, blocksize, flags; };
static struct sunxi_mmc regs;
static struct sunxi_mmc_priv host = { 0, &regs };
static struct blk_desc disk = { 0, 0, 131072 };
static struct udevice device = { &host, &disk };
static struct mmc card;
static bool bird_card_dead;
static ulong us;

static u32 io_read(u32 *p);
static void io_write(u32 v, u32 *p);

#define dev_get_priv(d) ((d)->priv)
#define dev_get_uclass_plat(d) ((d)->blk)
#define readl(p) io_read((u32 *)(p))
#define readl_relaxed(p) readl(p)
#define writel(v,p) io_write((u32)(v), (u32 *)(p))
#define setbits_le32(p,v) writel(readl(p) | (v), p)
#define clrbits_le32(p,v) writel(readl(p) & ~(v), p)
#define dmb() ((void)0)
#define flush_dcache_range(a,b) ((void)0)
#define invalidate_dcache_range(a,b) ((void)(a), (void)(b))
static void udelay(ulong delta) { us += delta; }

#define find_mmc_device(n) ((n) == 0 ? &card : NULL)
#define mmc_get_b_max(m,d,b) 65535
#define mmc_switch_part(m,p) 0
#define blk_dselect_hwpart(d,p) 0
#define mmc_set_blocklen(m,n) 0
#define mmc_send_stop_transmission(m,b) 0
#define bird_read_begin() ((void)0)
#define bird_read_end(n) ((void)0)
