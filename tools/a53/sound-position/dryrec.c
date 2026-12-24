/* On the unit: dryrec OUT SECONDS CPU NAME:TID...   Every 2 ms, SCHED_FIFO 90 on one CPU, reads only: the sound chip's queue, and for each thread its run time, its wait for a CPU, state, CPU and page faults.
 * Every 20 ms: interrupts, softirqs, disk, swap, clock. Kept in memory; 400 ms before and 200 ms after each time the chip ran dry go to OUT, at the end the distributions. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#define N 1024
#define T 6
#define SLOW 64
struct th { unsigned long long run, wait, n; char st; int cpu; long minf, majf; };
struct tick { double t, read, trig; long hw, appl, avail, delay; char state; struct th h[T]; };
struct slow { double t; char b[12000]; };
static struct tick ring[N]; static struct slow *slow;
static double now(void) { struct timespec a; clock_gettime(CLOCK_MONOTONIC, &a); return a.tv_sec + a.tv_nsec / 1e9; }
static int get(int f, char *b, int n) { int r = pread(f, b, n - 1, 0); if (r < 0) r = 0; b[r] = 0; return r; }
static double num(const char *b, const char *k) { const char *p = strstr(b, k); if (!p) return -1; p = strchr(p, ':'); return p ? atof(p + 1) : -1; }
int main(int c, char **v) {
    FILE *o = fopen(v[1], "a"); double end = now() + atof(v[2]), next, last = 0, breakat = 0, lasttrig = -1, lastappl_t = 0; int k = c - 4, fs[T], ft[T], si = 0, nb = 0; char b[16384], p[128]; long i = 0, lastappl = -1, low[64] = {0}, gap[64] = {0}, self[16] = {0}; long prevdelay = 1 << 30;
    int st = open("/proc/asound/card0/pcm0p/sub0/status", O_RDONLY), ex[5]; const char *en[5] = { "/proc/interrupts", "/proc/softirqs", "/proc/diskstats", "/proc/vmstat", "/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq" };
    for (int j = 0; j < 5; j++) ex[j] = open(en[j], O_RDONLY);
    for (int j = 0; j < k; j++) { int tid = atoi(strchr(v[4 + j], ':') + 1); snprintf(p, 128, "/proc/%d/schedstat", tid); fs[j] = open(p, O_RDONLY); snprintf(p, 128, "/proc/%d/stat", tid); ft[j] = open(p, O_RDONLY); }
    slow = calloc(SLOW, sizeof *slow); mlockall(MCL_CURRENT);
    cpu_set_t s; CPU_ZERO(&s); CPU_SET(atoi(v[3]), &s); sched_setaffinity(0, sizeof s, &s); struct sched_param sp = { .sched_priority = 90 }; if (sched_setscheduler(0, SCHED_FIFO, &sp)) { fprintf(o, "no FIFO\n"); }
    fprintf(o, "names"); for (int j = 0; j < k; j++) fprintf(o, " %s", v[4 + j]); fprintf(o, "\n"); next = now();
    while (next < end) {
        next += .002; struct timespec a = { (time_t)next, (long)((next - (time_t)next) * 1e9) }; clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &a, 0);
        struct tick *r = &ring[i++ % N]; memset(r, 0, sizeof *r); r->t = now(); int g = (int)((r->t - next) * 1000); self[g < 0 ? 0 : g > 15 ? 15 : g]++;
        get(st, b, sizeof b); r->state = !strncmp(b, "closed", 6) ? 'c' : (strstr(b, "state: ") ? strstr(b, "state: ")[7] : '?'); r->trig = num(b, "trigger_time"); r->hw = num(b, "hw_ptr"); r->appl = num(b, "appl_ptr"); r->avail = num(b, "avail "); r->delay = num(b, "delay");
        for (int j = 0; j < k; j++) { struct th *h = &r->h[j]; get(fs[j], b, 256); sscanf(b, "%llu %llu %llu", &h->run, &h->wait, &h->n); get(ft[j], b, 1024); char *q = strrchr(b, ')'); if (q) { h->st = q[2]; q += 4; for (int f = 4; *q; q++) { if (f == 10) { h->minf = atol(q); } if (f == 12) h->majf = atol(q); if (f == 39) { h->cpu = atoi(q); break; } q = strchr(q, ' '); if (!q) break; f++; } } }
        if (i % 10 == 0) { struct slow *w = &slow[si++ % SLOW]; w->t = now(); int n = 0; for (int j = 0; j < 5; j++) { n += get(ex[j], w->b + n, sizeof w->b - n - 40 > 5000 ? 5000 : sizeof w->b - n - 40); n += sprintf(w->b + n, "##\n"); } }
        r->read = now() - r->t;
        if (r->state == 'R') { if (r->appl != lastappl) { if (lastappl >= 0) { int m = (int)((r->t - lastappl_t) * 1000); gap[m > 63 ? 63 : m]++; int d = prevdelay / 32; low[d < 0 ? 0 : d > 63 ? 63 : d]++; } lastappl = r->appl; lastappl_t = r->t; } prevdelay = r->delay; }
        else { lastappl = -1; }
        if ((r->state == 'X' || (lasttrig > 0 && r->trig > 0 && r->trig != lasttrig)) && !breakat && r->t - last > .3) { breakat = r->t; }
        if (r->trig > 0) lasttrig = r->trig;
        if (breakat && r->t > breakat + .2) {
            fprintf(o, "BREAK %d at %.4f\n", ++nb, breakat); for (long x = i - 300 < 0 ? 0 : i - 300; x < i; x++) { struct tick *y = &ring[x % N]; fprintf(o, "T %.4f %.2f %c %ld %ld %ld %ld %.6f", (y->t - breakat) * 1000, y->read * 1000, y->state, y->hw, y->appl, y->avail, y->delay, y->trig); for (int j = 0; j < k; j++) { struct th *h = &y->h[j]; fprintf(o, " | %c %d %llu %llu %llu %ld %ld", h->st, h->cpu, h->run / 1000, h->wait / 1000, h->n, h->minf, h->majf); } fprintf(o, "\n"); }
            for (int x = si - 32 < 0 ? 0 : si - 32; x < si; x++) fprintf(o, "S %.1f\n%s\n", (slow[x % SLOW].t - breakat) * 1000, slow[x % SLOW].b);
            fflush(o); last = now(); breakat = 0; next = now(); lastappl = -1;
        }
    }
    fprintf(o, "END breaks %d ticks %ld\nlow (delay before a refill, 32 frames each)", nb, i); for (int j = 0; j < 64; j++) fprintf(o, " %ld", low[j]); fprintf(o, "\ngap (ms between refills)"); for (int j = 0; j < 64; j++) fprintf(o, " %ld", gap[j]); fprintf(o, "\nreader late (ms)"); for (int j = 0; j < 16; j++) fprintf(o, " %ld", self[j]); fprintf(o, "\n"); return 0;
}
