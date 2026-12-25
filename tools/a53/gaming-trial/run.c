// Lab only, LD_PRELOAD. Game speed: core runs, pictures and sound samples made per second (speed.txt, one line every 2 s).
// Totals so far are in the mapped file clock (samples, runs, pictures, repeats, first sample rate, rate now): samples / rate is the game's own time.
// With RUNTRACE set, from 14 s a 1.5 s timeline of runs, swaps, commits and blocking waits goes to runs.txt.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
typedef unsigned long W;
static W ns(int c) { struct timespec t; clock_gettime(c, &t); return t.tv_sec * 1000000000ul + t.tv_nsec; }
static void *(*sym)(void *, const char *);
static void *(*S(void))(void *, const char *) { if (!sym) sym = (void *(*)(void *, const char *))dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.17"); return sym; }
static struct { W at, dur, cpu, x; const char *n; int tid; } ev[20000]; static int nev; static volatile int rec;
static void add(const char *n, W w, W u, W x) { if (!rec) return; int i = __atomic_fetch_add(&nev, 1, __ATOMIC_RELAXED); if (i < 20000) { ev[i].at = w; ev[i].dur = ns(1) - w; ev[i].cpu = ns(3) - u; ev[i].x = x; ev[i].n = n; ev[i].tid = syscall(SYS_gettid); } }
static volatile W runs, pics, dupes, samples, runns, runcpu, swaps, swapns, audns, commits;
static volatile W *ck; static double rate, made; /* made: samples at the first rate, so the game's clock goes on when a core changes its rate */
static void count(long n) { samples += n; made += ck && rate > 0 ? n * (double)ck[4] / rate : n; }
static void tell(void) { if (ck) { ck[0] = (W)made; ck[5] = (W)rate; ck[1] = runs; ck[2] = pics; ck[3] = dupes; } }
static void (*rrun)(void), (*s1)(int16_t, int16_t); static size_t (*sb)(const int16_t *, size_t); static void (*vr)(const void *, unsigned, unsigned, size_t);
/* The sound's evenness, to aud.txt: B time frames (core to RetroArch), W time frames left-in-the-card zeros-at-the-end (RetroArch to ALSA). */
static struct { W at; long n, left, zero; char k; } au[400000]; static volatile int nau;
static void ad(char k, long n, long left, long zero) { int i = __atomic_fetch_add(&nau, 1, __ATOMIC_RELAXED); if (i < 400000) { au[i].at = ns(1); au[i].n = n; au[i].left = left; au[i].zero = zero; __atomic_store_n(&au[i].k, k, __ATOMIC_RELEASE); } }
long snd_pcm_writei(void *p, const void *d, unsigned long n) { static long (*r)(void *, const void *, unsigned long), (*b)(void *, long); static int (*dl)(void *, long *);
    if (!r) { dl = S()(RTLD_NEXT, "snd_pcm_delay"); b = S()(RTLD_NEXT, "snd_pcm_frames_to_bytes"); r = S()(RTLD_NEXT, "snd_pcm_writei"); }
    long f = b(p, 1), z = 0, left = -1; const char *c = d; for (; z < (long)n; z++) { long i = 0; while (i < f && !c[(n - 1 - z) * f + i]) i++; if (i < f) break; }
    dl(p, &left); long v = r(p, d, n); ad('W', v, left, z); return v; }
static void run(void) { W w = ns(1), u = ns(3), s = samples; rrun(); runs++; runns += ns(1) - w; runcpu += ns(3) - u; tell(); ad('R', samples - s, 0, 0); add("run", w, u, samples - s); }
/* SNDREC=FILE, which must not exist yet: all the core hands over, in blocks of time (ns), pairs, rate, then the pairs. The game's own sound, whatever the speed. */
static volatile int keep = -1; static uint64_t half[2 + 256]; static unsigned halves;
static void put(const int16_t *d, size_t n) { if (keep < 0) return; uint64_t h[2] = {ns(1), n | (uint64_t)rate << 32}; if (write(keep, h, 16) < 0 || write(keep, d, n * 4) < 0) keep = -1; }
static void one(int16_t l, int16_t r) { if (keep >= 0) { int16_t *h = (int16_t *)(half + 2); h[halves * 2] = l; h[halves * 2 + 1] = r; if (++halves == 512) { put(h, 512); halves = 0; } } count(1); s1(l, r); }
static size_t batch(const int16_t *d, size_t n) { W w = ns(1), u = ns(3); put(d, n); size_t v = sb(d, n); ad('B', n, 0, 0); count(n); tell(); audns += ns(1) - w; add(" audio", w, u, n); return v; }
static void video(const void *d, unsigned a, unsigned b, size_t p) { W w = ns(1), u = ns(3); if (d) pics++; else dupes++; vr(d, a, b, p); add(d ? " picture" : " repeat", w, u, a << 16 | b); }
static void (*gav)(void *); static void av(void *p) { gav(p); double d; memcpy(&d, (char *)p + 32, 8); if (d > 0) rate = d; if (ck && !ck[4]) ck[4] = (W)d; }   /* geometry is 20 bytes, then fps and sample rate as doubles */
static _Bool (*en)(unsigned, void *); static void (*sete)(void *);
static _Bool env(unsigned c, void *p) { if (c == 32 && p) { double d; memcpy(&d, (char *)p + 32, 8); if (d > 0) { rate = d; ad('A', (long)d, 0, 0); } } return en(c, p); }   /* SET_SYSTEM_AV_INFO: a new rate */
static void hse(void *f) { en = f; sete((void *)env); }
static void (*set1)(void *), (*setb)(void *), (*setv)(void *);
static void hs1(void *f) { s1 = f; set1((void *)one); }
static void hsb(void *f) { sb = f; setb((void *)batch); }
static void hsv(void *f) { vr = f; setv((void *)video); }
__attribute__((visibility("default"))) void *dlsym(void *h, const char *n) {
    if (n[0] == 'r' && !strncmp(n, "retro_", 6)) { void *p = S()(h, n); if (!p) return p;
        if (!strcmp(n, "retro_run")) { rrun = p; return (void *)run; }
        if (!strcmp(n, "retro_get_system_av_info")) { gav = p; return (void *)av; }
        if (!strcmp(n, "retro_set_environment")) { sete = p; return (void *)hse; }
        if (!strcmp(n, "retro_set_audio_sample")) { set1 = p; return (void *)hs1; }
        if (!strcmp(n, "retro_set_audio_sample_batch")) { setb = p; return (void *)hsb; }
        if (!strcmp(n, "retro_set_video_refresh")) { setv = p; return (void *)hsv; }
        return p; }
    S(); return sym(h, n); }
unsigned eglSwapBuffers(void *d, void *s) { static unsigned (*r)(void *, void *); if (!r) r = S()(RTLD_NEXT, "eglSwapBuffers"); W w = ns(1), u = ns(3); unsigned v = r(d, s); swaps++; swapns += ns(1) - w; add(" swap", w, u, 0); return v; }
int ioctl(int fd, unsigned long rq, ...) { va_list v; va_start(v, rq); void *p = va_arg(v, void *); va_end(v); static int (*r)(int, unsigned long, ...); if (!r) r = S()(RTLD_NEXT, "ioctl");
    unsigned t = rq >> 8 & 255, n = rq & 255; if (t != 'd') return r(fd, rq, p);
    W w = ns(1), u = ns(3); W x = n == 0xB0 ? ((uint32_t *)p)[1] : 0; int q = r(fd, rq, p);
    if (n == 0xB0 || n == 0xBC) { commits++; add("   flip", w, u, x); } else if (n == 0xC3 || n == 0xCA) add("   fence wait", w, u, 0); else if (n == 0x41) add("   buffer wait", w, u, 0); else if (n == 0x40) add("   gpu job", w, u, ((uint32_t *)p)[9] & 1);
    return q; }
/* How many refreshes each picture stayed: the counter in the page flip events. */
static volatile W stay[8];
ssize_t read(int fd, void *b, size_t n) { static ssize_t (*r)(int, void *, size_t); if (!r) r = S()(RTLD_NEXT, "read"); ssize_t v = r(fd, b, n); static uint32_t last;
    if (n == 1024 || n == 4096) for (ssize_t i = 0; i + 32 <= v;) { uint32_t *e = (uint32_t *)((char *)b + i); if (e[0] != 2 || e[1] != 32) break; uint32_t k = e[6] - last; last = e[6]; stay[k < 7 ? k : 7]++; add("   shown", ns(1), ns(3), e[4] * 1000000ul + e[5]); i += 32; }
    return v; }
int poll(struct pollfd *f, nfds_t n, int ms) { static int (*r)(struct pollfd *, nfds_t, int); if (!r) r = S()(RTLD_NEXT, "poll"); W w = ns(1), u = ns(3); int q = r(f, n, ms); if (rec && ns(1) - w > 100000) add("   poll", w, u, n); return q; }
static void *rep(void *x) { (void)x; int f = open("/run/bird-lab/speed.txt", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644), tr = getenv("RUNTRACE") != 0; char s[600]; int g = open("/run/bird-lab/aud.txt", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644), done = 0; W t = ns(1), o[10] = {0}, z[8] = {0};
    for (int i = 1;; i++) { sleep(2); W q = ns(1), c[10] = {runs, pics, dupes, samples, swaps, commits, runns, runcpu, swapns, audns}; double d = (q - t) / 1e9; t = q;
        int k = snprintf(s, sizeof s, "%lu runs/s %.2f pictures/s %.2f repeats/s %.2f samples/s %.0f swaps/s %.2f flips/s %.2f run_ms/s %.1f run_cpu %.1f swap %.1f audio %.1f stay %lu %lu %lu %lu %lu %lu %lu\n", q / 1000000, (c[0]-o[0])/d, (c[1]-o[1])/d, (c[2]-o[2])/d, (c[3]-o[3])/d, (c[4]-o[4])/d, (c[5]-o[5])/d, (c[6]-o[6])/d/1e6, (c[7]-o[7])/d/1e6, (c[8]-o[8])/d/1e6, (c[9]-o[9])/d/1e6, stay[1]-z[1], stay[2]-z[2], stay[3]-z[3], stay[4]-z[4], stay[5]-z[5], stay[6]-z[6], stay[7]-z[7]); for (int j = 0; j < 8; j++) z[j] = stay[j];
        memcpy(o, c, sizeof c); if (write(f, s, k) < 0) {}
        for (; done < nau && done < 400000 && __atomic_load_n(&au[done].k, __ATOMIC_ACQUIRE); done++) dprintf(g, "%c %lu %ld %ld %ld\n", au[done].k, au[done].at / 1000, au[done].n, au[done].left, au[done].zero);
        if (tr && i == 7) { rec = 1; usleep(1500000); rec = 0; usleep(200000); FILE *h = fopen("/run/bird-lab/runs.txt", "w"); if (h) { int m = nev < 20000 ? nev : 20000; for (int j = 0; j < m; j++) fprintf(h, "%lu %d %s|%.3f %.3f %lx\n", ev[j].at / 1000, ev[j].tid, ev[j].n, ev[j].dur / 1e6, ev[j].cpu / 1e6, ev[j].x); fclose(h); } } }
    return 0; }
__attribute__((constructor)) static void ini(void) { char b[64] = {0}; int f = open("/proc/self/comm", O_RDONLY); if (read(f, b, 63) < 0) {} close(f); if (strncmp(b, "retroarch", 9)) return; char *k = getenv("SNDREC"); if (k) keep = open(k, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644); f = open("/run/bird-lab/clock", O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0644); if (f >= 0 && !ftruncate(f, 64)) { ck = mmap(0, 64, PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); if (ck == MAP_FAILED) ck = 0; } pthread_t p; pthread_create(&p, 0, rep, 0); }
