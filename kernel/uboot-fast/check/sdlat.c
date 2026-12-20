/*
 * Per-request latency of O_DIRECT sequential reads, to find card stalls.
 * usage: sdlat DEV OFFSET SPAN REQ TOTAL_MIB [IDLE_MS_EVERY_64MIB]
 * Loops over SPAN until TOTAL_MIB is read. Prints each request slower than
 * 4x the median of the first 64 (at least 30 ms): time, MiB read so far,
 * offset, ms. Last line is a summary. Read-only.
 * sdlat --regions FILE FIRST_LBA REGION_SECTORS
 * Compare 18 equal reads around six proposed boundaries. Units are
 * 512-byte sectors from the beginning of FILE. No writes or retries.
 */
#define _GNU_SOURCE
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static double clock_ms(clockid_t clock)
{
	struct timespec t;

	if (clock_gettime(clock, &t))
		exit(3);
	return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static double now(void)
{
	return clock_ms(CLOCK_MONOTONIC);
}

static int regions(const char *file, const char *start, const char *width)
{
	/* One 64 KiB descriptor per sample in the U-Boot model. Linux may
	 * split the request. Each group uses two fresh regions and three
	 * disjoint ranges. Each range comes first, second and last twice.
	 */
	static const char *order[] = {"LXR", "RLX", "XRL", "RXL", "XLR", "LRX"};
	enum { blocks = 128, half = blocks / 2, bytes = blocks * 512 };
	struct sample { long long lba; double start, elapsed, cpu; } samples[6][3];
	char *a, *b;
	long long first = strtoll(start, &a, 10), step = strtoll(width, &b, 10);
	long long last = LLONG_MAX / 512 - 3 * half;
	void *buf;
	int fd;

	if (*a || *b || first < 3 * half || first > last || step < 3 * half ||
	    step > (last - first) / 10 || first % 8 || step % 8)
		return 2;
	fd = open(file, O_RDONLY | O_DIRECT);
	if (fd < 0)
		return 2;
	if (posix_memalign(&buf, 4096, bytes)) {
		close(fd);
		return 2;
	}
	for (int i = 0; i < bytes; i += 4096)
		((volatile char *)buf)[i] = 0;
	double begin = now();
	for (int i = 0; i < 6; i++) {
		long long edge = first + 2 * i * step;

		for (int j = 0; j < 3; j++) {
			struct sample *s = &samples[i][j];
			char side = order[i][j];
			double cpu;

			s->lba = edge + (side == 'L' ? -3 * half : side == 'R' ? half : -half);
			cpu = clock_ms(CLOCK_THREAD_CPUTIME_ID);
			s->start = now();
			if (pread(fd, buf, bytes, s->lba * 512) != bytes) {
				free(buf);
				close(fd);
				return 3;
			}
			s->elapsed = now() - s->start;
			s->cpu = clock_ms(CLOCK_THREAD_CPUTIME_ID) - cpu;
		}
	}
	free(buf);
	close(fd);
	/* Report only complete groups, after the last timed read. */
	puts("edge_lba,side,lba,blocks,start_us,wall_us,thread_us");
	for (int i = 0; i < 6; i++) {
		for (int j = 0; j < 3; j++) {
			struct sample *s = &samples[i][j];

			printf("%lld,%c,%lld,%d,%.3f,%.3f,%.3f\n", first + 2 * i * step,
			       order[i][j], s->lba, blocks, 1000 * (s->start - begin),
			       1000 * s->elapsed, 1000 * s->cpu);
		}
	}
	return 0;
}

static int cmp(const void *a, const void *b)
{
	double d = *(double *)a - *(double *)b;

	return d < 0 ? -1 : d > 0;
}

int main(int c, char **v)
{
	if (c >= 2 && !strcmp(v[1], "--regions"))
		return c == 5 ? regions(v[2], v[3], v[4]) : 2;
	if (c < 6)
		return 2;
	int fd = open(v[1], O_RDONLY | O_DIRECT);
	long long off = atoll(v[2]), span = atoll(v[3]), pos = 0;
	size_t req = atol(v[4]);
	long n = atoll(v[5]) * 1048576 / req, idle = c > 6 ? atol(v[6]) : 0;
	long every = 67108864 / req, slow = 0;
	double *ms = malloc(n * sizeof(*ms)), first[64], lim = 1e9, t0 = now(), lost = 0;
	void *buf;

	if (fd < 0 || !ms || posix_memalign(&buf, 4096, req))
		return 2;
	for (long i = 0; i < n; i++) {
		double t = now();

		if (pread(fd, buf, req, off + pos) != (ssize_t)req)
			return 3;
		ms[i] = now() - t;
		if (i < 64)
			first[i] = ms[i];
		if (i == 63) {
			qsort(first, 64, sizeof(*first), cmp);
			lim = first[32] * 4 > 30 ? first[32] * 4 : 30;
		}
		if (ms[i] > (i < 64 ? 30 + req / 10000.0 : lim)) {
			slow++;
			lost += ms[i];
			if (slow <= 60)
				printf("slow t=%.0f mib=%.1f off=%lld ms=%.1f\n", t - t0,
				       i * (req / 1048576.0), off + pos, ms[i]);
		}
		pos = pos + (long long)req + (long long)req > span ? 0 : pos + (long long)req;
		if (idle && i % every == every - 1)
			usleep(idle * 1000);
	}
	double total = now() - t0;

	qsort(ms, n, sizeof(*ms), cmp);
	printf("n=%ld req=%zu median=%.3f p99=%.3f p999=%.3f max=%.1f slow=%ld lost_ms=%.0f mbps=%.2f\n", n, req,
	       ms[n / 2], ms[n * 99 / 100], ms[n * 999 / 1000], ms[n - 1], slow, lost, n * (double)req / total / 1e3);
	return 0;
}
