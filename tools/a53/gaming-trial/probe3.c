// Lab only. For SDL games under the kiosk: when a press is seen, when a picture is handed over. Append-only file per process.
#define _GNU_SOURCE
#include <SDL.h>
#include <SDL_syswm.h>
#include <pthread.h>
#include <stdlib.h>
#include <wayland-client.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
static struct { uint64_t ns; uint32_t arg; char kind; } p[65536];
static _Atomic unsigned used; static int done;
static void mark(char k, uint32_t a) { struct timespec t; clock_gettime(CLOCK_BOOTTIME, &t); unsigned i = atomic_fetch_add(&used, 1); if (i < 65536) { p[i].ns = 1000000000ULL * t.tv_sec + t.tv_nsec; p[i].arg = a; p[i].kind = k; } }
static void shown_out(FILE *f);
static void dump(void) {
    if (done++) return;
    char n[80]; snprintf(n, sizeof n, "/run/bird-lab/trace3-%d", (int)getpid()); unsigned c = atomic_load(&used); if (c > 65536) c = 65536; if (!c) return;
    FILE *f = fopen(n, "w"); if (!f) return; for (unsigned i = 0; i < c; i++) fprintf(f, "%c %llu %u\n", p[i].kind, (unsigned long long)p[i].ns, p[i].arg); shown_out(f); fprintf(f, "end %u\n", c); fclose(f); }
/* The lab asks for the trace by creating a file, so a killed game loses nothing. */
static void poll_dump(void) { static unsigned n; if (++n % 30 == 0 && !access("/run/bird-lab/dump3", F_OK)) dump(); }
__attribute__((destructor)) static void end(void) { dump(); }
/* Presentation feedback for the game's own surface, on a queue and thread of ours. */
extern const struct wl_interface wp_presentation_feedback_interface;
static const struct wl_interface *fb_types[] = {&wl_surface_interface, &wp_presentation_feedback_interface};
static const struct wl_interface *so_types[] = {&wl_output_interface};
static const struct wl_message pr_req[] = {{"destroy", "", NULL}, {"feedback", "on", fb_types}};
static const struct wl_message pr_ev[] = {{"clock_id", "u", NULL}};
static const struct wl_interface pr_if = {"wp_presentation", 1, 2, pr_req, 1, pr_ev};
static const struct wl_message fb_ev[] = {{"sync_output", "o", so_types}, {"presented", "uuuuuuu", NULL}, {"discarded", "", NULL}};
const struct wl_interface wp_presentation_feedback_interface = {"wp_presentation_feedback", 1, 0, NULL, 3, fb_ev};
static struct wl_display *dpy; static struct wl_event_queue *queue; static struct wl_proxy *pres; static int64_t boot_off;
static _Atomic uint32_t frame_no;
static void f_so(void *d, struct wl_proxy *f, struct wl_proxy *o) { (void)d; (void)f; (void)o; }
static struct { uint64_t ns; uint32_t frame, seq; } shown[65536]; static _Atomic unsigned nshown;
static void f_pr(void *d, struct wl_proxy *f, uint32_t sh, uint32_t sl, uint32_t ns, uint32_t re, uint32_t qh, uint32_t ql, uint32_t fl) {
    (void)re; (void)qh; (void)fl; unsigned i = atomic_load(&nshown); if (i < 65536) { shown[i].ns = (((uint64_t)sh << 32) | sl) * 1000000000ULL + ns + boot_off; shown[i].frame = (uint32_t)(uintptr_t)d; shown[i].seq = ql; atomic_store(&nshown, i + 1); } wl_proxy_destroy(f); }
