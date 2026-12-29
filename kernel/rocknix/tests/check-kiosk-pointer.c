// SPDX-License-Identifier: GPL-2.0-or-later
/* The kiosk's own listeners, with a seat and a single window on a host.
 * Use the same Wayland and wlroots headers as the build for the handheld. */
#define WLR_USE_UNSTABLE
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <wayland-server-core.h>
#include <wlr/types/wlr_cursor.h>
#include <wlr/types/wlr_pointer.h>
#include <wlr/types/wlr_pointer_constraints_v1.h>
#include <wlr/types/wlr_relative_pointer_v1.h>
#include <wlr/types/wlr_scene.h>
#include <wlr/types/wlr_seat.h>

struct kiosk {
	struct wl_display *display;
	struct wl_event_loop *loop;
	struct wlr_output_layout *output_layout;
	struct wlr_scene_tree *app_layer;
	struct wlr_seat *seat;
	struct wl_list keyboards;
	struct kiosk_pointer *pointer;
	int width, height, menu_pid, left;
};

#define wlr_log(...) abort()
#include "../stock-root/bird-kiosk-pointer.h"

static struct wlr_cursor cursor;
static struct wlr_seat seat;
static struct wlr_seat_client client;
static struct wlr_surface app, image;
static struct wlr_scene_buffer buffer;
static struct wlr_scene_surface window;
static struct wlr_relative_pointer_manager_v1 relative;
static struct wlr_pointer_constraints_v1 constraints;
static struct wlr_pointer_constraint_v1 lock;
static int attached, capabilities, timer, motions, deltas, downs, ups, scrolls, frames;
static bool mapped, visible, wants_lock, locked;
static struct wl_event_source {
	wl_event_loop_timer_func_t fire;
	void *arg;
} idle;

void wl_list_init(struct wl_list *l) { l->prev = l->next = l; }
int wl_list_empty(const struct wl_list *l) { return l->next == l; }
void wl_list_insert(struct wl_list *l, struct wl_list *item) {
	item->prev = l;
	item->next = l->next;
	l->next = item->next->prev = item;
}
void wl_list_remove(struct wl_list *item) {
	item->prev->next = item->next;
	item->next->prev = item->prev;
	item->next = item->prev = NULL;
}

static void send_event(struct wl_signal *signal, void *data) {
	struct wl_listener *listener, *next;
	assert(!wl_list_empty(&signal->listener_list));
	wl_list_for_each_safe(listener, next, &signal->listener_list, link)
		listener->notify(listener, data);
}

struct wl_event_source *wl_event_loop_add_timer(struct wl_event_loop *loop,
		wl_event_loop_timer_func_t fire, void *arg) {
	(void)loop;
	idle.fire = fire;
	idle.arg = arg;
	return &idle;
}
int wl_event_source_timer_update(struct wl_event_source *source, int delay) {
	assert(source == &idle);
	timer = delay;
	return 0;
}
int wl_event_source_remove(struct wl_event_source *source) {
	assert(source == &idle);
	idle.fire = NULL;
	return 0;
}

