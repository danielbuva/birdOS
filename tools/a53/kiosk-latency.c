// Lab only. A fullscreen Wayland client that measures bird-kiosk's frame
// queue: from the moment the client hands over a buffer to the moment that
// buffer reached the panel, as wp_presentation reports it (the page flip's
// timestamp). It draws like an SDL game with vsync: wait for frame-done,
// optionally spend --work ms, then attach and commit. With --input it also
// reads one evdev pad, turns the picture over on each south-button press,
// and reports press to presented for the first frame drawn after it.
//
// Run the same binary under the kiosk twice, once with
// BIRD_KIOSK_COMMIT_LEAD_MS=3 (wait for the deadline) and once without
// (the build default, commit at once). See docs/FRAME_LATENCY.md. Prints one JSON line.
// Uses shm buffers, so the kiosk composites them with the GPU; a game's
// EGL buffer may be scanned out directly (zero_copy in the output).
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include "xdg-shell-client-protocol.h"

#define BUFFERS 3
#define MAX_FRAMES 20000
#define MAX_PRESSES 512

/* wp_presentation, written out as in kernel/rocknix/tests/kiosk-client.c. */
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

struct frame {
	int64_t commit_ns, present_ns;
	uint64_t seq;
	uint32_t flags;
	int state; /* 0 pending, 1 presented, 2 discarded */
};

struct buffer {
	struct wl_buffer *buffer;
	uint32_t *pixels;
	int busy;
};

static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct xdg_wm_base *wm_base;
static struct wl_proxy *presentation;
static clockid_t clock_id = CLOCK_MONOTONIC;
static int width, height, configured, frame_ready = 1;
static struct frame frames[MAX_FRAMES];
static int committed;
static int64_t press_ns[MAX_PRESSES];
static int press_frame[MAX_PRESSES], presses;
static int pending_press = -1;

