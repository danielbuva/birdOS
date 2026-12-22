// Lab only, LD_PRELOAD with the proof build of the N64 core. Reads every finished picture back before RetroArch shows it, and compares the ones the core calls a repeat with the picture before.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static int mark = -1; static unsigned long marks, calls, swaps, rep, rep_same, neu, neu_same, maxdiff, both;
void bird_mark(int r) { mark = r; calls++; marks += r; }
static void *sym(const char *n) { static void *(*g)(const char *); void *p = dlsym(RTLD_DEFAULT, n); if (!g) g = dlsym(RTLD_NEXT, "eglGetProcAddress"); return p ? p : g(n); }
static void look(void) {
    static void (*gi)(unsigned, int *), (*bb)(unsigned, unsigned), (*bf)(unsigned, unsigned), (*ps)(unsigned, int), (*rp)(int, int, int, int, unsigned, unsigned, void *);
    static unsigned char *a, *b; if (!gi) { gi = sym("glGetIntegerv"); bb = sym("glBindBuffer"); bf = sym("glBindFramebuffer"); ps = sym("glPixelStorei"); rp = sym("glReadPixels"); a = calloc(720 * 480, 4); b = calloc(720 * 480, 4); }
    int pbo, fb, al, rl; gi(0x88ED, &pbo); gi(0x8CAA, &fb); gi(0x0D05, &al); gi(0x0D02, &rl); bb(0x88EB, 0); bf(0x8CA8, 0); ps(0x0D05, 1); ps(0x0D02, 0);
    rp(0, 0, 720, 480, 0x1908, 0x1401, a); bb(0x88EB, pbo); bf(0x8CA8, fb); ps(0x0D05, al); ps(0x0D02, rl);
    unsigned long d = 0; unsigned m = 0; for (long i = 0; i < 720 * 480 * 4; i++) if (a[i] != b[i]) { unsigned x = abs(a[i] - b[i]); d++; if (x > m) m = x; }
    swaps++; if (mark == 1) { rep++; if (!d) rep_same++; else { if (d > maxdiff) maxdiff = d; FILE *f = fopen("/run/bird-lab/proof-bad.txt", "a"); if (f) { fprintf(f, "swap %lu bytes %lu largest %u\n", swaps, d, m); fclose(f); } if (swaps < 100) { char n[80]; for (int i = 0; i < 2; i++) { snprintf(n, sizeof n, "/run/bird-lab/bad-%lu-%d", swaps, i); f = fopen(n, "w"); if (f) { fwrite(i ? a : b, 4, 720 * 480, f); fclose(f); } } } } } else if (mark == 0) { neu++; if (!d) neu_same++; }
    mark = -1; unsigned char *t = a; a = b; b = t;
    if (!(swaps % 20)) { FILE *f = fopen("/run/bird-lab/proof.txt", "w"); if (f) { fprintf(f, "{\"swaps\": %lu, \"core_pictures\": %lu, \"called_repeat\": %lu, \"repeat_identical\": %lu, \"most_bytes\": %lu, \"called_new\": %lu, \"new_but_identical\": %lu}\n", swaps, calls, rep, rep_same, maxdiff, neu, neu_same); fclose(f); } } }
unsigned eglSwapBuffers(void *d, void *s) { static unsigned (*r)(void *, void *); if (!r) r = dlsym(RTLD_NEXT, "eglSwapBuffers"); look(); return r(d, s); }
