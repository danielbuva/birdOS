// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * What one request to the card costs, stage by stage. Reads only.
 *
 *     card-request DEVICE GIGABYTES COUNT [REGISTERS]
 *
 * DEVICE is /dev/mmcblk0, read past the page cache within its first GIGABYTES. For 4, 16, 64 and
 * 128 KB, one after the other and scattered, COUNT requests each, one line of medians in
 * microseconds, then the same with two readers, where the second request waits in the queue.
 * With REGISTERS, the controller's address (0x4020000), another core watches
 * the controller, because this kernel can't trace. Reading a register changes nothing there. The
 * caller has to keep the controller powered: with its clock off a register says nothing.
 *
 *     ask      read() called until the command is on the wire: file system calls, queue, DMA set-up
 *     answer   until the card has answered the command
 *     first    until its first data has arrived: the card looks for them
 *     data     until all is there and the card is told to stop
 *     irq      until Linux's interrupt handler has seen it
 *     back     until read() returns
 *     gap      two readers: from all there to the next command
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

enum { CARG = 0x1c / 4, RINTR = 0x38 / 4, CBCR = 0x48 / 4 };
#define ANSWERED	(1u << 2)
#define ENDED		(1u << 3 | 1u << 14)	/* data over, stop command done */
enum { ASKED, SENT, TOLD, FIRST, WHOLE, SEEN, BACK, TIMES };

struct request {
	uint32_t lba, bytes;
	double at[TIMES];
	atomic_int state;		/* 1 asked, 2 returned */
};
static struct request *all;
static int total, readers, device;
static atomic_int next, stop;
static volatile uint32_t *card;

static double now(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC_RAW, &t);
	return t.tv_sec * 1e6 + t.tv_nsec / 1e3;
}

static void pin(int cpu)
{
	cpu_set_t set;

	CPU_ZERO(&set);
	CPU_SET(cpu, &set);
	sched_setaffinity(0, sizeof(set), &set);
}

/* Follows every command on the wire. Of one that is not ours only the way past it. */
static void *watch(void *unused)
{
	uint32_t was = card[CARG];

	(void)unused;
	pin(3);
	while (!stop) {
		uint32_t lba = card[CARG], count;
		struct request *r = NULL;
		double sent = now();
		int i, last = next;

		if (lba == was)
			continue;
		was = lba;
		for (i = last - 1; i >= 0 && i >= last - 4; i--)
			if (all[i].lba == lba && all[i].state == 1)
				r = &all[i];
		if (!r)
			continue;
		r->at[SENT] = sent;
		while (!stop && r->state == 1 && card[CARG] == lba) {
			uint32_t raw = card[RINTR];

			count = card[CBCR];
			if (!r->at[TOLD] && raw & ANSWERED)
				r->at[TOLD] = now();
			if (!r->at[FIRST] && r->at[TOLD] && count && count <= r->bytes)
				r->at[FIRST] = now();
			if (!r->at[WHOLE] && (raw & ENDED) == ENDED)
				r->at[WHOLE] = now();
			if (r->at[WHOLE] && !(raw & ENDED)) {
				r->at[SEEN] = now();
				break;
			}
		}
	}
	return NULL;
}

static void *reader(void *number)
{
	void *to;

	pin(1 + (int)(intptr_t)number);
	if (posix_memalign(&to, 4096, 128 << 10))
		exit(3);
	for (;;) {
		int i = atomic_fetch_add(&next, 1);
		struct request *r = &all[i];

		if (i >= total)
			break;
		r->at[ASKED] = now();
		r->state = 1;
		if (pread(device, to, r->bytes, (off_t)r->lba * 512) != (ssize_t)r->bytes) {
			fprintf(stderr, "read at sector %u: %s\n", r->lba, strerror(errno));
			exit(1);
		}
		r->at[BACK] = now();
		r->state = 2;
	}
	free(to);
	return NULL;
}

static int order(const void *a, const void *b)
{
	double d = *(const double *)a - *(const double *)b;

	return (d > 0) - (d < 0);
}