struct wlr_cursor *wlr_cursor_create(void) {
	wl_signal_init(&cursor.events.motion);
	wl_signal_init(&cursor.events.motion_absolute);
	wl_signal_init(&cursor.events.button);
	wl_signal_init(&cursor.events.axis);
	wl_signal_init(&cursor.events.frame);
	return &cursor;
}
void wlr_cursor_destroy(struct wlr_cursor *c) {
	assert(wl_list_empty(&c->events.motion.listener_list));
	assert(wl_list_empty(&c->events.motion_absolute.listener_list));
	assert(wl_list_empty(&c->events.button.listener_list));
	assert(wl_list_empty(&c->events.axis.listener_list));
	assert(wl_list_empty(&c->events.frame.listener_list));
}
void wlr_cursor_attach_input_device(struct wlr_cursor *c, struct wlr_input_device *device) {
	assert(c == &cursor && device);
	attached++;
}
void wlr_cursor_attach_output_layout(struct wlr_cursor *c, struct wlr_output_layout *layout) {
	(void)layout;
	assert(c == &cursor);
}
void wlr_cursor_warp_closest(struct wlr_cursor *c, struct wlr_input_device *dev, double x, double y) {
	(void)dev;
	c->x = x;
	c->y = y;
}
void wlr_cursor_move(struct wlr_cursor *c, struct wlr_input_device *dev, double x, double y) {
	assert(dev);
	c->x += x;
	c->y += y;
}
void wlr_cursor_warp_absolute(struct wlr_cursor *c, struct wlr_input_device *dev, double x, double y) {
	assert(dev);
	c->x = x * 720;
	c->y = y * 480;
}
void wlr_cursor_set_surface(struct wlr_cursor *c, struct wlr_surface *s, int32_t x, int32_t y) {
	assert(c == &cursor && x == 3 && y == 4);
	visible = s != NULL;
}
void wlr_cursor_unset_image(struct wlr_cursor *c) {
	assert(c == &cursor);
	visible = false;
}

struct wlr_scene_node *wlr_scene_node_at(struct wlr_scene_node *node, double x, double y,
		double *sx, double *sy) {
	assert(node);
	*sx = x;
	*sy = y;
	return mapped ? &buffer.node : NULL;
}
struct wlr_scene_buffer *wlr_scene_buffer_from_node(struct wlr_scene_node *node) {
	assert(node == &buffer.node);
	return &buffer;
}
struct wlr_scene_surface *wlr_scene_surface_try_from_buffer(struct wlr_scene_buffer *b) {
	assert(b == &buffer);
	return &window;
}
void wlr_seat_set_capabilities(struct wlr_seat *s, uint32_t flags) {
	assert(s == &seat);
	capabilities = flags;
}
void wlr_seat_pointer_notify_enter(struct wlr_seat *s, struct wlr_surface *surface, double x, double y) {
	assert(surface == &app && x == cursor.x && y == cursor.y);
	s->pointer_state.focused_surface = surface;
	s->pointer_state.focused_client = &client;
}
void wlr_seat_pointer_notify_clear_focus(struct wlr_seat *s) {
	s->pointer_state.focused_surface = NULL;
	s->pointer_state.focused_client = NULL;
}
void wlr_seat_pointer_notify_motion(struct wlr_seat *s, uint32_t time, double x, double y) {
	(void)time;
	assert(s->pointer_state.focused_surface == &app && x == cursor.x && y == cursor.y);
	motions++;
}
uint32_t wlr_seat_pointer_notify_button(struct wlr_seat *s, uint32_t time, uint32_t button,
		enum wl_pointer_button_state state) {
	assert(s == &seat && time == 42 && button == 272);
	if (state == WL_POINTER_BUTTON_STATE_PRESSED)
		downs++;
	else
		ups++;
	return 1;
}
void wlr_seat_pointer_notify_axis(struct wlr_seat *s, uint32_t time, enum wl_pointer_axis axis,
		double delta, int32_t discrete, enum wl_pointer_axis_source source,
		enum wl_pointer_axis_relative_direction direction) {
	assert(s == &seat && time == 42 && axis == WL_POINTER_AXIS_VERTICAL_SCROLL);
	assert(delta == 5 && discrete == 120 && source == WL_POINTER_AXIS_SOURCE_WHEEL);
	assert(direction == WL_POINTER_AXIS_RELATIVE_DIRECTION_IDENTICAL);
	scrolls++;
}
void wlr_seat_pointer_notify_frame(struct wlr_seat *s) {
	assert(s == &seat);
	frames++;
}

