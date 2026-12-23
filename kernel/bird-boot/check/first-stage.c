// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * For the emulated board only: leaves the card as our first stage does
 * (selected, four lines, block reads), then enters bird-boot like BL31.
 */
typedef unsigned int u32;
typedef unsigned long ulong;
#define MMC 0x04020000UL
#define R(o) (*(volatile u32 *)(MMC + (o)))
#define ERRORS 0xbfc2u

void begin(void);
__asm__(".globl begin\nbegin: msr daifset, #15\nldr x0, =0x4cff0000\nmov sp, x0\nbl card\nldr x0, =0x4a000000\nic iallu\nisb\nbr x0\n");

static int command(u32 n, u32 arg, u32 flags)
{
	R(0x38) = 0xffffffff;
	R(0x1c) = arg;
	R(0x18) = 0x80000000u | flags | n;
	while (!(R(0x38) & (4 | ERRORS)))
		;
	return R(0x38) & ERRORS ? -1 : 0;
}

static void clock(int on)
{
	R(0x04) = on ? 1u << 16 : 0;
	R(0x18) = 1u << 31 | 1u << 21 | 1u << 13;
	while (R(0x18) & 1u << 31)
		;
	R(0x38) = 0xffffffff;
}

void card(void)
{
	u32 rca;

	*(volatile u32 *)0x0300184cUL = 1u << 16 | 1;
	*(volatile u32 *)0x03001830UL = 0x8100000b;
	R(0) = 7;
	while (R(0) & 7)
		;
	clock(0);
	clock(1);
	command(0, 0, 1u << 15);
	command(8, 0x1aa, 0x140);
	do {
		command(55, 0, 0x140);
		command(41, 0x40300000, 0x40);
	} while (!(R(0x20) & 1u << 31));
	command(2, 0, 0x1c0);
	command(3, 0, 0x140);
	rca = R(0x20) & 0xffff0000;
	command(7, rca, 0x140);
	command(55, rca, 0x140);
	command(6, 2, 0x140);
	R(0x0c) = 1;
}
