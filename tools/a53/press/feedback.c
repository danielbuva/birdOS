/* SPDX-License-Identifier: GPL-2.0-or-later
 * Optional Wayland observer for psp-probe.patch. SDL3 is static, so ask
 * before SDL_GL_SwapWindow in the instrumented build. No extra reader.
 * The graphics thread dispatches our queue before each swap. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <wayland-client.h>
#include "presentation-time-client-protocol.h"

struct sample {
    uint64_t before, presented, sequence;
    uint32_t flags;
    char status;
};
static struct sample points[32768];
static unsigned count;
static struct wl_display *display;
static struct wl_surface *surface;
static struct wl_event_queue *queue;
static struct wp_presentation *presentation;
static int failed, correct_clock;

static void clock_id(void *data, struct wp_presentation *object, uint32_t id)
{
    (void)data; (void)object;
    correct_clock = id == CLOCK_MONOTONIC;
}

static const struct wp_presentation_listener clock_listener = {clock_id};

static void global(void *data, struct wl_registry *registry, uint32_t name, const char *type, uint32_t version)
{
    (void)data;
    if (!presentation && version && !strcmp(type, wp_presentation_interface.name)) {
        presentation = wl_registry_bind(registry, name, &wp_presentation_interface, 1);
        if (!presentation || wp_presentation_add_listener(presentation, &clock_listener, NULL))
            failed = 1;
    }
}

static void removed(void *data, struct wl_registry *registry, uint32_t name)
{
    (void)data; (void)registry; (void)name;
}

static const struct wl_registry_listener registry_listener = {global, removed};

static int connect_display(void)
{
    queue = wl_display_create_queue(display);
    if (!queue)
        return -1;
    struct wl_display *wrapper = wl_proxy_create_wrapper(display);
    if (!wrapper)
        return -1;
    wl_proxy_set_queue((struct wl_proxy *)wrapper, queue);
    struct wl_registry *registry = wl_display_get_registry(wrapper);
    wl_proxy_wrapper_destroy(wrapper);
    if (!registry)
        return -1;
    int error = wl_registry_add_listener(registry, &registry_listener, NULL) ||
                wl_display_roundtrip_queue(display, queue) < 0 || !presentation ||
                wl_display_roundtrip_queue(display, queue) < 0 || !correct_clock;
    wl_registry_destroy(registry);
    return error ? -1 : 0;
}

static void output(void *data, struct wp_presentation_feedback *feedback, struct wl_output *screen)
{
    (void)data; (void)feedback; (void)screen;
}

static void presented(void *data, struct wp_presentation_feedback *feedback, uint32_t hi, uint32_t lo,
                      uint32_t ns, uint32_t refresh, uint32_t seq_hi, uint32_t seq_lo, uint32_t flags)
{
    (void)refresh;
    struct sample *point = data;
    point->presented = (((uint64_t)hi << 32) | lo) * 1000000000 + ns;
    point->sequence = ((uint64_t)seq_hi << 32) | seq_lo;
    point->flags = flags;
    point->status = 'V';
    wp_presentation_feedback_destroy(feedback);
}

static void discarded(void *data, struct wp_presentation_feedback *feedback)
{
    ((struct sample *)data)->status = 'D';
    wp_presentation_feedback_destroy(feedback);
}

static const struct wp_presentation_feedback_listener listener = {output, presented, discarded};

void BirdPressFeedback(void *dpy, void *window)
{
    if (failed)
        return;
    int saved = errno;
    if (!display) {
        display = dpy;
        surface = window;
        if (!display || !surface || connect_display())
            failed = 1;
    }
    if (failed || display != dpy || surface != window || count == sizeof(points)/sizeof(*points) ||
        wl_display_dispatch_queue_pending(display, queue) < 0) {
        failed = 1;
    } else {
        struct sample *point = &points[count++];
        struct wp_presentation_feedback *fb = wp_presentation_feedback(presentation, surface);
        struct timespec now;
        if (!fb || wp_presentation_feedback_add_listener(fb, &listener, point) ||
            clock_gettime(CLOCK_MONOTONIC, &now)) {
            failed = 1;
        } else {
            point->before = (uint64_t)now.tv_sec * 1000000000 + now.tv_nsec;
            point->status = 'Q';
        }
    }
    errno = saved;
}

/* Graphics shutdown can destroy the display before this. Only read memory. */
__attribute__((destructor)) static void finish(void)
{
    FILE *out = fopen("/run/bird-lab/presented", "wx");
    if (!out)
        return;
    for (unsigned i = 0; i < count; i++) {
        struct sample *p = &points[i];
        fprintf(out, "%c %llu %llu %llu %u\n", p->status, (unsigned long long)p->before,
                (unsigned long long)p->presented, (unsigned long long)p->sequence, p->flags);
    }
    fprintf(out, "%s %u\n", failed ? "invalid" : "end", count);
    fclose(out);
}
