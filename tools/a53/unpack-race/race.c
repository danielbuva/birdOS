// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * How long does a kernel take to unpack while the card sends it, in one, two or
 * four parts? docs/BOOT_TECHNIQUES.md#more-than-two-parts
 *
 *   race IMAGE PREFIX PARTS TURN RUNS CORE MB/s...
 *
 * pack.py writes the parts: PREFIX1.0, PREFIX2.0 and so on, with their places in
 * PREFIX2.cuts. A PREFIX whose name begins with z holds zstd, any other Brotli.
 * Each part has a core of its own from CORE on. Its bytes become readable at the
 * card's pace, all parts taking turns of TURN bytes, as in a file laid out for
 * it. The clock stands in for the card. 0 MB/s: everything is in memory.
 * What bird-boot does with a half is done here too: 8 KB at a time, a sum over
 * the packed bytes, calls and addresses undone on the way to the Image. Every
 * Image is compared with the real one. Prints the time from the first byte to
 * the last part, and cycles for each part where the kernel counts them.
 */
#define _GNU_SOURCE
#include <brotli/decode.h>
#define ZSTD_STATIC_LINKING_ONLY
#include <zstd.h>
#define XXH_STATIC_LINKING_ONLY
#include <xxhash.h>
#include <linux/perf_event.h>
#include <pthread.h>
#include <sched.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

typedef uint32_t u32;
#include "branch.h"

#define FEED	8192u
#define ROOM	(24ul << 20)
#define MEMORY	(32ul << 20)
#define HUGE	(2ul << 20)
#define MOST	64

struct part {
	uint8_t *in, *memory, *plain;
	size_t size, from, to;
	uint64_t cycles, end;
	const char *wrong;
	int core;
};

/* The place in the Image, and the bytes of a word that is not whole yet. */
struct out {
	uint64_t at, end;
	u32 word, bytes;
};

static struct part part[4];
static int parts;
static bool zstd;
static size_t turn;
static uint8_t *image;
static double rate;		/* bytes a second */
static uint64_t start, hertz;
static pthread_barrier_t gate;

static uint64_t counter(void)
{
	uint64_t now;

	asm volatile("isb; mrs %0, cntvct_el0" : "=r" (now));
	return now;
}

/* Until the card would have sent the first n bytes of this part. */
static void arrive(int which, size_t n)
{
	size_t whole = (n - 1) / turn, all = n;
	uint64_t due;
	int i;

	if (!rate)
		return;
	for (i = 0; i < parts; i++) {
		size_t before = (i < which ? whole + 1 : whole) * turn;

		if (i != which)
			all += before < part[i].size ? before : part[i].size;
	}
	due = start + (uint64_t)(all / rate * hertz);
	while (counter() < due)
		asm volatile("yield");
}

/* As put() in kernel/bird-boot/halves.h. */
static bool put(struct out *o, const uint8_t *from, size_t bytes)
{
	uint64_t base = (uint64_t)image, at, i, whole;

	if (bytes > o->end - o->at - o->bytes)
		return false;
	for (; o->bytes && bytes; bytes--) {
		o->word |= (u32)*from++ << 8 * o->bytes;
		if (++o->bytes < 4)
			continue;
		*(u32 *)o->at = branch_undo(o->word, o->at - base);
		o->at += 4;
		o->word = o->bytes = 0;
	}
	whole = bytes & ~3ul;
	for (at = o->at, i = 0; i < whole; i += 4) {
		u32 word;

		memcpy(&word, from + i, 4);
		if ((word & 0x98000000) == 0x90000000)
			word = branch_undo(word, at + i - base);
		*(u32 *)(at + i) = word;
	}
	o->at += whole;
	from += whole;
	bytes -= whole;
	for (; bytes; bytes--)
		o->word |= (u32)*from++ << 8 * o->bytes++;
	return true;
}

static bool last_bytes(struct out *o)
{
	uint8_t *at = (uint8_t *)o->at;

	if (o->at + o->bytes != o->end)
		return false;
	for (; o->bytes; o->bytes--, o->word >>= 8)
		*at++ = o->word;
	return true;
}