static int64_t now_ns(void) {
	struct timespec t;
	clock_gettime(clock_id, &t);
	return (int64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static void presentation_clock(void *d, struct wl_proxy *p, uint32_t clock) {
	(void)d; (void)p;
	clock_id = (clockid_t)clock;
}
static void (*presentation_listener[])(void) = {
	(void (*)(void))presentation_clock};

static void feedback_sync_output(void *d, struct wl_proxy *f, struct wl_proxy *o) {
	(void)d; (void)f; (void)o;
}
static void feedback_presented(void *d, struct wl_proxy *f, uint32_t sec_hi,
		uint32_t sec_lo, uint32_t nsec, uint32_t refresh, uint32_t seq_hi,
		uint32_t seq_lo, uint32_t flags) {
	(void)refresh;
	struct frame *frame = d;
	frame->present_ns = (int64_t)(((uint64_t)sec_hi << 32) | sec_lo) *
		1000000000 + nsec;
	frame->seq = ((uint64_t)seq_hi << 32) | seq_lo;
	frame->flags = flags;
	frame->state = 1;
	wl_proxy_destroy(f);
}
static void feedback_discarded(void *d, struct wl_proxy *f) {
	struct frame *frame = d;
	frame->state = 2;
	wl_proxy_destroy(f);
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
	(void)d; (void)t; (void)states;
	if (w > 0 && h > 0 && !configured) {
		width = w;
		height = h;
	}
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
	frame_ready = 1;
}
static const struct wl_callback_listener frame_listener = {frame_done};

static void buffer_release(void *d, struct wl_buffer *b) {
	(void)b;
	((struct buffer *)d)->busy = 0;
}
static const struct wl_buffer_listener buffer_listener = {buffer_release};

static void spin_ms(double ms) {
	int64_t end = now_ns() + (int64_t)(ms * 1e6);
	while (now_ns() < end) {}
}

static int compare(const void *a, const void *b) {
	int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
	return (x > y) - (x < y);
}

static void summary(const char *name, int64_t *values, int n) {
	if (n == 0) {
		printf("\"%s\":null", name);
		return;
	}
	qsort(values, (size_t)n, sizeof(*values), compare);
	printf("\"%s\":{\"n\":%d,\"p50\":%.2f,\"p95\":%.2f,\"max\":%.2f}", name, n,
		values[n / 2] / 1e6, values[(n * 95) / 100 < n ? (n * 95) / 100 : n - 1] / 1e6,
		values[n - 1] / 1e6);
}

static int usage(void) {
	fputs("usage: kiosk-latency [--frames N] [--work MS] [--input /dev/input/eventN]\n",
		stderr);
	return 2;
}

int main(int argc, char **argv) {
	int target = 600, input = -1;
	double work = 0;
	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--frames") && i + 1 < argc)
			target = atoi(argv[++i]);
		else if (!strcmp(argv[i], "--work") && i + 1 < argc)
			work = atof(argv[++i]);
		else if (!strcmp(argv[i], "--input") && i + 1 < argc) {
			input = open(argv[++i], O_RDONLY | O_NONBLOCK | O_CLOEXEC);
			if (input < 0) {
				perror("input");
				return 1;
			}
		} else
			return usage();
	}
	if (target < 1 || target > MAX_FRAMES || work < 0 || work > 100)
		return usage();

	struct wl_display *display = wl_display_connect(NULL);
	if (!display) {
		fputs("cannot connect to the kiosk\n", stderr);
		return 1;
	}
	struct wl_registry *registry = wl_display_get_registry(display);
	wl_registry_add_listener(registry, &registry_listener, NULL);
	wl_display_roundtrip(display);
	if (!compositor || !shm || !wm_base || !presentation) {
		fputs("kiosk globals missing\n", stderr);
		return 1;
	}
	wl_display_roundtrip(display); /* clock_id */
	xdg_wm_base_add_listener(wm_base, &wm_listener, NULL);
	struct wl_surface *surface = wl_compositor_create_surface(compositor);
	struct xdg_surface *xdg_surface = xdg_wm_base_get_xdg_surface(wm_base, surface);
	xdg_surface_add_listener(xdg_surface, &surface_listener, NULL);
	struct xdg_toplevel *toplevel = xdg_surface_get_toplevel(xdg_surface);
	xdg_toplevel_add_listener(toplevel, &toplevel_listener, NULL);
	xdg_toplevel_set_fullscreen(toplevel, NULL);
	wl_surface_commit(surface);
	while (!configured && wl_display_dispatch(display) != -1) {}
	if (width <= 0 || height <= 0)
		return 1;

	int stride = width * 4, size = stride * height;
	char name[] = "/tmp/kiosk-latency-XXXXXX";
	int fd = mkstemp(name);
	if (fd < 0)
		return 1;
	unlink(name);
	if (ftruncate(fd, (off_t)size * BUFFERS) != 0)
		return 1;
	uint8_t *pool_pixels = mmap(NULL, (size_t)size * BUFFERS,
		PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	if (pool_pixels == MAP_FAILED)
		return 1;
	struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, size * BUFFERS);
	struct buffer buffers[BUFFERS];
	for (int i = 0; i < BUFFERS; i++) {
		buffers[i].pixels = (uint32_t *)(pool_pixels + (size_t)size * i);
		buffers[i].busy = 0;
		buffers[i].buffer = wl_shm_pool_create_buffer(pool, size * i, width,
			height, stride, WL_SHM_FORMAT_XRGB8888);
		wl_buffer_add_listener(buffers[i].buffer, &buffer_listener, &buffers[i]);
	}

	uint32_t colour = 0x00202020;
	int display_fd = wl_display_get_fd(display);
	while (committed < target) {
		if (frame_ready) {
			struct buffer *buffer = NULL;
			for (int i = 0; i < BUFFERS && !buffer; i++)
				if (!buffers[i].busy)
					buffer = &buffers[i];
			if (buffer) {
				frame_ready = 0;
				if (work > 0)
					spin_ms(work);
				/* One row is enough to change the picture. */
				for (int x = 0; x < width; x++)
					buffer->pixels[x] = colour;
				wl_surface_attach(surface, buffer->buffer, 0, 0);
				wl_surface_damage(surface, 0, 0, width, 1);
				struct wl_callback *callback = wl_surface_frame(surface);
				wl_callback_add_listener(callback, &frame_listener, NULL);
				struct frame *frame = &frames[committed];
				struct wl_proxy *feedback = wl_proxy_marshal_flags(presentation,
					1, &wp_presentation_feedback_interface, 1, 0, surface, NULL);
				wl_proxy_add_listener(feedback, feedback_listener, frame);
				buffer->busy = 1;
				frame->commit_ns = now_ns();
				wl_surface_commit(surface);
				if (pending_press >= 0) {
					press_frame[pending_press] = committed;
					pending_press = -1;
				}
				committed++;
			}
		}
		wl_display_flush(display);
		struct pollfd fds[2] = {{display_fd, POLLIN, 0}, {input, POLLIN, 0}};
		if (poll(fds, input >= 0 ? 2 : 1, 1000) < 0 && errno != EINTR)
			return 1;
		if (fds[0].revents & POLLIN) {
			if (wl_display_dispatch(display) < 0)
				return 1;
		} else {
			wl_display_dispatch_pending(display);
		}
		if (input >= 0 && (fds[1].revents & POLLIN)) {
			struct input_event events[32];
			ssize_t n = read(input, events, sizeof(events));
			int64_t at = now_ns();
			for (ssize_t i = 0; i < n / (ssize_t)sizeof(*events); i++)
				if (events[i].type == EV_KEY && events[i].code == BTN_SOUTH &&
						events[i].value == 1 && presses < MAX_PRESSES) {
					press_ns[presses] = at;
					press_frame[presses] = -1;
					pending_press = presses++;
					colour ^= 0x00ffffff;
				}
		}
	}
	/* Let the last feedback arrive. */
	int64_t deadline = now_ns() + 500000000;
	while (now_ns() < deadline && frames[committed - 1].state == 0) {
		wl_display_flush(display);
		struct pollfd one = {display_fd, POLLIN, 0};
		if (poll(&one, 1, 100) > 0)
			wl_display_dispatch(display);
	}

	static int64_t queue[MAX_FRAMES], pressed[MAX_PRESSES];
	int shown = 0, discarded = 0, zero_copy = 0, skipped = 0, nq = 0, np = 0;
	uint64_t last_seq = 0;
	for (int i = 0; i < committed; i++) {
		if (frames[i].state == 2)
			discarded++;
		if (frames[i].state != 1)
			continue;
		shown++;
		if (frames[i].flags & 0x8) /* WP_PRESENTATION_FEEDBACK_KIND_ZERO_COPY */
			zero_copy++;
		/* Skip the first frames: the kiosk has no refresh history yet. */
		if (i >= 10)
			queue[nq++] = frames[i].present_ns - frames[i].commit_ns;
		if (last_seq && frames[i].seq > last_seq + 1)
			skipped += (int)(frames[i].seq - last_seq - 1);
		last_seq = frames[i].seq;
	}
	for (int i = 0; i < presses; i++) {
		int f = press_frame[i];
		if (f >= 0 && frames[f].state == 1)
			pressed[np++] = frames[f].present_ns - press_ns[i];
	}
	/* The kiosk's lab setting, if this shell passed it on; -1 when unset. */
	const char *lead = getenv("BIRD_KIOSK_COMMIT_LEAD_MS");
	printf("{\"lead_env\":%d,\"work_ms\":%.2f,\"committed\":%d,\"presented\":%d,"
		"\"discarded\":%d,\"zero_copy\":%d,\"refreshes_without_new_frame\":%d,",
		lead && *lead ? atoi(lead) : -1, work, committed, shown, discarded, zero_copy, skipped);
	summary("commit_to_presented_ms", queue, nq);
	printf(",");
	summary("press_to_presented_ms", pressed, np);
	printf(",\"presses\":%d}\n", presses);
	wl_display_disconnect(display);
	return shown > 0 ? 0 : 1;
}
