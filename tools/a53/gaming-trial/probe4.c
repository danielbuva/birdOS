// Lab only. What probe3.c notes, for a program that has SDL inside it or another SDL version: it stands at EGL, Wayland and read() instead of SDL.
// Put it in the place of probe3.so for every program of a comparison, so that all are noted at the same points. J = a button press read from the pad, Q = a picture handed
// over, R = that call returned, V = when it was shown, N 0 = no surface seen, N 1 = the kiosk gives no feedback. Same file as probe3.
// Builds without a Linux SDK, on the Mac: probe4.sh. Every prototype is written out here for that reason.
#include <stdatomic.h>
#include <stddef.h>
#include <stdint.h>
typedef long ssize_t; struct timespec { long tv_sec, tv_nsec; }; struct wl_proxy; struct wl_queue;
struct wl_message { const char *name, *sig; const void *const *types; }; struct wl_interface { const char *name; int version, nreq; const struct wl_message *req; int nev; const struct wl_message *ev; };
extern int clock_gettime(int, struct timespec *), snprintf(char *, size_t, const char *, ...), fprintf(void *, const char *, ...), fclose(void *), access(const char *, int), getpid(void), strcmp(const char *, const char *), pthread_create(unsigned long *, const void *, void *(*)(void *), void *);
extern void *fopen(const char *, const char *), *dlvsym(void *, const char *, const char *);
extern const struct wl_interface wl_surface_interface, wl_output_interface, wl_registry_interface;
extern struct wl_proxy *wl_proxy_marshal_constructor(struct wl_proxy *, uint32_t, const struct wl_interface *, ...), *wl_proxy_marshal_constructor_versioned(struct wl_proxy *, uint32_t, const struct wl_interface *, uint32_t, ...); extern void *wl_proxy_create_wrapper(void *);
extern void wl_proxy_wrapper_destroy(void *), wl_proxy_destroy(struct wl_proxy *), wl_proxy_set_queue(struct wl_proxy *, struct wl_queue *); extern int wl_proxy_add_listener(struct wl_proxy *, void (**)(void), void *), wl_display_roundtrip_queue(void *, struct wl_queue *), wl_display_dispatch_queue(void *, struct wl_queue *); extern struct wl_queue *wl_display_create_queue(void *);
#define NEXT ((void *)-1L)
#define ALL __attribute__((visibility("default")))
enum { ROOM = 65536, REALTIME_BOOT = 7 };
static struct { uint64_t ns; uint32_t arg; char kind; } p[ROOM]; static _Atomic unsigned used; static _Atomic int done;
static struct { uint64_t ns; uint32_t frame, seq; } shown[ROOM]; static _Atomic unsigned nshown;
static uint64_t now(void) { struct timespec t; clock_gettime(REALTIME_BOOT, &t); return 1000000000ULL * (uint64_t)t.tv_sec + (uint64_t)t.tv_nsec; }
static void mark(char k, uint32_t a) { unsigned i = atomic_fetch_add(&used, 1); if (i < ROOM) { p[i].ns = now(); p[i].arg = a; p[i].kind = k; } }
static void dump(void) {
    char n[80]; unsigned c = atomic_load(&used), s = atomic_load(&nshown); if (!c || atomic_exchange(&done, 1)) return; if (c > ROOM) c = ROOM; if (s > ROOM) s = ROOM;
    snprintf(n, sizeof n, "/run/bird-lab/trace3-%d", getpid()); void *f = fopen(n, "w"); if (!f) return;
    for (unsigned i = 0; i < c; i++) fprintf(f, "%c %llu %u\n", p[i].kind, (unsigned long long)p[i].ns, p[i].arg);
    for (unsigned i = 0; i < s; i++) fprintf(f, "V %llu %u %u\n", (unsigned long long)shown[i].ns, shown[i].frame, shown[i].seq);
    fprintf(f, "end %u\n", c); fclose(f); }
