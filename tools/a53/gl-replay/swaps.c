/* SPDX-License-Identifier: GPL-2.0-or-later
 * swaps.c: libEGL.so.1 between an emulator and Mesa's own, to compare two graphics drivers in real games. Lab only.
 * Laid over /usr/lib/libEGL.so.1.0.0 by games.py, which keeps Mesa's file as SWAPS_REAL. In an emulator it notes when each picture was
 * handed over and the processor time of the whole program until then, and reads the picture itself at every LOOK-th one: its sum
 * goes into the log, the picture into a file. Every other program only passes through.
 *    aarch64-linux-gnu-gcc -O2 -shared -fPIC -Wl,-soname,libEGL.so.1 swaps.c -ldl -o swaps.so */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#ifndef TOO
#define TOO "swaps-"   /* its own test */
#endif
#ifndef DIR
#define DIR "/run/bird-lab/games23/"
#endif
enum { LOOK = 300, MOST = 40000 };

#define NAMES(X) X(MesaGLInteropEGLExportObject) X(MesaGLInteropEGLFlushObjects) X(MesaGLInteropEGLQueryDeviceInfo) X(eglBindAPI) \
    X(eglBindTexImage) X(eglChooseConfig) X(eglClientWaitSync) X(eglCopyBuffers) X(eglCreateContext) X(eglCreateImage) \
    X(eglCreatePbufferFromClientBuffer) X(eglCreatePbufferSurface) X(eglCreatePixmapSurface) X(eglCreatePlatformPixmapSurface) \
    X(eglCreatePlatformWindowSurface) X(eglCreateSync) X(eglCreateWindowSurface) X(eglDestroyContext) X(eglDestroyImage) \
    X(eglDestroySurface) X(eglDestroySync) X(eglGetConfigAttrib) X(eglGetConfigs) X(eglGetCurrentContext) X(eglGetCurrentDisplay) \
    X(eglGetCurrentSurface) X(eglGetDisplay) X(eglGetError) X(eglGetPlatformDisplay) X(eglGetSyncAttrib) X(eglInitialize) \
    X(eglMakeCurrent) X(eglQueryAPI) X(eglQueryContext) X(eglQueryString) X(eglQuerySurface) X(eglReleaseTexImage) X(eglReleaseThread) \
    X(eglSurfaceAttrib) X(eglSwapInterval) X(eglTerminate) X(eglWaitClient) X(eglWaitGL) X(eglWaitNative) X(eglWaitSync)
