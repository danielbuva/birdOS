/*
 * Per-request latency of O_DIRECT sequential reads, to find card stalls.
 * usage: sdlat DEV OFFSET SPAN REQ TOTAL_MIB [IDLE_MS_EVERY_64MIB]
 * Loops over SPAN until TOTAL_MIB is read. Prints each request slower than
 * 4x the median of the first 64 (at least 30 ms): time, MiB read so far,
 * offset, ms. Last line is a summary. Read-only.
 */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

static double now(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static int cmp(const void *a, const void *b)
{
	double d = *(double *)a - *(double *)b;

	return d < 0 ? -1 : d > 0;
}

int main(int c, char **v)
{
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