static void *take(void *of, size_t bytes)
{
	uint8_t **at = of, *got = *at;

	*at += (bytes + 63) & ~63ul;
	return got;
}

static void keep(void *of, void *what)
{
	(void)of;
	(void)what;
}

static bool brotli_part(int which, struct part *p, struct out *o, XXH64_state_t *sum)
{
	uint8_t *memory = p->memory;
	BrotliDecoderState *state = BrotliDecoderCreateInstance(take, keep, &memory);
	BrotliDecoderResult result = BROTLI_DECODER_RESULT_ERROR;
	size_t used = 0;

	while (used < p->size) {
		const uint8_t *next = p->in + used;
		size_t left = turn - used % turn, none = 0;

		if (left > p->size - used)
			left = p->size - used;
		if (left > FEED)
			left = FEED;
		arrive(which, used + left);
		XXH64_update(sum, next, left);
		used += left;
		do {
			result = BrotliDecoderDecompressStream(state, &left, &next, &none, NULL, NULL);
			while (BrotliDecoderHasMoreOutput(state)) {
				size_t bytes = 0;
				const uint8_t *from = BrotliDecoderTakeOutput(state, &bytes);

				if (!put(o, from, bytes))
					return false;
			}
		} while (result == BROTLI_DECODER_RESULT_NEEDS_MORE_OUTPUT);
		if (result == BROTLI_DECODER_RESULT_ERROR)
			return false;
	}
	return result == BROTLI_DECODER_RESULT_SUCCESS;
}

/* The decoder needs the packed words for its matches, so they stay beside the Image. */
static bool zstd_part(int which, struct part *p, struct out *o, XXH64_state_t *sum)
{
	ZSTD_DCtx *state = ZSTD_initStaticDCtx(p->memory, MEMORY);
	size_t used = 0, made = 0, need, got;

	if (!state || ZSTD_isError(ZSTD_decompressBegin(state)))
		return false;
	while ((need = ZSTD_nextSrcSizeToDecompress(state))) {
		if (need > p->size - used)
			return false;
		arrive(which, used + need);
		XXH64_update(sum, p->in + used, need);
		got = ZSTD_decompressContinue(state, p->plain + made, ROOM - made, p->in + used, need);
		if (ZSTD_isError(got) || !put(o, p->plain + made, got))
			return false;
		used += need;
		made += got;
	}
	return used == p->size;
}

static void *run(void *argument)
{
	int which = (long)argument, count;
	struct part *p = &part[which];
	struct perf_event_attr cycles = { .type = PERF_TYPE_RAW, .size = sizeof(cycles),
					  .config = 0x11, .exclude_kernel = 1, .exclude_hv = 1 };
	struct out o = { (uint64_t)image + p->from, (uint64_t)image + p->to, 0, 0 };
	XXH64_state_t sum;
	cpu_set_t set;

	CPU_ZERO(&set);
	CPU_SET(p->core, &set);
	p->wrong = sched_setaffinity(0, sizeof(set), &set) ? "has no core" : NULL;
	XXH64_reset(&sum, 0);
	count = syscall(SYS_perf_event_open, &cycles, 0, -1, -1, 0);
	pthread_barrier_wait(&gate);
	if (!which)
		start = counter();
	pthread_barrier_wait(&gate);
	if (!(zstd ? zstd_part : brotli_part)(which, p, &o, &sum) || !last_bytes(&o) || !XXH64_digest(&sum))
		p->wrong = "does not unpack";
	p->end = counter();
	p->cycles = 0;
	if (count >= 0) {
		if (read(count, &p->cycles, sizeof(p->cycles)) != sizeof(p->cycles))
			p->cycles = 0;
		close(count);
	}
	return NULL;
}

static void *memory(size_t bytes)
{
	void *at = aligned_alloc(HUGE, bytes);

	if (!at) {
		perror("memory");
		exit(1);
	}
	memset(at, 1, bytes);			/* so that no run pays for its pages */
	return at;
}

