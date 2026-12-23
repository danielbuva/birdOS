// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * An /init that restarts the way BL31 does, with the watchdog already running.
 * It mounts nothing from the card, so the hard reset can't harm a file.
 *
 *     aarch64-linux-gnu-gcc -O2 -static -nostdlib -ffreestanding -fno-stack-protector [-DRELOAD] \
 *         restart-init.c -o none && echo none | cpio -o -H newc | gzip -9 >restart.cpio.gz
 *     trial.py BOOT PAYLOAD OUT --hang --initrd restart.cpio.gz --append 'rdinit=/none panic=0'
 *
 * Feed the 16 s watchdog, wait 5 s, set 0.5 s as BL31 does. With RELOAD also
 * reload the count, as Linux, U-Boot and restart-bl31.py do. The host sees the
 * answer in the time until the unit is back: about 5.5 s after this starts if
 * the short limit fires at once, 16 s if the old limit still counts, and
 * 26 s if only the reload at the end helps.
 */
#define DOG(o) (*(volatile unsigned *)(dog + (o)))
static long call(long n, long a, long b, long c, long d, long e, long f)
{
	register long x8 __asm__("x8") = n, x0 __asm__("x0") = a, x1 __asm__("x1") = b;
	register long x2 __asm__("x2") = c, x3 __asm__("x3") = d, x4 __asm__("x4") = e, x5 __asm__("x5") = f;

	__asm__ volatile("svc 0" : "+r" (x0) : "r" (x8), "r" (x1), "r" (x2), "r" (x3), "r" (x4), "r" (x5) : "memory");
	return x0;
}

static long tty;

static void say(const char *s)
{
	long n = 0;

	while (s[n])
		n++;
	call(64, tty, (long)s, n, 0, 0, 0);
}

static void wait(long seconds)
{
	long t[2] = { seconds, 0 };

	call(101, (long)t, 0, 0, 0, 0, 0);
}

void _start(void)
{
	long fd, dog;

	call(34, -100, (long)"/dev", 0755, 0, 0, 0);
	call(40, (long)"dev", (long)"/dev", (long)"devtmpfs", 0, 0, 0);
	tty = call(56, -100, (long)"/dev/kmsg", 1, 0, 0, 0);
	fd = call(56, -100, (long)"/dev/mem", 02 | 04010000, 0, 0, 0);	/* O_RDWR | O_SYNC */
	dog = call(222, 0, 4096, 3, 1, fd, 0x03009000);
	if (dog < 0 && dog > -4096) {
		say("bird-restart: no watchdog registers");
		for (;;)
			wait(60);
	}
	DOG(0xb0) = 0x14af;
	say("bird-restart: fed, 5 s to go");
	wait(5);
	say("bird-restart: now as BL31");
	DOG(0xb4) = 1;
	DOG(0xb8) = 1;
#ifdef RELOAD
	DOG(0xb0) = 0x14af;
#endif
	wait(21);
	say("bird-restart: missed, reloading");
	DOG(0xb0) = 0x14af;
	for (;;)
		wait(60);
}
