// Lab only, LD_PRELOAD in RetroArch (mode: `echo start-marks.so > mode`), one start apart from the timed ones. Where a start's time goes:
// steps.txt, "CLOCK_MONOTONIC ms, what". Files opened, libraries loaded, the core's own calls, reads of the game file (GAME=its ending) and the first picture.
// Mac: clang --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -fPIC -shared -nostdlib -fuse-ld=lld start-marks.c -o start-marks.so   (no headers needed)
typedef unsigned long U; typedef long L; typedef __builtin_va_list V;
#define NEXT ((void *)-1L)
extern void *dlvsym(void *, const char *, const char *); extern int clock_gettime(int, L *), snprintf(char *, U, const char *, ...), strcmp(const char *, const char *), strncmp(const char *, const char *, U), fileno(void *);
extern U strlen(const char *); extern char *getenv(const char *); extern L write(int, const void *, U);
static void *(*S)(void *, const char *); static int out = -1, gfd = -1, runs, swaps; static L bytes, calls;
static double ms(void) { L t[2]; clock_gettime(1, t); return t[0]*1e3+t[1]/1e6; }
static void *real(const char *n) { if (!S) S = dlvsym(NEXT, "dlsym", "GLIBC_2.17"); return S(NEXT, n); }
static void say(const char *w, const char *x, L v) { char b[400]; if (out < 0) return; int n = snprintf(b, sizeof b, "%.1f %s %s %ld\n", ms(), w, x ? x : "", v); if (n > 399) n = 399; if (write(out, b, n) < 0) {} }
static int game(const char *p) { const char *g = getenv("GAME"); if (!g || !p) return 0; U a = strlen(p), b = strlen(g); return a >= b && !strcmp(p+a-b, g); }
static void opened(const char *p, int fd) { if (out < 0 || !p || fd < 0) return; if (game(p)) gfd = fd; if (strncmp(p, "/proc", 5) && strncmp(p, "/sys", 4) && strncmp(p, "/dev/input", 10)) say(game(p) ? "GAME-OPEN" : "open", p, fd); }
static void got(int fd, L n) { if (out < 0 || fd != gfd || fd < 0) return; if (!calls++) say("GAME-FIRST-READ", 0, n); if (n > 0) bytes += n; }
#define P __attribute__((visibility("default")))
P int open(const char *p, int f, ...) { static int (*r)(const char *, int, ...); if (!r) r = real("open"); V v; __builtin_va_start(v, f); int m = __builtin_va_arg(v, int), d = r(p, f, m); opened(p, d); return d; }
P int open64(const char *p, int f, ...) { static int (*r)(const char *, int, ...); if (!r) r = real("open64"); V v; __builtin_va_start(v, f); int m = __builtin_va_arg(v, int), d = r(p, f, m); opened(p, d); return d; }
P void *fopen(const char *p, const char *m) { static void *(*r)(const char *, const char *); if (!r) r = real("fopen"); void *f = r(p, m); if (f) opened(p, fileno(f)); return f; }
P void *fopen64(const char *p, const char *m) { static void *(*r)(const char *, const char *); if (!r) r = real("fopen64"); void *f = r(p, m); if (f) opened(p, fileno(f)); return f; }
P int close(int fd) { static int (*r)(int); if (!r) r = real("close"); if (fd == gfd && fd >= 0) { say("GAME-CLOSE", "bytes", bytes); gfd = -1; } return r(fd); }
P int fclose(void *f) { static int (*r)(void *); if (!r) r = real("fclose"); if (fileno(f) == gfd && gfd >= 0) { say("GAME-CLOSE", "bytes", bytes); gfd = -1; } return r(f); }
P L read(int fd, void *b, U n) { static L (*r)(int, void *, U); if (!r) r = real("read"); L v = r(fd, b, n); got(fd, v); return v; }
P L pread64(int fd, void *b, U n, L o) { static L (*r)(int, void *, U, L); if (!r) r = real("pread64"); L v = r(fd, b, n, o); got(fd, v); return v; }
P U fread(void *b, U s, U n, void *f) { static U (*r)(void *, U, U, void *); if (!r) r = real("fread"); U v = r(b, s, n, f); if (gfd >= 0) got(fileno(f), (L)(v*s)); return v; }
P void *mmap(void *a, U n, int p, int f, int fd, L o) { static void *(*r)(void *, U, int, int, int, L); if (!r) r = real("mmap"); if (fd >= 0 && fd == gfd) say("GAME-MMAP", 0, (L)n); return r(a, n, p, f, fd, o); }
P void *dlopen(const char *p, int f) { static void *(*r)(const char *, int); if (!r) r = real("dlopen"); say("load", p, 0); void *h = r(p, f); say("loaded", p, 0); return h; }
static char (*lg)(const void *); static void (*in)(void), (*run)(void);
static char LG(const void *g) { say("CORE load_game", 0, 0); char v = lg(g); say("CORE load_game returned", 0, v); return v; }
static void IN(void) { say("CORE init", 0, 0); in(); say("CORE init returned", 0, 0); }
static void RUN(void) { int n = runs++; if (n < 3) say("CORE run", 0, n); run(); if (n < 3) say("CORE run returned", 0, n); }
P void *dlsym(void *h, const char *n) { if (!S) S = dlvsym(NEXT, "dlsym", "GLIBC_2.17"); void *p = S(h, n); if (out < 0 || !p || h == NEXT) return p;
    if (!strcmp(n, "retro_load_game")) { lg = p; return LG; } if (!strcmp(n, "retro_init")) { in = p; return IN; } if (!strcmp(n, "retro_run")) { run = p; return RUN; } return p; }
P unsigned eglSwapBuffers(void *d, void *s) { static unsigned (*r)(void *, void *); if (!r) r = real("eglSwapBuffers"); int n = swaps++; unsigned v = r(d, s); if (n < 8) say("swap", 0, n); return v; }
P int snd_pcm_start(void *h) { static int (*r)(void *); if (!r) r = real("snd_pcm_start"); say("sound start", 0, 0); return r(h); }
__attribute__((constructor)) static void ini(void) { char b[32] = {0}; static int (*o)(const char *, int, ...); o = real("open"); int f = o("/proc/self/comm", 0); static L (*r)(int, void *, U); r = real("read"); if (r(f, b, 31) < 0) {} if (strncmp(b, "retroarch", 9)) return;
    out = o("/run/bird-lab/steps.txt", 02101, 0644); say("program starts (libraries bound)", 0, 0); }
