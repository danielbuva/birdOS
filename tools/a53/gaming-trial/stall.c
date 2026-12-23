// Lab only. stall PID SECONDS > FILE: every 5 ms, for each thread of PID: "T us tid run_ns wait_ns state syscall..."; and "D us read_bytes ms_reading" when the card was read.
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
static unsigned long us(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000ul + t.tv_nsec / 1000; }
static struct { int id, st, sc, wc; } t[128]; static int n;
static int rd(int f, char *b, int z) { int k = f < 0 ? -1 : pread(f, b, z - 1, 0); if (k < 0) k = 0; while (k && b[k - 1] == '\n') k--; b[k] = 0; return k; }
int main(int c, char **v) { (void)c; char p[200], a[300], b[300], w[100], big[4096]; unsigned long end = us() + atoi(v[2]) * 1000000ul; int ds = open("/proc/diskstats", O_RDONLY); unsigned long last = 0; static char ob[1 << 20]; setvbuf(stdout, ob, _IOFBF, sizeof ob);
    for (int i = 0; us() < end; i++) { unsigned long now = us();
        if (i % 40 == 0) { snprintf(p, sizeof p, "/proc/%s/task", v[1]); DIR *d = opendir(p); if (!d) break; struct dirent *e; while ((e = readdir(d))) { int id = atoi(e->d_name), j; if (!id) continue; for (j = 0; j < n && t[j].id != id; j++) {} if (j < n || n == 128) continue; t[n].id = id;
#define O(m, f) snprintf(p, sizeof p, "/proc/%s/task/%d/" f, v[1], id); t[n].m = open(p, O_RDONLY)
            O(st, "schedstat"); O(sc, "syscall"); O(wc, "wchan"); n++; snprintf(p, sizeof p, "/proc/%s/task/%d/comm", v[1], id); int f = open(p, O_RDONLY); rd(f, a, sizeof a); close(f); printf("N %d %s\n", id, a); } closedir(d); }
        for (int j = 0; j < n; j++) if (rd(t[j].st, a, sizeof a)) { rd(t[j].sc, b, sizeof b); rd(t[j].wc, w, sizeof w); printf("T %lu %d %s | %s | %s\n", now, t[j].id, a, w, b); }
        if (rd(ds, big, sizeof big)) { char *q = strstr(big, "mmcblk"); unsigned long r = 0, m = 0, s = 0, x; if (q && sscanf(strchr(q, ' '), "%lu %lu %lu %lu", &r, &x, &s, &m) == 4 && s != last) { printf("D %lu %lu %lu %lu\n", now, r, s, m); last = s; } }
        unsigned long z = now + 5000, y = us(); if (y < z) usleep(z - y); }
    return 0; }
