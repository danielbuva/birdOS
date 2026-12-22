// Lab only, LD_PRELOAD. Which GL call each GPU wait and submit happens in. Every 5 s a table to gl.txt; from 25 s three whole pictures to glpic.txt.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
typedef unsigned long W;
static W ns(int c) { struct timespec t; clock_gettime(c, &t); return t.tv_sec * 1000000000ul + t.tv_nsec; }
/* Integer arguments only: a float one would be lost. */
#define L(X) X(glReadPixels) X(glMapBufferRange) X(glUnmapBuffer) X(glFinish) X(glFlush) X(glFenceSync) X(glClientWaitSync) X(glWaitSync) X(glBufferData) X(glBufferSubData) X(glTexSubImage2D) X(glTexImage2D) X(glDrawArrays) X(glDrawElements) X(glDrawRangeElements) X(glDrawElementsBaseVertex) X(glDrawRangeElementsBaseVertex) X(glBlitFramebuffer) X(glCopyImageSubData) X(glCopyImageSubDataEXT) X(glCopyTexImage2D) X(glCopyTexSubImage2D) X(glCompileShader) X(glLinkProgram) X(glUseProgram) X(glBindFramebuffer) X(glFramebufferTexture2D) X(glInvalidateFramebuffer) X(glDiscardFramebufferEXT) X(glClear) X(glViewport) X(glScissor) X(glTexStorage2D) X(glGenerateMipmap) X(glMemoryBarrier) X(glTextureBarrier) X(glTextureBarrierNV) X(glBlendBarrier) X(glBindImageTexture) X(glDeleteTextures) X(glDeleteBuffers) X(glGetError) X(eglSwapBuffers) X(eglMakeCurrent) X(eglClientWaitSyncKHR)
enum {
#define X(n) I_##n,
L(X) I_other, N
#undef X
};
static const char *name[] = {
#define X(n) #n,
L(X) "outside-listed-calls"
#undef X
};
static W cnt[N], wall[N], cpu[N], mx[N], waits[N], waitns[N], subs[N], frag[N];
static __thread int cur = I_other;
static struct { W at, dur, cpu, a[7]; int id, tid; unsigned waits, subs; W waitns; } ev[40000]; static int nev; static volatile int rec;
static __thread W tw, tn, ts;
static void *real(const char *n) { static void *(*gp)(const char *); if (!gp) gp = dlsym(RTLD_NEXT, "eglGetProcAddress"); void *p = dlsym(RTLD_NEXT, n); return p ? p : gp ? gp(n) : 0; }
#define ADD(x, v) __atomic_fetch_add(&(x), v, __ATOMIC_RELAXED)
static void check(const W *);
static void done(int id, int old, W w, W u, W w0, W n0, W s0, const W *a) {
    W d = ns(1) - w, c = ns(3) - u; cur = old; ADD(cnt[id], 1); ADD(wall[id], d); ADD(cpu[id], c); if (d > mx[id]) mx[id] = d;
    if (rec) { int i = __atomic_fetch_add(&nev, 1, __ATOMIC_RELAXED); if (i < 40000) { ev[i].at = w; ev[i].dur = d; ev[i].cpu = c; memcpy(ev[i].a, a, sizeof ev[i].a); if (id == I_glReadPixels || id == I_glMapBufferRange) { static void (*gi)(unsigned, int *); if (!gi) gi = real("glGetIntegerv"); int v = 0; gi(0x88ED, &v); ev[i].a[6] = v; }  /* the bound pack buffer */ ev[i].id = id; ev[i].tid = syscall(SYS_gettid); ev[i].waits = tw - w0; ev[i].waitns = tn - n0; ev[i].subs = ts - s0; } }
    if (id == I_eglSwapBuffers && rec) rec--; }