__attribute__((destructor)) static void end(void) { dump(); }
extern const struct wl_interface feedback_if;
static const void *const fb_types[] = {&wl_surface_interface, &feedback_if}, *const so_types[] = {&wl_output_interface}, *const none[] = {NULL, NULL, NULL, NULL, NULL, NULL, NULL};
static const struct wl_message pr_req[] = {{"destroy", "", none}, {"feedback", "on", fb_types}}, pr_ev[] = {{"clock_id", "u", none}}, fb_ev[] = {{"sync_output", "o", so_types}, {"presented", "uuuuuuu", none}, {"discarded", "", none}};
static const struct wl_interface pr_if = {"wp_presentation", 1, 2, pr_req, 1, pr_ev};
__attribute__((visibility("hidden"))) const struct wl_interface feedback_if = {"wp_presentation_feedback", 1, 0, NULL, 3, fb_ev};
static void *_Atomic display, *_Atomic surface; static void *ready; static struct wl_queue *queue; static struct wl_proxy *pres; static int64_t boot_off; static _Atomic uint32_t frame_no;
static void note(uint64_t ns, void *d, uint32_t seq) { unsigned i = atomic_load(&nshown); if (i < ROOM) { shown[i].ns = ns; shown[i].frame = (uint32_t)(uintptr_t)d; shown[i].seq = seq; atomic_store(&nshown, i + 1); } }
static void f_so(void *d, struct wl_proxy *f, struct wl_proxy *o) { (void)d; (void)f; (void)o; }
static void f_pr(void *d, struct wl_proxy *f, uint32_t sh, uint32_t sl, uint32_t ns, uint32_t re, uint32_t qh, uint32_t ql, uint32_t fl) { (void)re; (void)qh; (void)fl; note(((((uint64_t)sh << 32) | sl) * 1000000000ULL + ns) + (uint64_t)boot_off, d, ql); wl_proxy_destroy(f); }
static void f_di(void *d, struct wl_proxy *f) { note(0, d, 0); wl_proxy_destroy(f); }
static void (*f_l[])(void) = {(void (*)(void))f_so, (void (*)(void))f_pr, (void (*)(void))f_di};
static void p_ck(void *d, struct wl_proxy *q, uint32_t c) { (void)d; (void)q; struct timespec a; clock_gettime((int)c, &a); boot_off = (int64_t)now() - (a.tv_sec * 1000000000LL + a.tv_nsec); }
static void (*p_l[])(void) = {(void (*)(void))p_ck};
static void g_add(void *d, struct wl_proxy *r, uint32_t n, const char *i, uint32_t v) { (void)d; (void)v; if (!strcmp(i, pr_if.name)) { pres = wl_proxy_marshal_constructor_versioned(r, 0, &pr_if, 1, n, pr_if.name, 1, NULL); if (pres) wl_proxy_add_listener(pres, p_l, NULL); } }
static void g_del(void *d, struct wl_proxy *r, uint32_t n) { (void)d; (void)r; (void)n; }
static void (*g_l[])(void) = {(void (*)(void))g_add, (void (*)(void))g_del};
static void *pump(void *x) { while (wl_display_dispatch_queue(x, queue) >= 0) {} return NULL; }
static void prepare(void) {   // at the first picture: a queue and a thread of our own on the program's connection
    ready = atomic_load(&display); if (!ready || !atomic_load(&surface)) { mark('N', 0); return; }
    queue = wl_display_create_queue(ready); struct wl_proxy *w = wl_proxy_create_wrapper(ready); wl_proxy_set_queue(w, queue); struct wl_proxy *g = wl_proxy_marshal_constructor(w, 1, &wl_registry_interface, NULL); wl_proxy_wrapper_destroy(w);
    wl_proxy_add_listener(g, g_l, NULL); wl_display_roundtrip_queue(ready, queue); wl_display_roundtrip_queue(ready, queue); unsigned long t; if (!pres || pthread_create(&t, NULL, pump, ready)) mark('N', 1); }
