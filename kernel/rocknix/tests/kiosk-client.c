// Minimal xdg-shell client for the bird-kiosk smoke test. Connects, creates
// one toplevel, and prints the first configure: "configure W H fullscreen=N".
// It then attaches a buffer of that size, commits, and waits for the frame.
#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>
#include "xdg-shell-client-protocol.h"

static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct xdg_wm_base *wm_base;
static int width, height, fullscreen, configured, framed;

static void registry_global(void *data, struct wl_registry *registry,
		uint32_t name, const char *interface, uint32_t version) {
	(void)data; (void)version;
	if (strcmp(interface, wl_compositor_interface.name) == 0)
		compositor = wl_registry_bind(registry, name, &wl_compositor_interface, 4);
	else if (strcmp(interface, wl_shm_interface.name) == 0)
		shm = wl_registry_bind(registry, name, &wl_shm_interface, 1);
	else if (strcmp(interface, xdg_wm_base_interface.name) == 0)
		wm_base = wl_registry_bind(registry, name, &xdg_wm_base_interface, 1);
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

int main(void) {
	struct wl_display *display = wl_display_connect(NULL);
	if (!display) { puts("connect-failed"); return 1; }
	struct wl_registry *registry = wl_display_get_registry(display);
	wl_registry_add_listener(registry, &registry_listener, NULL);
	wl_display_roundtrip(display);
	if (!compositor || !shm || !wm_base) { puts("globals-missing"); return 1; }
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
	wl_surface_commit(surface);
	while (!framed && wl_display_dispatch(display) != -1) {}
	puts(framed ? "frame-done" : "frame-missing");
	wl_display_disconnect(display);
	return framed ? 0 : 1;
}
