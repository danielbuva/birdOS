// Lab only. sched PID SECONDS > FILE (STAY=1: to the end, also when PID is gone): every context switch on every core from perf events (this kernel has neither ftrace nor schedstats),
// a sample of what runs each ms, and every 5 ms the system call each thread of PID sits in.
// "S ns cpu tid in|out|preempt"  "P ns cpu tid ip"  "N tid name"  "M map line"  "W us tid syscall..."  "D us sectors ms"  "L lost". Time is CLOCK_MONOTONIC.
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <linux/perf_event.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
typedef unsigned long long U;
static U ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ull + t.tv_nsec; }
#define PG 256
static struct perf_event_mmap_page *mp[8]; static int k;
static void add(int cpu, int kind) { struct perf_event_attr a = {.size = sizeof a, .type = PERF_TYPE_SOFTWARE, .config = kind ? PERF_COUNT_SW_CPU_CLOCK : PERF_COUNT_SW_DUMMY, .sample_type = PERF_SAMPLE_TID | PERF_SAMPLE_TIME | PERF_SAMPLE_CPU | (kind ? PERF_SAMPLE_IP : 0), .sample_id_all = 1, .use_clockid = 1, .clockid = CLOCK_MONOTONIC};
    if (kind) a.sample_period = 1000000; else a.context_switch = 1;
    int f = syscall(SYS_perf_event_open, &a, -1, cpu, -1, PERF_FLAG_FD_CLOEXEC); if (f < 0) { perror("perf_event_open"); exit(1); }
    mp[k] = mmap(0, (PG + 1) * 4096, PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); if (mp[k] == MAP_FAILED) { perror("mmap"); exit(1); } k++; }
static void drain(void) { for (int i = 0; i < k; i++) { U h = __atomic_load_n(&mp[i]->data_head, __ATOMIC_ACQUIRE), t = mp[i]->data_tail; unsigned char *d = (unsigned char *)mp[i] + 4096, r[512]; U z = PG * 4096ull;
        while (t < h) { struct perf_event_header e; for (unsigned j = 0; j < sizeof e; j++) ((unsigned char *)&e)[j] = d[(t + j) % z]; if (e.size < 8 || e.size > sizeof r) break; for (unsigned j = 0; j < e.size; j++) r[j] = d[(t + j) % z]; t += e.size;
            if (e.type == PERF_RECORD_SAMPLE) { U ip, tm; unsigned id[2], c; memcpy(&ip, r + 8, 8); memcpy(id, r + 16, 8); memcpy(&tm, r + 24, 8); memcpy(&c, r + 32, 4); printf("P %llu %u %u %llx\n", tm, c, id[1], ip); }
            else if (e.type == PERF_RECORD_SWITCH_CPU_WIDE) { unsigned id[2], c; U tm; memcpy(id, r + e.size - 24, 8); memcpy(&tm, r + e.size - 16, 8); memcpy(&c, r + e.size - 8, 4); if (id[1]) printf("S %llu %u %u %s\n", tm, c, id[1], !(e.misc & PERF_RECORD_MISC_SWITCH_OUT) ? "in" : e.misc & (1 << 14) ? "preempt" : "out"); }
            else if (e.type == PERF_RECORD_LOST) printf("L lost\n"); }
        __atomic_store_n(&mp[i]->data_tail, t, __ATOMIC_RELEASE); } }
static int rd(int f, char *b, int z) { int n = f < 0 ? -1 : pread(f, b, z - 1, 0); if (n < 0) n = 0; while (n && b[n - 1] == '\n') n--; b[n] = 0; return n; }
int main(int c, char **v) { if (c < 3) return 2; char p[128], b[256], big[8192]; static char ob[1 << 20]; setvbuf(stdout, ob, _IOFBF, sizeof ob); int t[128], f[128], n = 0, ds = open("/proc/diskstats", O_RDONLY); U end = ns() + atoi(v[2]) * 1000000000ull; unsigned long last = 0;
    for (int i = 0; i < 4; i++) { add(i, 0); add(i, 1); }
    for (int i = 0; ns() < end; i++) { U now = ns(); drain();
        if (i % 40 == 0) { snprintf(p, sizeof p, "/proc/%s/task", v[1]); DIR *d = opendir(p); if (!d && !getenv("STAY")) break; struct dirent *e; while (d && (e = readdir(d))) { int id = atoi(e->d_name), j = 0; while (j < n && t[j] != id) j++; if (!id || j < n || n == 128) continue; t[n] = id; snprintf(p, sizeof p, "/proc/%s/task/%d/syscall", v[1], id); f[n++] = open(p, O_RDONLY | O_CLOEXEC); snprintf(p, sizeof p, "/proc/%s/task/%d/comm", v[1], id); int q = open(p, O_RDONLY); rd(q, b, sizeof b); close(q); printf("N %d %s\n", id, b); } if (d) closedir(d); }
        for (int j = 0; j < n; j++) if (rd(f[j], b, sizeof b) && strncmp(b, "running", 7)) printf("W %llu %d %s\n", now / 1000, t[j], b);
        if (rd(ds, big, sizeof big)) { char *q = strstr(big, "mmcblk"); unsigned long r, m, s, x; if (q && sscanf(strchr(q, ' '), "%lu %lu %lu %lu", &r, &x, &s, &m) == 4 && s != last) { printf("D %llu %lu %lu\n", now / 1000, s, m); last = s; } }
        U y = ns(); if (y < now + 5000000) usleep((now + 5000000 - y) / 1000); }
    drain(); snprintf(p, sizeof p, "/proc/%s/maps", v[1]); FILE *m = fopen(p, "r"); while (m && fgets(big, sizeof big, m)) if (strstr(big, " r-x")) printf("M %s", big); return 0; }