#define X(n) W n(W a, W b, W c, W d, W e, W f, W g, W h, W i, W j, W k, W l, W m, W o, W p, W q) { static W (*r)(W, W, W, W, W, W, W, W, W, W, W, W, W, W, W, W); if (!r) r = real(#n); W A[7] = {a, b, c, d, e, f, g}; int old = cur; cur = I_##n; W w0 = tw, n0 = tn, s0 = ts, w = ns(1), u = ns(3); W v = r(a, b, c, d, e, f, g, h, i, j, k, l, m, o, p, q); done(I_##n, old, w, u, w0, n0, s0, A); if (I_##n == I_glReadPixels) { W K[7] = {a, b, c, d, e, f, g}; check(K); } return v; }
L(X)
#undef X
/* Picture check, on only with GLCHECK set: the same rectangle again through the CPU path, against the pack buffer. */
static void check(const W *a) { static int on = -1; if (on < 0) on = getenv("GLCHECK") != 0; if (!on) return;
    static void (*gi)(unsigned, int *), (*bb)(unsigned, unsigned), (*rp)(int, int, int, int, unsigned, unsigned, void *); static void *(*mb)(unsigned, long, long, unsigned); static unsigned char (*um)(unsigned);
    if (!gi) { gi = real("glGetIntegerv"); bb = real("glBindBuffer"); rp = real("glReadPixels"); mb = real("glMapBufferRange"); um = real("glUnmapBuffer"); }
    static unsigned long pics, bad, bytes, other, blank; static long first = -1, last = -1; int v = 0; gi(0x88ED, &v); if (!v) return;
    int px = (unsigned)a[4] == 0x1908 && (unsigned)a[5] == 0x1401 ? 4 : (unsigned)a[4] == 0x1903 && (unsigned)a[5] == 0x1401 ? 1 : 0; long n = (long)(int)a[2] * (int)a[3] * px;
    if (!px || a[6]) { other++; n = 0; }
    if (n) { static unsigned char *b; static long bn; if (n > bn) b = realloc(b, bn = n); memset(b, 0xa5, n); bb(0x88EB, 0); rp(a[0], a[1], a[2], a[3], a[4], a[5], b); bb(0x88EB, v);
        const unsigned char *m = mb(0x88EB, 0, n, 1); long d = 0; int flat = 1; if (!m) d = n; else for (long i = 0; i < n; i++) { if (m[i] != b[i]) { d++; if (first < 0) first = i; last = i; } if (b[i] != b[i % px]) flat = 0; } if (m && pics == 60) { FILE *q = fopen("/run/bird-lab/cmp-pbo", "w"); if (q) { fwrite(m, 1, n, q); fclose(q); } q = fopen("/run/bird-lab/cmp-cpu", "w"); if (q) { fwrite(b, 1, n, q); fclose(q); } } if (m) um(0x88EB);
        pics++; bytes += d; if (d) bad++; blank += flat; }
    if (!(pics % 25)) { FILE *f = fopen("/run/bird-lab/glcmp.txt", "w"); if (f) { fprintf(f, "pictures=%lu wrong_pictures=%lu wrong_bytes=%lu first=%ld last=%ld blank=%lu not_checked=%lu size=%dx%d px=%d\n", pics, bad, bytes, first, last, blank, other, (int)a[2], (int)a[3], px); fclose(f); } } }
void *eglGetProcAddress(const char *n) { static void *(*r)(const char *); if (!r) r = dlsym(RTLD_NEXT, "eglGetProcAddress"); void *p = r(n); if (!p) return p;
#define X(m) if (!strcmp(n, #m)) return (void *)m;
L(X)
#undef X
    return p; }
int ioctl(int fd, unsigned long rq, ...) { va_list v; va_start(v, rq); void *p = va_arg(v, void *); va_end(v); static int (*r)(int, unsigned long, ...); if (!r) r = dlsym(RTLD_NEXT, "ioctl");
    unsigned t = rq >> 8 & 255, nr = rq & 255; if (t != 'd' || (nr != 0x40 && nr != 0x41)) return r(fd, rq, p);
    if (nr == 0x40) { ADD(subs[cur], 1); if (((uint32_t *)p)[9] & 1) ADD(frag[cur], 1); ts++; return r(fd, rq, p); }  /* requirements: bit 0 is a fragment job */
    W w = ns(1); int x = r(fd, rq, p); w = ns(1) - w; ADD(waits[cur], 1); ADD(waitns[cur], w); tw++; tn += w; return x; }
static void *rep(void *x) { (void)x; int f = open("/run/bird-lab/gl.txt", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644); W t = ns(1); static char s[16384];
    for (int n = 1;; n++) { sleep(5); int k = 0; W q = ns(1); double d = (q - t) / 1e9; t = q;
        for (int i = 0; i < N; i++) { 
#define T(z) __atomic_exchange_n(&z[i], 0, __ATOMIC_RELAXED)
            W c = T(cnt), w = T(wall), u = T(cpu), m = T(mx), a = T(waits), b = T(waitns), e = T(subs), g = T(frag);
            if (c || a || e) k += snprintf(s + k, sizeof s - k, "%s n/s=%.1f wall=%.1f cpu=%.1f max=%.1f waitbo=%.1f/s %.1fms submits=%.1f/s frag=%.1f/s; ", name[i], c / d, w / d / 1e6, u / d / 1e6, m / 1e6, a / d, b / d / 1e6, e / d, g / d); }
        s[k++] = '\n'; if (write(f, s, k) < 0) {} 
        if (n == 5) rec = 4;
        if (n == 7) { rec = 0; FILE *o = fopen("/run/bird-lab/glpic.txt", "w"); if (o) { for (int i = 0; i < nev && i < 40000; i++) { fprintf(o, "%lu %d %s %.3f %.3f w%u:%.3f s%u", ev[i].at / 1000, ev[i].tid, name[ev[i].id], ev[i].dur / 1e6, ev[i].cpu / 1e6, ev[i].waits, ev[i].waitns / 1e6, ev[i].subs); for (int j = 0; j < 7; j++) fprintf(o, " %x", (unsigned)ev[i].a[j]); fputc('\n', o); } fclose(o); } } }
    return 0; }
__attribute__((constructor)) static void ini(void) { char b[64] = {0}; int f = open("/proc/self/comm", O_RDONLY); if (read(f, b, 63) < 0) {} close(f); if (strncmp(b, "retroarch", 9)) return; pthread_t p; pthread_create(&p, 0, rep, 0); }