struct wlr_relative_pointer_manager_v1 *wlr_relative_pointer_manager_v1_create(struct wl_display *d) {
	(void)d;
	return &relative;
}
void wlr_relative_pointer_manager_v1_send_relative_motion(struct wlr_relative_pointer_manager_v1 *m,
		struct wlr_seat *s, uint64_t time, double dx, double dy, double raw_x, double raw_y) {
	assert(m == &relative && s == &seat && time == UINT64_C(4200000000) * 1000);
	assert(dx == 7 && dy == -3 && raw_x == 5 && raw_y == -2);
	deltas++;
}
struct wlr_pointer_constraints_v1 *wlr_pointer_constraints_v1_create(struct wl_display *d) {
	(void)d;
	wl_signal_init(&constraints.events.new_constraint);
	return &constraints;
}
struct wlr_pointer_constraint_v1 *wlr_pointer_constraints_v1_constraint_for_surface(
		struct wlr_pointer_constraints_v1 *c, struct wlr_surface *surface, struct wlr_seat *s) {
	assert(c == &constraints && surface == &app && s == &seat);
	return wants_lock ? &lock : NULL;
}
void wlr_pointer_constraint_v1_send_activated(struct wlr_pointer_constraint_v1 *l) {
	assert(l == &lock && !locked);
	locked = true;
}
void wlr_pointer_constraint_v1_send_deactivated(struct wlr_pointer_constraint_v1 *l) {
	assert(l == &lock && locked);
	locked = false;
}