#define PASS(n) __attribute__((visibility("hidden"))) void *real_##n; \
    __asm__(".text\n.globl " #n "\n.type " #n ",%function\n" #n ":\n bti c\n adrp x16,real_" #n "\n ldr x16,[x16,:lo12:real_" #n "]\n br x16\n.size " #n ",.-" #n "\n");
NAMES(PASS)

static unsigned (*swap)(void *, void *), (*swap_damage)(void *, void *, const int *, int);
static void *(*address)(const char *), *(*surface)(int);
static unsigned (*query)(void *, void *, int, int *);
static struct { uint64_t count; struct { uint64_t when, busy; uint32_t sum, plain; } at[MOST]; } *note;

static uint64_t clock_of(clockid_t c) { struct timespec t; clock_gettime(c, &t); return t.tv_sec * 1000000000ull + t.tv_nsec; }

__attribute__((constructor)) static void start(void)
{
    void *real = dlopen(DIR "real-egl.so", RTLD_NOW | RTLD_LOCAL);
    if (!real) { fprintf(stderr, "swaps: %s\n", dlerror()); _exit(97); }
#define FIND(n) real_##n = dlsym(real, #n);
    NAMES(FIND)
    swap = dlsym(real, "eglSwapBuffers");
    address = dlsym(real, "eglGetProcAddress");
    swap_damage = (void *)address("eglSwapBuffersWithDamageKHR");
    surface = dlsym(real, "eglGetCurrentSurface");
    query = dlsym(real, "eglQuerySurface");
    char name[64] = "";
    int f = open("/proc/self/comm", O_RDONLY);
    if (f >= 0) { if (read(f, name, 63) < 0) name[0] = 0; close(f); }
    if (strncasecmp(name, "retroarch", 9) && strncasecmp(name, "ppsspp", 6) && strncmp(name, TOO, strlen(TOO))) return;
    f = open(DIR "swaps.log", O_RDWR);   /* games.py makes it, whole and empty */
    if (f < 0) return;
    note = mmap(NULL, sizeof *note, PROT_READ | PROT_WRITE, MAP_SHARED, f, 0);
    if (note == MAP_FAILED) note = NULL;
    close(f);
}

/* The picture as it will be shown, and the program's own GL state back as it was. */
static void look(void *display, uint64_t n)
{
    static void (*get)(unsigned, int *), (*bind)(unsigned, unsigned), (*bind_buffer)(unsigned, unsigned), (*store)(unsigned, int), (*from)(unsigned),
        (*read_pixels)(int, int, int, int, unsigned, unsigned, void *);
    static const unsigned STORE[] = {0x0D05, 0x0D02, 0x0D03, 0x0D04};   /* alignment, row length, rows and pixels left out */
    int w = 0, h = 0, fbo, pbo, was[4], side;
    void *s = surface(0x3059);
    if (!get) {
        get = address("glGetIntegerv"); bind = address("glBindFramebuffer"); bind_buffer = address("glBindBuffer");
        store = address("glPixelStorei"); from = address("glReadBuffer"); read_pixels = address("glReadPixels");
    }
    if (!s || !query(display, s, 0x3057, &w) || !query(display, s, 0x3056, &h) || w < 1 || h < 1 || w > 1920 || h > 1080) return;
    uint32_t *p = malloc((size_t)w * h * 4), sum = 2166136261u, plain = 1;
    if (!p) return;
    get(0x8CAA, &fbo); get(0x88ED, &pbo);
    for (int i = 0; i < 4; i++) { get(STORE[i], was + i); store(STORE[i], i ? 0 : 4); }
    bind(0x8CA8, 0); bind_buffer(0x88EB, 0);
    get(0x0C02, &side); from(0x0405);
    read_pixels(0, 0, w, h, 0x1908, 0x1401, p);
    from(side); bind(0x8CA8, fbo); bind_buffer(0x88EB, pbo);
    for (int i = 0; i < 4; i++) store(STORE[i], was[i]);
    for (int i = 0; i < w * h; i++) { uint32_t c = p[i] & 0xffffff; sum = (sum ^ c) * 16777619u; plain &= c == (p[0] & 0xffffff); }
    note->at[n].sum = sum | 1; note->at[n].plain = plain;
    char name[128];
    snprintf(name, sizeof name, DIR "look-%05d", (int)n);
    int f = open(name, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (f >= 0) {
        int size[2] = {w, h};
        if (write(f, size, 8) != 8 || write(f, p, (size_t)w * h * 4) < 0) unlink(name);
        close(f);
    }
    free(p);
}

static void before(void *display)
{
    if (!note || note->count >= MOST) return;
    uint64_t n = note->count;
    if (n && n % LOOK == 0) look(display, n);
    note->at[n].busy = clock_of(CLOCK_PROCESS_CPUTIME_ID);
    note->at[n].when = clock_of(CLOCK_MONOTONIC);
    __atomic_store_n(&note->count, n + 1, __ATOMIC_RELEASE);
}

__attribute__((visibility("default"))) unsigned eglSwapBuffers(void *d, void *s) { before(d); return swap(d, s); }
static unsigned damage(void *d, void *s, const int *r, int n) { before(d); return swap_damage(d, s, r, n); }

__attribute__((visibility("default"))) void *eglGetProcAddress(const char *n)
{
    void *a = address(n);
    if (a && !strcmp(n, "eglSwapBuffers")) return eglSwapBuffers;
    if (a && !strncmp(n, "eglSwapBuffersWithDamage", 24)) return damage;
    return a;
}
