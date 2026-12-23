// Lab only, LD_PRELOAD (after run.so). Every graphics call, file read or allocation of the disc image that lasts 5 ms or more: time, thread, wall and CPU ms, to slow.txt.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
typedef unsigned long W;
static W ns(int c) { struct timespec t; clock_gettime(c, &t); return t.tv_sec * 1000000000ul + t.tv_nsec; }
static void out(const char *n, W w, W u, long x) { static int f = -1; W d = ns(1) - w; if (d < 5000000) return; if (f < 0) f = open("/run/bird-lab/slow.txt", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
    char s[200]; int k = snprintf(s, sizeof s, "%lu %ld %s %.1f cpu %.1f x %ld\n", w / 1000, syscall(SYS_gettid), n, d / 1e6, (ns(3) - u) / 1e6, x); if (write(f, s, k) < 0) {} }
#define L(X) X(glReadPixels) X(glFinish) X(glFlush) X(glClientWaitSync) X(glFenceSync) X(glBufferData) X(glBufferSubData) X(glMapBufferRange) X(glTexSubImage2D) X(glTexImage2D) X(glTexStorage2D) X(glGenerateMipmap) X(glDrawArrays) X(glDrawElements) X(glDrawRangeElements) X(glBlitFramebuffer) X(glCompileShader) X(glLinkProgram) X(glGetProgramiv) X(glGetShaderiv) X(glUseProgram) X(glClear) X(glDeleteTextures) X(glBindFramebuffer) X(eglSwapBuffers) X(eglMakeCurrent)
static void *real(const char *n) { static void *(*g)(const char *); if (!g) g = dlsym(RTLD_NEXT, "eglGetProcAddress"); void *p = dlsym(RTLD_NEXT, n); return p ? p : g ? g(n) : 0; }
#define X(n) W n(W a, W b, W c, W d, W e, W f, W g, W h, W i, W j) { static W (*r)(W, W, W, W, W, W, W, W, W, W); if (!r) r = real(#n); W w = ns(1), u = ns(3); W v = r(a, b, c, d, e, f, g, h, i, j); out(#n, w, u, d); return v; }
L(X)
#undef X
void *eglGetProcAddress(const char *n) { static void *(*r)(const char *); if (!r) r = dlsym(RTLD_NEXT, "eglGetProcAddress"); void *p = r(n); if (!p) return p;
#define X(m) if (!strcmp(n, #m)) return (void *)m;
    L(X)
#undef X
    return p; }
size_t fread(void *b, size_t s, size_t n, FILE *f) { static size_t (*r)(void *, size_t, size_t, FILE *); if (!r) r = dlsym(RTLD_NEXT, "fread"); W w = ns(1), u = ns(3); size_t v = r(b, s, n, f); out("fread", w, u, (long)(s * n)); return v; }
ssize_t pread64(int fd, void *b, size_t n, off_t o) { static ssize_t (*r)(int, void *, size_t, off_t); if (!r) r = dlsym(RTLD_NEXT, "pread64"); W w = ns(1), u = ns(3); ssize_t v = r(fd, b, n, o); out("pread", w, u, (long)n); return v; }
