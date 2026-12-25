// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Can the boot ROM read a card that was stopped in the middle of an answer?
 * This is the whole early archive of one trial from memory (README.md, "A card
 * that was still sending"). It reads the card without a pause and mounts
 * nothing on it, until birdjump's 16 s watchdog restarts the unit. It writes to
 * nothing. trial.py knows such a program as /none. If no watchdog comes it restarts in order.
 *
 *     aarch64-linux-gnu-gcc -O2 -static -o none card-cut.c
 *     echo none | cpio -o -H newc --quiet | gzip -9n >card-cut.cpio.gz
 */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <unistd.h>

#define PIECE (1 << 20)
#define SPAN (512ll << 20)	/* from the start of the card, for each reader */

static void reader(int number)
{
	void *to;
	int card;
	long long at = 0;

	if (posix_memalign(&to, 4096, PIECE))
		_exit(1);
	while ((card = open("/dev/mmcblk0", O_RDONLY | O_DIRECT | O_CLOEXEC)) < 0)
		usleep(20000);
	for (;; at = (at + PIECE) % SPAN)
		if (pread(card, to, PIECE, number * SPAN + at) != PIECE)
			usleep(20000);
}

int main(void)
{
	int i;

	mkdir("/dev", 0755);
	mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	/* Two, so the next request waits while one is being answered. */
	for (i = 0; i < 2; i++)
		if (!fork())
			reader(i);
	sleep(60);
	reboot(RB_AUTOBOOT);
	pause();
}
