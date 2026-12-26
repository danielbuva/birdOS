// Minimal xdg-shell client for the bird-kiosk smoke test. Connects, creates
// one toplevel, and prints the first configure: "configure W H fullscreen=N".
// It then attaches a buffer of that size, commits, and waits for the frame
// and for wp_presentation feedback: "frame-done", then "presented" or
// "discarded". The two presentation-time interfaces are written out here
// because the sysroot carries no wayland-scanner output for them.
// "go-on" draws a picture for every frame until TERM, and then for another 0.6 seconds,
// as a port that saves. Its last line is "pictures N longest-wait MS".
#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include "xdg-shell-client-protocol.h"

static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct xdg_wm_base *wm_base;
static struct wl_proxy *presentation;
static int width, height, fullscreen, configured, framed, presented, discarded;

extern const struct wl_interface wp_presentation_feedback_interface;
static const struct wl_interface *feedback_types[] = {
	&wl_surface_interface, &wp_presentation_feedback_interface};
static const struct wl_interface *sync_output_types[] = {&wl_output_interface};
static const struct wl_message presentation_requests[] = {
	{"destroy", "", NULL}, {"feedback", "on", feedback_types}};
static const struct wl_message presentation_events[] = {{"clock_id", "u", NULL}};
static const struct wl_interface wp_presentation_interface = {
	"wp_presentation", 1, 2, presentation_requests, 1, presentation_events};
static const struct wl_message feedback_events[] = {
	{"sync_output", "o", sync_output_types},
	{"presented", "uuuuuuu", NULL}, {"discarded", "", NULL}};
const struct wl_interface wp_presentation_feedback_interface = {
	"wp_presentation_feedback", 1, 0, NULL, 3, feedback_events};

static void presentation_clock(void *d, struct wl_proxy *p, uint32_t clock) {
	(void)d; (void)p; (void)clock;
}
static void (*presentation_listener[])(void) = {
	(void (*)(void))presentation_clock};
static void feedback_sync_output(void *d, struct wl_proxy *f, struct wl_proxy *o) {
	(void)d; (void)f; (void)o;
}
static void feedback_presented(void *d, struct wl_proxy *f, uint32_t sec_hi,
		uint32_t sec_lo, uint32_t nsec, uint32_t refresh, uint32_t seq_hi,
		uint32_t seq_lo, uint32_t flags) {
	(void)d; (void)sec_hi; (void)sec_lo; (void)nsec; (void)refresh;
	(void)seq_hi; (void)seq_lo; (void)flags;
	wl_proxy_destroy(f);
	presented = 1;
}
static void feedback_discarded(void *d, struct wl_proxy *f) {
	(void)d;
	wl_proxy_destroy(f);
	discarded = 1;
}
static void (*feedback_listener[])(void) = {
	(void (*)(void))feedback_sync_output, (void (*)(void))feedback_presented,
	(void (*)(void))feedback_discarded};

static void registry_global(void *data, struct wl_registry *registry,
		uint32_t name, const char *interface, uint32_t version) {
	(void)data; (void)version;
	if (strcmp(interface, wl_compositor_interface.name) == 0)
		compositor = wl_registry_bind(registry, name, &wl_compositor_interface, 4);
	else if (strcmp(interface, wl_shm_interface.name) == 0)
		shm = wl_registry_bind(registry, name, &wl_shm_interface, 1);
	else if (strcmp(interface, xdg_wm_base_interface.name) == 0)
		wm_base = wl_registry_bind(registry, name, &xdg_wm_base_interface, 1);
	else if (strcmp(interface, wp_presentation_interface.name) == 0) {
		presentation = wl_registry_bind(registry, name, &wp_presentation_interface, 1);
		wl_proxy_add_listener(presentation, presentation_listener, NULL);
	}
}
static void registry_remove(void *d, struct wl_registry *r, uint32_t n) {
	(void)d; (void)r; (void)n;
}
static const struct wl_registry_listener registry_listener = {
	registry_global, registry_remove};

static void wm_ping(void *d, struct xdg_wm_base *b, uint32_t serial) {
	(void)d;
	xdg_wm_base_pong(b, serial);
}
static const struct xdg_wm_base_listener wm_listener = {wm_ping};

static void toplevel_configure(void *d, struct xdg_toplevel *t, int32_t w,
		int32_t h, struct wl_array *states) {
	(void)d; (void)t;
	width = w;
	height = h;
	uint32_t *state;
	fullscreen = 0;
	wl_array_for_each(state, states)
		if (*state == XDG_TOPLEVEL_STATE_FULLSCREEN)
			fullscreen = 1;
}
static void toplevel_close(void *d, struct xdg_toplevel *t) { (void)d; (void)t; }
static void toplevel_bounds(void *d, struct xdg_toplevel *t, int32_t w, int32_t h) {
	(void)d; (void)t; (void)w; (void)h;
}
static void toplevel_caps(void *d, struct xdg_toplevel *t, struct wl_array *c) {
	(void)d; (void)t; (void)c;
}
static const struct xdg_toplevel_listener toplevel_listener = {
	toplevel_configure, toplevel_close, toplevel_bounds, toplevel_caps};