static void say(const char *name, int from, int to)
{
	double *d = malloc(total * sizeof(*d));
	int i, n = 0;

	for (i = 0; i < total; i++)
		if (all[i].at[from] && all[i].at[to] >= all[i].at[from])
			d[n++] = all[i].at[to] - all[i].at[from];
	qsort(d, n, sizeof(*d), order);
	if (n)
		printf(" %s %.0f (%.0f-%.0f)", name, d[n / 2], d[n / 10], d[n * 9 / 10]);
	free(d);
}

/* From the end of one request's data to the next command, whoever asked for it. */
static void say_gap(void)
{
	double *d = malloc(total * sizeof(*d));
	int i, k, n = 0;

	for (i = 0; i < total; i++) {
		double best = 0;

		for (k = i - 3; k <= i + 3; k++)
			if (k >= 0 && k < total && k != i && all[i].at[WHOLE] && all[k].at[SENT] > all[i].at[WHOLE] &&
			    (!best || all[k].at[SENT] < best))
				best = all[k].at[SENT];
		if (best)
			d[n++] = best - all[i].at[WHOLE];
	}
	qsort(d, n, sizeof(*d), order);
	if (n)
		printf(" gap %.0f (%.0f-%.0f)", d[n / 2], d[n / 10], d[n * 9 / 10]);
	free(d);
}

int main(int argc, char **argv)
{
	static const int sizes[] = { 4, 16, 64, 128 };
	uint64_t sectors, at;
	int count, s, scattered, i, seen;

	if (argc != 4 && argc != 5)
		return fputs("usage: card-request DEVICE GIGABYTES COUNT [REGISTERS]\n", stderr), 2;
	sectors = strtoull(argv[2], NULL, 0) << 21;
	count = atoi(argv[3]);
	device = open(argv[1], O_RDONLY | O_DIRECT | O_CLOEXEC);
	if (device < 0 || count < 1 || count > 100000 || sectors < (uint64_t)count * 256 * 2 || sectors > UINT32_MAX)
		return fprintf(stderr, "%s: can't be read, or too small for so many requests\n", argv[1]), 2;
	if (argc == 5) {
		int memory = open("/dev/mem", O_RDONLY | O_SYNC | O_CLOEXEC);

		card = mmap(NULL, 4096, PROT_READ, MAP_SHARED, memory, strtoul(argv[4], NULL, 0));
		if (memory < 0 || card == MAP_FAILED)
			return perror("/dev/mem"), 2;
	}
	total = count;
	all = calloc(total, sizeof(*all));
	srand48(1);
	for (readers = 1; readers <= 2; readers++)
		for (s = 0; s < 4; s++)
			for (scattered = 0; scattered < 2; scattered++) {
				pthread_t follow, who[2];
				double began, took;
				uint32_t step = sizes[s] * 2;

				memset(all, 0, total * sizeof(*all));
				at = (uint64_t)(drand48() * (sectors - (uint64_t)total * step)) & ~255ull;
				for (i = 0; i < total; i++) {
					all[i].bytes = sizes[s] << 10;
					all[i].lba = scattered ? (uint32_t)(drand48() * (sectors - 256)) & ~255u : at + (uint64_t)i * step;
				}
				next = stop = 0;
				if (card && pthread_create(&follow, NULL, watch, NULL))
					return 3;
				began = now();
				for (i = 0; i < readers; i++)
					if (pthread_create(&who[i], NULL, reader, (void *)(intptr_t)i))
						return 3;
				for (i = 0; i < readers; i++)
					pthread_join(who[i], NULL);
				took = now() - began;
				stop = 1;
				if (card)
					pthread_join(follow, NULL);
				for (i = seen = 0; i < total; i++)
					seen += all[i].at[SEEN] > 0;
				printf("%d reader%s %3d KB %s: each %.0f, %.1f MB/s, watched %d of %d;", readers, readers > 1 ? "s" : " ",
				       sizes[s], scattered ? "scattered " : "in a row  ", took / total,
				       total * (sizes[s] * 1024.0) / took, seen, total);
				say("read", ASKED, BACK);
				if (card) {
					say("ask", ASKED, SENT);
					say("answer", SENT, TOLD);
					say("first", TOLD, FIRST);
					say("data", FIRST, WHOLE);
					say("irq", WHOLE, SEEN);
					say("back", SEEN, BACK);
					if (readers > 1)
						say_gap();
				}
				puts("");
				fflush(stdout);
			}
	return 0;
}
