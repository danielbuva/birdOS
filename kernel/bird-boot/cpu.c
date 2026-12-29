// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * The CPU at 1416 MHz and 1.15 V, what the maker gives this chip (grade 5,
 * revision 2) and Linux's table has (tools/system/cpu-volts.dtso). The first
 * stage leaves 1008 MHz. Voltage first, then clock, and any doubt leaves the
 * clock as it is. The loader's cpu-clock patch takes the same steps with 1.10 V
 * when U-Boot starts instead, until Linux's speed driver sets its own.
 */
#include "boot.h"
#include <libfdt.h>

#define TWI		0x07081400UL
#define TWI_DATA	(TWI + 0x08)
#define TWI_CTL		(TWI + 0x0c)
#define TWI_STAT	(TWI + 0x10)	/* write: clock divider */
#define TWI_CLK		(TWI + 0x14)
#define TWI_GATE	0x0701019cUL
#define ACK_CLEAR	(1u << 3)
#define STOP		(1u << 4)
#define START		(1u << 5)
#define ENABLE		(1u << 6)

#define PMIC		0x34
#define CPU_VOLTAGE	0x83		/* 500 mV and 10 mV steps */
#define BATTERY		0xa4		/* what is left, in percent */
#define V0900		40
#define V1150		65
#define RAMP		(800 * TICKS_US)	/* 25 steps, 31 us each at the slow setting */

#define PLL		0x03001000UL
#define PLL_1416	(58u << 8)	/* 24 MHz * 59 */
#define PLL_OUT		(1u << 27)
#define PLL_LOCKED	(1u << 28)
#define PLL_LOCK_ON	(1u << 29)
#define PLL_ON		(1u << 31)
#define CPU_SOURCE	0x03001500UL
#define FROM_24M	(0u << 24)
#define FROM_PLL	(3u << 24)

/* How far it came (0: all the way), voltage before and after, PLL register. */
static u32 result[4];
static u64 ticks[4];

static void wait_us(u32 us)
{
	u64 since = counter();

	while (counter() - since < us * TICKS_US)
		;
}

static int twi(u32 what, u32 want)
{
	int n;

	writel(ENABLE | ACK_CLEAR | what, TWI_CTL);
	for (n = 0; n < 500; n++, wait_us(1))	/* 25 us is one byte */
		if (readl(TWI_CTL) & ACK_CLEAR)
			return readl(TWI_STAT) == want ? 0 : -1;
	return -1;
}

static int put(u32 byte, u32 want)
{
	writel(byte, TWI_DATA);
	return twi(0, want);
}

static void stop(void)
{
	int n;

	writel(ENABLE | ACK_CLEAR | STOP, TWI_CTL);
	for (n = 0; n < 100 && readl(TWI_STAT) != 0xf8; n++)
		wait_us(1);
}

static int pmic_read(u32 reg, u32 *value)
{
	int err = twi(START, 0x08) || put(PMIC << 1, 0x18) || put(reg, 0x28) ||
		  twi(START, 0x10) || put(PMIC << 1 | 1, 0x40) || twi(0, 0x58);

	if (!err)
		*value = readl(TWI_DATA) & 0xff;
	stop();
	return err;
}

static int pmic_write(u32 reg, u32 value)
{
	int err = twi(START, 0x08) || put(PMIC << 1, 0x18) || put(reg, 0x28) || put(value, 0x28);

	stop();
	return err;
}

static void twi_on(void)
{
	setbits_le32(TWI_GATE, 1u << 0 | 1u << 16);
	wait_us(2);
	writel(5 << 3, TWI_CLK);		/* 24 MHz / 60 = 400 kHz */
	writel(ENABLE, TWI_CTL);
}

void cpu_voltage(void)
{
	u32 now, back = 0;

	ticks[0] = counter();
	result[0] = 2;
	twi_on();
	if (pmic_read(CPU_VOLTAGE, &now))
		return;
	result[1] = now;
	result[0] = 3;
	if ((now & 0x7f) < V0900 || (now & 0x7f) > V1150 + 1)
		return;
	result[0] = 4;
	if ((now & 0x7f) < V1150 && pmic_write(CPU_VOLTAGE, (now & 0x80) | V1150))
		return;
	result[0] = 5;
	if (pmic_read(CPU_VOLTAGE, &back) || (back & 0x7f) < V1150)
		return;
	result[2] = back;
	result[0] = 6;
	ticks[1] = counter();
}

#ifdef BESIDE
int battery_percent(void)
{
	u32 value;

	twi_on();
	return pmic_read(BATTERY, &value) || (value & 0x7f) > 100 ? -1 : (int)(value & 0x7f);
}
#endif

/* Called as soon as the voltage may have arrived, and again if it had not. */
void cpu_clock(void)
{
	u32 val;
	int n;

	if (result[0] != 6 || counter() - ticks[1] < RAMP)
		return;
	ticks[2] = counter();
	clrsetbits_le32(CPU_SOURCE, 3u << 24, FROM_24M);
	wait_us(1);
	val = readl(PLL) & ~PLL_LOCK_ON;
	writel(val, PLL);
	val &= ~PLL_OUT;
	writel(val, PLL);
	val &= ~(0xffu << 8 | 0xfu | 0x3fu << 16);
	val |= PLL_1416 | PLL_ON;
	writel(val, PLL);
	val |= PLL_LOCK_ON;
	writel(val, PLL);
	for (n = 0; n < 5000 && !(readl(PLL) & PLL_LOCKED); n++)
		wait_us(1);
	wait_us(20);
	result[3] = readl(PLL);
	if (n == 5000) {
		/* 24 MHz still starts Linux. Never select a PLL that is not locked. */
		result[0] = 7;
		return;
	}
	writel(val | PLL_OUT, PLL);
	clrsetbits_le32(CPU_SOURCE, 3u << 24, FROM_PLL);
	result[0] = 0;
	ticks[3] = counter();
}

void cpu_report(void *to)
{
	fdt32_t cells[CPU_REPORT / 4];
	int i;

	for (i = 0; i < 4; i++) {
		cells[i] = cpu_to_fdt32(result[i]);
		cells[4 + 2 * i] = cpu_to_fdt32(ticks[i] >> 32);
		cells[5 + 2 * i] = cpu_to_fdt32((u32)ticks[i]);
	}
	memcpy(to, cells, sizeof(cells));
}