static void surface_configure(void *d, struct xdg_surface *s, uint32_t serial) {
	(void)d;
	xdg_surface_ack_configure(s, serial);
	configured = 1;
}
static const struct xdg_surface_listener surface_listener = {surface_configure};

static void frame_done(void *d, struct wl_callback *c, uint32_t t) {
	(void)d; (void)t;
	wl_callback_destroy(c);
	framed = 1;
}
static const struct wl_callback_listener frame_listener = {frame_done};

static volatile sig_atomic_t asked;
static void ask(int number) { (void)number; asked = 1; }

static long now_ms(void) {
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void go_on(struct wl_display *display, struct wl_surface *surface,
		struct wl_buffer *buffer) {
	long last = now_ms(), end = 0, longest = 0;
	unsigned pictures = 0;
	signal(SIGTERM, ask);
	puts("going-on");
	fflush(stdout);
	while (!end || now_ms() < end) {
		framed = 0;
		wl_surface_attach(surface, buffer, 0, 0);
		wl_surface_damage_buffer(surface, 0, 0, width, height);
		struct wl_callback *callback = wl_surface_frame(surface);
		wl_callback_add_listener(callback, &frame_listener, NULL);
		wl_surface_commit(surface);
		while (!framed)
			if (wl_display_dispatch(display) == -1) {
				puts("display-gone");
				return;
			}
		long now = now_ms();
		if (now - last > longest)
			longest = now - last;
		last = now;
		pictures++;
		if (asked && !end)
			end = now + 600;
	}
	printf("pictures %u longest-wait %ld\n", pictures, longest);
}

int main(int argc, char **argv) {
	struct wl_display *display = wl_display_connect(NULL);
	if (!display) { puts("connect-failed"); return 1; }
	struct wl_registry *registry = wl_display_get_registry(display);
	wl_registry_add_listener(registry, &registry_listener, NULL);
	wl_display_roundtrip(display);
	if (!compositor || !shm || !wm_base || !presentation) {
		puts("globals-missing");
		return 1;
	}
	xdg_wm_base_add_listener(wm_base, &wm_listener, NULL);
	struct wl_surface *surface = wl_compositor_create_surface(compositor);
	struct xdg_surface *xdg_surface = xdg_wm_base_get_xdg_surface(wm_base, surface);
	xdg_surface_add_listener(xdg_surface, &surface_listener, NULL);
	struct xdg_toplevel *toplevel = xdg_surface_get_toplevel(xdg_surface);
	xdg_toplevel_add_listener(toplevel, &toplevel_listener, NULL);
	wl_surface_commit(surface);
	while (!configured && wl_display_dispatch(display) != -1) {}
	printf("configure %d %d fullscreen=%d\n", width, height, fullscreen);
	fflush(stdout);
	if (width <= 0 || height <= 0) return 1;

	int stride = width * 4, size = stride * height;
	char name[] = "/tmp/kiosk-client-XXXXXX";
	int fd = mkstemp(name);
	unlink(name);
	if (fd < 0 || ftruncate(fd, size) != 0) return 1;
	void *pixels = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	memset(pixels, 0x80, size);
	struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, size);
	struct wl_buffer *buffer = wl_shm_pool_create_buffer(pool, 0, width, height,
		stride, WL_SHM_FORMAT_XRGB8888);
	wl_surface_attach(surface, buffer, 0, 0);
	struct wl_callback *callback = wl_surface_frame(surface);
	wl_callback_add_listener(callback, &frame_listener, NULL);
	struct wl_proxy *feedback = wl_proxy_marshal_flags(presentation, 1,
		&wp_presentation_feedback_interface, 1, 0, surface, NULL);
	wl_proxy_add_listener(feedback, feedback_listener, NULL);
	wl_surface_commit(surface);
	while ((!framed || !(presented || discarded)) &&
			wl_display_dispatch(display) != -1) {}
	puts(framed ? "frame-done" : "frame-missing");
	puts(presented ? "presented" : discarded ? "discarded" : "feedback-missing");
	fflush(stdout);
	if (argc == 2 && strcmp(argv[1], "go-on") == 0)
		go_on(display, surface, buffer);
	wl_display_disconnect(display);
	return framed && presented ? 0 : 1;
}