static uint8_t *load(const char *name, size_t *size)
{
	FILE *file = fopen(name, "rb");
	uint8_t *data = memory(ROOM);

	if (!file) {
		perror(name);
		exit(1);
	}
	*size = fread(data, 1, ROOM, file);
	fclose(file);
	return data;
}

static int up(const void *a, const void *b)
{
	double x = *(const double *)a, y = *(const double *)b;

	return (x > y) - (x < y);
}

int main(int count, char **word)
{
	size_t size, all = 0, cut[5];
	const char *name;
	char path[4096];
	uint8_t *right;
	int i, r, runs, at;
	FILE *cuts;

	if (count < 8)
		goto usage;
	parts = atoi(word[3]);
	turn = strtoul(word[4], NULL, 0);
	runs = atoi(word[5]);
	if (parts < 1 || parts > 4 || !turn || runs < 1 || runs > MOST)
		goto usage;
	name = strrchr(word[2], '/');
	zstd = (name ? name[1] : word[2][0]) == 'z';
	asm volatile("mrs %0, cntfrq_el0" : "=r" (hertz));
	if (!hertz)
		hertz = 1000000000;		/* qemu-user */
	right = load(word[1], &size);
	image = memory(ROOM);
	snprintf(path, sizeof(path), "%s%d.cuts", word[2], parts);
	cuts = fopen(path, "r");
	for (i = 0; i <= parts; i++)
		if (!cuts || fscanf(cuts, "%zu", &cut[i]) != 1 || cut[i] > size || (cut[i] & 3 && i < parts)) {
			fprintf(stderr, "%s: not the places of %d parts\n", path, parts);
			return 1;
		}
	fclose(cuts);
	for (i = 0; i < parts; i++) {
		snprintf(path, sizeof(path), "%s%d.%d", word[2], parts, i);
		part[i].in = load(path, &part[i].size);
		part[i].memory = memory(MEMORY);
		part[i].plain = zstd ? memory(ROOM) : NULL;
		part[i].from = cut[i];
		part[i].to = cut[i + 1];
		part[i].core = atoi(word[6]) + i;
		all += part[i].size;
	}
	for (at = 7; at < count; at++) {
		double took[MOST], cycles[4][MOST], sent;

		rate = atof(word[at]) * 1e6;
		sent = rate ? all / rate * 1e3 : 0;
		for (r = 0; r < runs; r++) {
			pthread_t thread[4];
			uint64_t end = 0;

			memset(image, 0, size);
			pthread_barrier_init(&gate, NULL, parts);
			for (i = 0; i < parts; i++)
				if (pthread_create(&thread[i], NULL, run, (void *)(long)i)) {
					perror("thread");
					return 1;
				}
			for (i = 0; i < parts; i++)
				pthread_join(thread[i], NULL);
			for (i = 0; i < parts; i++) {
				if (part[i].wrong) {
					printf("part %d %s\n", i, part[i].wrong);
					return 1;
				}
				if (part[i].end > end)
					end = part[i].end;
				cycles[i][r] = part[i].cycles / 1e6;
			}
			took[r] = (end - start) * 1e3 / hertz;
			if (memcmp(image, right, size)) {
				puts("another Image");
				return 1;
			}
		}
		qsort(took, runs, sizeof(*took), up);
		printf("%s%d turn %zu cores %d+ MB/s %s: %zu bytes, sent %.1f ms, done %.1f (%.1f to %.1f)",
		       word[2], parts, turn, part[0].core, word[at], all, sent, took[runs / 2], took[0], took[runs - 1]);
		for (i = 0; !rate && i < parts; i++) {
			qsort(cycles[i], runs, sizeof(**cycles), up);
			printf("%s%.1f", i ? " " : ", million cycles ", cycles[i][runs / 2]);
		}
		puts(", same Image");
		fflush(stdout);
	}
	return 0;
usage:
	fputs("race IMAGE PREFIX PARTS TURN RUNS CORE MB/s...\n", stderr);
	return 2;
}