int main(void) {
	struct wlr_scene_tree layer = {0};
	struct kiosk k = { .app_layer = &layer, .seat = &seat, .width = 720, .height = 480 };
	struct wlr_pointer first = {0}, second = {0};
	struct wl_list keyboard;
	wl_list_init(&k.keyboards);
	seat_capabilities(&k);
	assert(!capabilities && !k.pointer && !idle.fire);
	wl_list_insert(&k.keyboards, &keyboard);
	seat_capabilities(&k);
	assert(capabilities == WL_SEAT_CAPABILITY_KEYBOARD);
	wl_signal_init(&seat.events.request_set_cursor);
	wl_signal_init(&first.base.events.destroy);
	wl_signal_init(&second.base.events.destroy);
	wl_signal_init(&image.events.destroy);
	wl_signal_init(&lock.events.destroy);
	buffer.node.type = WLR_SCENE_NODE_BUFFER;
	window.surface = &app;
	new_mouse(&k, &first.base);
	assert(k.pointer && attached == 1 && !visible && !motions);
	assert(capabilities == (WL_SEAT_CAPABILITY_KEYBOARD | WL_SEAT_CAPABILITY_POINTER));
	assert(cursor.x == 360 && cursor.y == 240);
	mapped = true;
	pointer_ready(&k);
	assert(motions == 1);
	struct wlr_seat_pointer_request_set_cursor_event icon = { .seat_client = &client,
		.surface = &image, .hotspot_x = 3, .hotspot_y = 4 };
	send_event(&seat.events.request_set_cursor, &icon);
	assert(!visible);
	struct wlr_pointer_motion_event move = { .pointer = &first, .time_msec = 4200000000U,
		.delta_x = 7, .delta_y = -3, .unaccel_dx = 5, .unaccel_dy = -2 };
	struct wlr_pointer_motion_absolute_event absolute = { .pointer = &first,
		.time_msec = 42, .x = .25, .y = .75 };
	struct wlr_pointer_button_event press = { .pointer = &first,
		.time_msec = 42, .button = 272, .state = WL_POINTER_BUTTON_STATE_PRESSED };
	struct wlr_pointer_axis_event wheel = { .pointer = &first, .time_msec = 42,
		.orientation = WL_POINTER_AXIS_VERTICAL_SCROLL, .delta = 5, .delta_discrete = 120,
		.source = WL_POINTER_AXIS_SOURCE_WHEEL, .relative_direction = WL_POINTER_AXIS_RELATIVE_DIRECTION_IDENTICAL };
	send_event(&cursor.events.motion, &move);
	assert(cursor.x == 367 && cursor.y == 237 && motions == 2 && deltas == 1);
	assert(visible && timer == 3000 && idle.fire(idle.arg) == 0 && !visible);
	send_event(&cursor.events.motion_absolute, &absolute);
	assert(cursor.x == 180 && cursor.y == 360 && motions == 3 && visible);
	send_event(&cursor.events.axis, &wheel);
	send_event(&cursor.events.button, &press);
	send_event(&cursor.events.frame, NULL);
	assert(scrolls == 1 && downs == 1 && frames == 1);

	k.menu_pid = 1;
	pointer_hide(k.pointer);
	send_event(&cursor.events.motion, &move);
	send_event(&cursor.events.motion_absolute, &absolute);
	send_event(&cursor.events.axis, &wheel);
	send_event(&cursor.events.button, &press);
	press.state = WL_POINTER_BUTTON_STATE_RELEASED;
	send_event(&cursor.events.button, &press);
	assert(ups == 1 && downs == 1 && scrolls == 1 && !visible && motions == 3 && deltas == 1);
	new_mouse(&k, &second.base);
	assert(attached == 2 && k.pointer->devices == 2);
	assert(motions == 3 && !visible);
	send_event(&first.base.events.destroy, NULL);
	assert(k.pointer->devices == 1 && capabilities & WL_SEAT_CAPABILITY_POINTER);
	k.menu_pid = 0;
	move.pointer = &second;
	absolute.pointer = &second;
	send_event(&cursor.events.motion, &move);
	assert(visible && deltas == 2);

	/* Locked movement still reaches the program for as long as it turns. */
	lock.type = WLR_POINTER_CONSTRAINT_V1_LOCKED;
	wants_lock = true;
	send_event(&constraints.events.new_constraint, &lock);
	assert(locked);
	int before = motions;
	for (int i = 0; i < 1000; i++)
		send_event(&cursor.events.motion, &move);
	send_event(&cursor.events.motion_absolute, &absolute);
	assert(motions == before && deltas == 1002 && cursor.x == 187 && cursor.y == 357);
	send_event(&lock.events.destroy, NULL);
	wants_lock = locked = false;
	assert(!k.pointer->active && wl_list_empty(&lock.events.destroy.listener_list));
	send_event(&image.events.destroy, NULL);
	assert(!visible && !k.pointer->image);
	k.left = 1;
	send_event(&cursor.events.motion, &move);
	wlr_seat_pointer_notify_clear_focus(&seat);
	pointer_ready(&k);
	assert(deltas == 1002 && motions == before);
	k.left = 0;
	pointer_ready(&k);
	assert(motions == before + 1 && seat.pointer_state.focused_surface == &app);
	wants_lock = true;
	send_event(&constraints.events.new_constraint, &lock);
	send_event(&second.base.events.destroy, NULL);
	assert(!locked && !seat.pointer_state.focused_surface && capabilities == WL_SEAT_CAPABILITY_KEYBOARD);

	/* Plug in the only mouse behind the menu. Click before moving it. */
	k.menu_pid = 1;
	new_mouse(&k, &first.base);
	assert(!seat.pointer_state.focused_surface);
	k.menu_pid = 0;
	pointer_ready(&k);
	assert(seat.pointer_state.focused_surface == &app && !visible);
	press.state = WL_POINTER_BUTTON_STATE_PRESSED;
	send_event(&cursor.events.button, &press);
	assert(downs == 2);
	press.state = WL_POINTER_BUTTON_STATE_RELEASED;
	send_event(&cursor.events.button, &press);
	send_event(&first.base.events.destroy, NULL);
	assert(ups == 2 && capabilities == WL_SEAT_CAPABILITY_KEYBOARD);
	pointer_end(&k);
	assert(!k.pointer && !idle.fire && wl_list_empty(&seat.events.request_set_cursor.listener_list));
	assert(wl_list_empty(&constraints.events.new_constraint.listener_list));
	puts("kiosk pointer: PASS");
}