static void *(*real_dlsym)(void *, const char *); static unsigned (*real_swap)(void *, void *); static void *(*real_window)(void *, int, int), *(*real_connect)(const char *); static ssize_t (*real_read)(int, void *, size_t);
static void find(void) { real_dlsym = dlvsym(NEXT, "dlsym", "GLIBC_2.34"); if (!real_dlsym) real_dlsym = dlvsym(NEXT, "dlsym", "GLIBC_2.17"); }
__attribute__((constructor)) static void start(void) { find(); real_read = dlvsym(NEXT, "read", "GLIBC_2.17"); }
#define REAL(v, n) if (!v) { if (!real_dlsym) find(); v = real_dlsym(NEXT, n); }
ALL unsigned eglSwapBuffers(void *d, void *s) {
    static int first; REAL(real_swap, "eglSwapBuffers"); if (!first) { first = 1; prepare(); }
    uint32_t n = atomic_fetch_add(&frame_no, 1) + 1; void *w = atomic_load(&surface); mark('Q', n);
    if (w && pres) { struct wl_proxy *f = wl_proxy_marshal_constructor(pres, 1, &feedback_if, w, NULL); if (f) wl_proxy_add_listener(f, f_l, (void *)(uintptr_t)n); }
    unsigned r = real_swap(d, s); mark('R', 0); if (n % 30 == 0 && !access("/run/bird-lab/dump3", 0)) dump(); return r; }
ALL void *wl_egl_window_create(void *s, int w, int h) { REAL(real_window, "wl_egl_window_create"); atomic_store(&surface, s); return real_window(s, w, h); }
ALL void *wl_display_connect(const char *n) { REAL(real_connect, "wl_display_connect"); void *d = real_connect(n); if (d) atomic_store(&display, d); return d; }
static ssize_t seen(const unsigned char *b, size_t room, ssize_t n) {   // struct input_event: seconds, microseconds, type, code, value
    if (n < 24 || n % 24 || room % 24) return n;
    for (ssize_t i = 0; i < n; i += 24) { uint64_t us; uint16_t type, code; int32_t v; __builtin_memcpy(&us, b+i+8, 8); __builtin_memcpy(&type, b+i+16, 2); __builtin_memcpy(&code, b+i+18, 2); __builtin_memcpy(&v, b+i+20, 4); if (type == 1 && v == 1 && code >= 0x120 && code < 0x2e8 && us < 1000000) mark('J', code); }
    return n; }
ALL ssize_t read(int fd, void *b, size_t n) { if (!real_read) real_read = dlvsym(NEXT, "read", "GLIBC_2.17"); return seen(b, n, real_read(fd, b, n)); }
ALL ssize_t __read_chk(int fd, void *b, size_t n, size_t room) { if (n > room) __builtin_trap(); return read(fd, b, n); }
/* SDL looks its functions up by name. The last call must stay a jump: the real dlsym tells who asks by the return address. */
ALL void *dlsym(void *h, const char *n) {
    if (!real_dlsym) find();
    if (h != NEXT && n && (n[0] == 'e' || n[0] == 'w')) {
        if (!strcmp(n, "eglSwapBuffers")) { void *f = real_dlsym(h, n); if (f && f != (void *)eglSwapBuffers) real_swap = f; return f ? (void *)eglSwapBuffers : f; }
        if (!strcmp(n, "wl_egl_window_create")) { void *f = real_dlsym(h, n); if (f && f != (void *)wl_egl_window_create) real_window = f; return f ? (void *)wl_egl_window_create : f; }
        if (!strcmp(n, "wl_display_connect")) { void *f = real_dlsym(h, n); if (f && f != (void *)wl_display_connect) real_connect = f; return f ? (void *)wl_display_connect : f; }
    }
    __attribute__((musttail)) return real_dlsym(h, n); }