static void f_di(void *d, struct wl_proxy *f) { unsigned i = atomic_load(&nshown); if (i < 65536) { shown[i].ns = 0; shown[i].frame = (uint32_t)(uintptr_t)d; shown[i].seq = 0; atomic_store(&nshown, i + 1); } wl_proxy_destroy(f); }
static void (*f_l[])(void) = {(void (*)(void))f_so, (void (*)(void))f_pr, (void (*)(void))f_di};
static void p_ck(void *d, struct wl_proxy *p, uint32_t c) { (void)d; (void)p; struct timespec a, b; clock_gettime((clockid_t)c, &a); clock_gettime(CLOCK_BOOTTIME, &b); boot_off = (b.tv_sec - a.tv_sec) * 1000000000LL + b.tv_nsec - a.tv_nsec; }
static void (*p_l[])(void) = {(void (*)(void))p_ck};
static void g_add(void *d, struct wl_registry *r, uint32_t n, const char *i, uint32_t v) { (void)d; (void)v; if (!strcmp(i, "wp_presentation")) { pres = wl_registry_bind(r, n, &pr_if, 1); wl_proxy_add_listener(pres, p_l, NULL); } }
static void g_del(void *d, struct wl_registry *r, uint32_t n) { (void)d; (void)r; (void)n; }
static const struct wl_registry_listener g_l = {g_add, g_del};
static void *pump(void *x) { (void)x; while (wl_display_dispatch_queue(dpy, queue) >= 0) {} return NULL; }
static struct wl_surface *surface_of(SDL_Window *w) {
    static SDL_Window *known; static struct wl_surface *surf; if (w == known) return surf;
    SDL_SysWMinfo i; SDL_VERSION(&i.version); known = w; surf = NULL;
    if (!w || !SDL_GetWindowWMInfo(w, &i) || i.subsystem != SDL_SYSWM_WAYLAND) { mark('N', 0); return NULL; }
    surf = i.info.wl.surface;
    if (!dpy) { dpy = i.info.wl.display; queue = wl_display_create_queue(dpy); struct wl_display *wr = wl_proxy_create_wrapper(dpy); wl_proxy_set_queue((struct wl_proxy *)wr, queue);
        struct wl_registry *g = wl_display_get_registry(wr); wl_proxy_wrapper_destroy(wr); wl_registry_add_listener(g, &g_l, NULL); wl_display_roundtrip_queue(dpy, queue); wl_display_roundtrip_queue(dpy, queue);
        pthread_t t; if (pres) pthread_create(&t, NULL, pump, NULL); else mark('N', 1); }
    return surf; }
static void before(SDL_Window *w) { struct wl_surface *s = surface_of(w); uint32_t n = atomic_fetch_add(&frame_no, 1) + 1; mark('Q', n);
    if (s && pres) { struct wl_proxy *f = wl_proxy_marshal_constructor(pres, 1, &wp_presentation_feedback_interface, s, NULL); if (f) wl_proxy_add_listener(f, f_l, (void *)(uintptr_t)n); } }
#define REAL(n) static __typeof__(n) *real; if (!real) real = dlsym(RTLD_NEXT, #n)
int SDL_PollEvent(SDL_Event *e) { REAL(SDL_PollEvent); int r = real(e); if (r && e) { if (e->type == SDL_KEYDOWN && !e->key.repeat) mark('K', e->key.keysym.scancode); else if (e->type == SDL_JOYBUTTONDOWN) mark('J', e->jbutton.button); else if (e->type == SDL_CONTROLLERBUTTONDOWN) mark('C', e->cbutton.button); } return r; }
void SDL_GL_SwapWindow(SDL_Window *w) { REAL(SDL_GL_SwapWindow); before(w); real(w); mark('R', 0); poll_dump(); }
void SDL_RenderPresent(SDL_Renderer *w) { REAL(SDL_RenderPresent); before(SDL_RenderGetWindow(w)); real(w); mark('R', 1); poll_dump(); }
static void shown_out(FILE *f) { unsigned n = atomic_load(&nshown); for (unsigned i = 0; i < n; i++) fprintf(f, "V %llu %u %u\n", (unsigned long long)shown[i].ns, shown[i].frame, shown[i].seq); }
